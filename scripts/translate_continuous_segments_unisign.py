"""Dịch các đoạn đã tách bằng Uni-Sign How2Sign pose-only."""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import types
from pathlib import Path


def prepare_runtime(base: Path) -> None:
    source = base / "source"
    ort_gpu = base / "ort-gpu"
    rtmlib = source / "demo" / "rtmlib-main"
    capi = ort_gpu / "onnxruntime" / "capi"
    if not source.is_dir() or not rtmlib.is_dir():
        raise FileNotFoundError("Thiếu source Uni-Sign hoặc rtmlib.")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("TORCH_HOME", str(base / "rtm-cache"))
    sys.path[:0] = [str(source), str(rtmlib)]
    # A vendored ONNX Runtime GPU build (the Windows setup) takes precedence; on Linux and in
    # Docker the runtime's own onnxruntime-gpu package is used instead.
    if capi.is_dir():
        os.environ["PATH"] = str(capi) + os.pathsep + os.environ.get("PATH", "")
        sys.path.insert(0, str(ort_gpu))
        add_dll_directory = getattr(os, "add_dll_directory", None)
        if add_dll_directory:
            # Giữ handle sống để Windows nạp provider CUDA của ONNX Runtime.
            prepare_runtime._dll_directory = add_dll_directory(str(capi))


def install_deepspeed_import_bridge(torch) -> None:
    """Uni-Sign chỉ import DeepSpeed khi train; inference không cần package đó."""
    distributed = torch.distributed
    deepspeed = types.ModuleType("deepspeed")
    deepspeed.comm = distributed
    accelerator = types.ModuleType("deepspeed.accelerator")

    def unavailable():
        raise RuntimeError("Không hỗ trợ DeepSpeed training trong worker inference.")

    accelerator.get_accelerator = unavailable
    sys.modules["deepspeed"] = deepspeed
    sys.modules["deepspeed.comm"] = distributed
    sys.modules["deepspeed.accelerator"] = accelerator


class Translator:
    """Uni-Sign model and RTMPose loaded once; pose and translation run per video."""

    def __init__(self, unisign_root: Path, checkpoint: Path, pose_device: str) -> None:
        _load_translator(self, unisign_root, checkpoint, pose_device)

    def extract_pose(self, video: Path) -> dict:
        return _extract_pose(self, video.resolve())

    def translate(self, video: Path, pose: dict, segment_report: dict, *, batch_size: int = 1) -> dict:
        return _translate(self, video.resolve(), pose, segment_report, batch_size=batch_size)


def _load_translator(ctx: Translator, unisign_root: Path, checkpoint: Path, pose_device_arg: str) -> None:
    base = unisign_root.resolve()
    prepare_runtime(base)

    import cv2
    import numpy as np
    import onnxruntime as ort
    import torch
    from transformers import MT5Config, MT5ForConditionalGeneration

    ort.set_default_logger_severity(3)
    preload = getattr(ort, "preload_dlls", None)
    if callable(preload) and not (base / "ort-gpu").is_dir():
        try:
            preload()  # lets onnxruntime-gpu use the CUDA/cuDNN libraries that ship with torch
        except Exception:  # noqa: BLE001 - best effort; the provider check below decides
            pass
    if pose_device_arg == "auto":
        # GPU when both PyTorch and ONNX Runtime can use it, otherwise everything on CPU.
        cuda_ok = torch.cuda.is_available() and "CUDAExecutionProvider" in ort.get_available_providers()
        pose_device_arg = "cuda" if cuda_ok else "cpu"
    if pose_device_arg == "cuda" and "CUDAExecutionProvider" not in ort.get_available_providers():
        raise RuntimeError("ONNX Runtime chưa có CUDAExecutionProvider cho RTMPose.")

    checkpoint_path = checkpoint.resolve()
    if not checkpoint_path.is_file():
        raise FileNotFoundError("Thiếu checkpoint Uni-Sign.")

    source = base / "source"
    sys.path[:0] = [str(source), str(source / "demo" / "rtmlib-main")]
    # Checkpoint config, tokenizer và mT5 config trong Uni-Sign dùng đường dẫn tương đối.
    os.chdir(source)
    install_deepspeed_import_bridge(torch)
    import utils
    from datasets import S2T_Dataset_online
    from models import Uni_Sign
    from rtmlib import Wholebody

    config = utils.get_args_parser().parse_args(["--dataset", "How2Sign", "--task", "SLT"])
    config.max_length = 256
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if pose_device_arg == "cuda" and device.type != "cuda":
        raise RuntimeError("PyTorch trong worker Uni-Sign không thấy CUDA.")
    dtype = torch.bfloat16 if device.type == "cuda" and torch.cuda.is_bf16_supported() else torch.float32

    model_started = time.perf_counter()
    original_from_pretrained = MT5ForConditionalGeneration.from_pretrained
    MT5ForConditionalGeneration.from_pretrained = lambda path, *a, **kw: MT5ForConditionalGeneration(
        MT5Config.from_pretrained(path)
    )
    try:
        model = Uni_Sign(config)
    finally:
        MT5ForConditionalGeneration.from_pretrained = original_from_pretrained
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    loaded = model.load_state_dict(checkpoint["model"], strict=True)
    del checkpoint
    if loaded.missing_keys or loaded.unexpected_keys:
        raise RuntimeError("Checkpoint Uni-Sign không strict-load được.")
    model.eval().to(device=device, dtype=dtype)
    model_load_seconds = time.perf_counter() - model_started

    pose_device = "cuda" if pose_device_arg == "cuda" else "cpu"
    wholebody_started = time.perf_counter()
    wholebody = Wholebody(to_openpose=False, mode="lightweight", backend="onnxruntime", device=pose_device)
    providers = {
        name: getattr(getattr(wholebody, name, None), "session", None).get_providers()
        for name in ("det_model", "pose_model")
        if getattr(getattr(wholebody, name, None), "session", None) is not None
    }
    if pose_device_arg == "cuda" and any("CUDAExecutionProvider" not in value for value in providers.values()):
        raise RuntimeError(f"RTMPose chưa chạy CUDA: {providers}")

    ctx.cv2, ctx.np, ctx.torch = cv2, np, torch
    ctx.utils, ctx.dataset_cls = utils, S2T_Dataset_online
    ctx.config, ctx.device, ctx.dtype = config, device, dtype
    ctx.model, ctx.wholebody = model, wholebody
    ctx.pose_device, ctx.providers = pose_device, providers
    ctx.model_load_seconds = model_load_seconds
    ctx.wholebody_load_seconds = time.perf_counter() - wholebody_started


def _extract_pose(ctx: Translator, video: Path) -> dict:
    cv2, np = ctx.cv2, ctx.np
    if not video.is_file():
        raise FileNotFoundError("Thiếu video cho RTMPose.")
    wholebody = ctx.wholebody
    pose_started = time.perf_counter()
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise RuntimeError("Không mở được video cho RTMPose.")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    if fps <= 0:
        capture.release()
        raise ValueError("FPS video không hợp lệ cho RTMPose.")
    keypoints: list[np.ndarray] = []
    scores_all: list[np.ndarray] = []
    missing_person_frames = 0
    frame_index = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        points, scores = wholebody(np.asarray(frame, dtype=np.uint8))
        height, width = frame.shape[:2]
        if len(points) == 0:
            points = np.zeros((1, 133, 2), dtype=np.float32)
            scores = np.zeros((1, 133), dtype=np.float32)
            missing_person_frames += 1
        elif len(points) > 1:
            best = int(np.mean(scores, axis=-1).argmax())
            points, scores = points[best : best + 1], scores[best : best + 1]
        keypoints.append(points / np.asarray([width, height], dtype=np.float32)[None, None])
        scores_all.append(scores)
        frame_index += 1
        if frame_index % 600 == 0:
            print(f"Đã trích RTMPose {frame_index} frame.", flush=True)
    capture.release()
    if not keypoints or missing_person_frames == len(keypoints):
        raise RuntimeError("Uni-Sign không phát hiện được người trong video.")
    return {
        "fps": fps,
        "frame_count": frame_index,
        "missing_person_frames": missing_person_frames,
        "keypoints": keypoints,
        "scores": scores_all,
        "rtmpose_seconds": time.perf_counter() - pose_started,
    }


def _translate(ctx: Translator, video: Path, pose: dict, segment_report: dict, *, batch_size: int = 1) -> dict:
    torch = ctx.torch
    utils, S2T_Dataset_online = ctx.utils, ctx.dataset_cls
    config, device, dtype, model = ctx.config, ctx.device, ctx.dtype, ctx.model
    if batch_size < 1:
        raise ValueError("Kích thước batch phải lớn hơn 0.")
    keypoints, scores_all = pose["keypoints"], pose["scores"]
    frame_index = pose["frame_count"]
    if frame_index != int(segment_report["frame_count"]):
        raise RuntimeError(
            "RTMPose và segmenter đọc số frame khác nhau; dừng để không dịch sai khoảng thời gian."
        )

    outputs: list[dict | None] = [None] * len(segment_report["segments"])
    prepared = []
    inference_started = time.perf_counter()
    for output_index, segment in enumerate(segment_report["segments"]):
        start = max(0, min(len(keypoints), int(segment["start_frame"])))
        end = max(start, min(len(keypoints), int(segment["end_frame_exclusive"])))
        if end <= start:
            outputs[output_index] = {**segment, "translation": "", "sampled_frame_count": 0}
            continue
        dataset = S2T_Dataset_online(args=config)
        dataset.rgb_data = str(video)
        dataset.pose_data = {"keypoints": keypoints[start:end], "scores": scores_all[start:end]}
        # Giữ lấy mẫu 256 frame có thể tái lập cho từng đoạn.
        seed = int(config.seed) + int(segment["index"])
        utils.set_seed(seed)
        prepared.append((
            output_index,
            segment,
            end - start,
            dataset[0],
        ))

    for batch_start in range(0, len(prepared), batch_size):
        batch = prepared[batch_start : batch_start + batch_size]
        collator = S2T_Dataset_online(args=config)
        source_input, target_input = collator.collate_fn([item[3] for item in batch])
        source_input = {
            key: value.to(device=device, dtype=dtype) if isinstance(value, torch.Tensor) else value
            for key, value in source_input.items()
        }
        with torch.inference_mode():
            generated = model.generate(
                model(source_input, target_input),
                max_new_tokens=100,
                num_beams=4,
            )
        if device.type == "cuda":
            torch.cuda.synchronize()
        translations = model.mt5_tokenizer.batch_decode(generated, skip_special_tokens=True)
        for item, translation in zip(batch, translations, strict=True):
            output_index, segment, segment_frame_count, _sample = item
            outputs[output_index] = {
                **segment,
                "frame_count": segment_frame_count,
                "sampled_frame_count": min(segment_frame_count, int(config.max_length)),
                "translation": translation.strip(),
            }
        print(
            f"Uni-Sign: xong batch {batch_start // batch_size + 1}/"
            f"{(len(prepared) + batch_size - 1) // batch_size} ({len(batch)} đoạn).",
            flush=True,
        )

    completed_outputs = [item for item in outputs if item is not None]
    assembled = " ".join(item["translation"] for item in completed_outputs if item["translation"])
    return {
        "status": "success",
        "model": "unisign_how2sign_pose_only_slt",
        "strict_load": True,
        "device": str(device),
        "dtype": str(dtype),
        "pose_device": ctx.pose_device,
        "pose_providers": ctx.providers,
        "fps": pose["fps"],
        "frame_count": frame_index,
        "missing_person_frames": pose["missing_person_frames"],
        "max_frames_per_segment": int(config.max_length),
        "model_load_seconds": ctx.model_load_seconds,
        "rtmpose_seconds": pose["rtmpose_seconds"],
        "translation_seconds": time.perf_counter() - inference_started,
        "inference_batch_size": batch_size,
        "segments": completed_outputs,
        "prediction": assembled,
    }


MAX_CACHED_POSES = 2


def main() -> None:
    parser = argparse.ArgumentParser(description="Dịch từng đoạn ASL bằng Uni-Sign.")
    parser.add_argument("--serve", action="store_true", help="Nạp model một lần rồi nhận yêu cầu JSON qua stdin.")
    parser.add_argument("--video", type=Path)
    parser.add_argument("--segments", type=Path)
    parser.add_argument("--unisign-root", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--pose-device", choices=("cpu", "cuda", "auto"), default="cuda")
    args = parser.parse_args()

    if args.serve:
        # Resolve the protocol helper before Uni-Sign changes the working directory.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from _worker_protocol import claim_stdout, serve

        stream = claim_stdout()
        translator = Translator(args.unisign_root.resolve(), args.checkpoint.resolve(), args.pose_device)
        poses: dict[str, dict] = {}

        def handle_pose(request: dict) -> dict:
            pose = translator.extract_pose(Path(request["video"]))
            poses[str(request["key"])] = pose
            while len(poses) > MAX_CACHED_POSES:
                poses.pop(next(iter(poses)))
            return {key: value for key, value in pose.items() if key not in ("keypoints", "scores")}

        def handle_translate(request: dict) -> dict:
            pose = poses.pop(str(request["key"]), None)
            if pose is None:
                raise RuntimeError("Không có pose RTMPose cho yêu cầu này; hãy gửi lệnh pose trước.")
            return translator.translate(Path(request["video"]), pose, request["segments"])

        def handle_discard(request: dict) -> dict:
            poses.pop(str(request["key"]), None)
            return {}

        serve(
            {"pose": handle_pose, "translate": handle_translate, "discard": handle_discard},
            stream,
            {
                "worker": "unisign",
                "device": str(translator.device),
                "pose_device": translator.pose_device,
                "model_load_seconds": translator.model_load_seconds,
            },
        )
        return

    if args.video is None or args.segments is None or args.output is None:
        parser.error("--video, --segments và --output là bắt buộc khi không dùng --serve")
    # Resolve before Uni-Sign changes the working directory.
    video, output = args.video.resolve(), args.output.resolve()
    checkpoint, unisign_root = args.checkpoint.resolve(), args.unisign_root.resolve()
    segment_report = json.loads(args.segments.resolve().read_text(encoding="utf-8"))
    if not video.is_file():
        raise FileNotFoundError("Thiếu video cho Uni-Sign.")
    translator = Translator(unisign_root, checkpoint, args.pose_device)
    pose = translator.extract_pose(video)
    report = translator.translate(video, pose, segment_report)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Đã dịch xong toàn bộ đoạn.", flush=True)


if __name__ == "__main__":
    main()
