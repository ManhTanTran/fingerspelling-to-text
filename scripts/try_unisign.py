"""Chạy Uni-Sign pose-only trên một video local bằng checkpoint chính chủ.

Bridge cho Windows: bỏ import DeepSpeed chỉ phục vụ training; nạp mT5 từ cấu hình
rồi strict-load toàn bộ tham số checkpoint. Không chỉnh trọng số/preprocessing.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "test_assets/model_tests/unisign"
SOURCE = BASE / "source"
sys.path[:0] = [str(SOURCE), str(SOURCE / "demo/rtmlib-main")]
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("TORCH_HOME", str(BASE / "rtm-cache"))

import cv2
import numpy as np
import torch
import torch.distributed as distributed
from transformers import MT5Config, MT5ForConditionalGeneration
import onnxruntime
onnxruntime.set_default_logger_severity(3)


def setup_training_import_bridge():
    # Demo inference không gọi DeepSpeed; utils.py import module này vô điều kiện.
    ds = types.ModuleType("deepspeed")
    ds.comm = distributed
    accelerator = types.ModuleType("deepspeed.accelerator")
    def unavailable():
        raise RuntimeError("DeepSpeed training không có trong môi trường inference")
    accelerator.get_accelerator = unavailable
    sys.modules["deepspeed"] = ds
    sys.modules["deepspeed.comm"] = distributed
    sys.modules["deepspeed.accelerator"] = accelerator


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("video", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pose-device", choices=["cpu", "cuda"], default="cpu")
    args = parser.parse_args()
    video = args.video.resolve()
    output_path = args.output.resolve()
    os.chdir(SOURCE)
    setup_training_import_bridge()
    import utils
    from datasets import S2T_Dataset_online
    from models import Uni_Sign
    from rtmlib import Wholebody

    if not video.is_file():
        raise FileNotFoundError(video)
    config = utils.get_args_parser().parse_args(["--dataset", "How2Sign", "--task", "SLT"])
    utils.set_seed(config.seed)
    dtype = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float32
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    # Toàn bộ tham số mT5 phải có trong checkpoint; load_state_dict strict kiểm tra điều đó.
    old_from_pretrained = MT5ForConditionalGeneration.from_pretrained
    MT5ForConditionalGeneration.from_pretrained = lambda path, *a, **kw: MT5ForConditionalGeneration(MT5Config.from_pretrained(path))
    start = time.perf_counter()
    try:
        model = Uni_Sign(config)
    finally:
        MT5ForConditionalGeneration.from_pretrained = old_from_pretrained
    checkpoint = torch.load(BASE / "weights/how2sign_pose_only_slt.pth", map_location="cpu", weights_only=True)
    loaded = model.load_state_dict(checkpoint["model"], strict=True)
    del checkpoint
    model.eval().to(device=device, dtype=dtype)
    load_s = time.perf_counter() - start
    print(f"Nạp strict thành công · {device} · {dtype} · {load_s:.2f} s", flush=True)

    started = time.perf_counter()
    wholebody = Wholebody(to_openpose=False, mode="lightweight", backend="onnxruntime", device=args.pose_device)
    pose_providers = {"detector": wholebody.det_model.session.get_providers(),
                      "pose": wholebody.pose_model.session.get_providers()}
    if args.pose_device == "cuda" and any("CUDAExecutionProvider" not in value for value in pose_providers.values()):
        raise RuntimeError(f"ONNX Runtime không nạp CUDA provider: {pose_providers}")
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise RuntimeError("Không mở được video")
    fps = capture.get(cv2.CAP_PROP_FPS)
    data = {"keypoints": [], "scores": []}
    missing, multiple = 0, 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        points, scores = wholebody(frame)
        height, width = frame.shape[:2]
        if len(points) == 0:
            # Frame không có người: giữ timestamp, confidence bằng 0; không tự tạo landmark.
            points = np.zeros((1, 133, 2), dtype=np.float32)
            scores = np.zeros((1, 133), dtype=np.float32)
            missing += 1
        elif len(points) > 1:
            multiple += 1
            best = int(np.mean(scores, axis=-1).argmax())
            points, scores = points[best:best+1], scores[best:best+1]
        data["keypoints"].append(points / np.array([width, height])[None, None])
        data["scores"].append(scores)
        if len(data["scores"]) % 30 == 0:
            print(f"Đã trích {len(data['scores'])} frame", flush=True)
    capture.release()
    pose_s = time.perf_counter() - started
    if not data["scores"] or missing == len(data["scores"]):
        raise RuntimeError("Không tìm được pose trong video")
    print(f"Pose: {len(data['scores'])} frame, thiếu {missing}, nhiều người {multiple} · {pose_s:.2f} s", flush=True)

    dataset = S2T_Dataset_online(args=config)
    dataset.rgb_data = str(video)
    dataset.pose_data = data
    source, target = dataset.collate_fn([dataset[0]])
    source = {k: v.to(device=device, dtype=dtype) if isinstance(v, torch.Tensor) else v for k, v in source.items()}
    started = time.perf_counter()
    with torch.inference_mode():
        output = model.generate(model(source, target), max_new_tokens=100, num_beams=4)
    if device.type == "cuda":
        torch.cuda.synchronize()
    inference_s = time.perf_counter() - started
    prediction = model.mt5_tokenizer.batch_decode(output, skip_special_tokens=True)[0]
    report = {"model": "Uni-Sign how2sign_pose_only_slt", "video": str(video), "device": str(device),
              "dtype": str(dtype), "pose_backend": f"rtmlib lightweight onnxruntime {args.pose_device}",
              "pose_providers": pose_providers,
              "strict_load": not loaded.missing_keys and not loaded.unexpected_keys,
              "frames": len(data["scores"]), "fps": fps, "no_person_frames": missing,
              "model_max_length": config.max_length, "sampling_seed": config.seed,
              "frame_sampling": "random_sorted_if_over_max_length",
              "multiple_person_frames": multiple, "model_load_s": load_s, "pose_s": pose_s,
              "model_inference_s": inference_s, "prediction": prediction}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
