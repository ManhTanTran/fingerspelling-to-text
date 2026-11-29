"""Đo prototype cache landmark OpenFS trên video đã được xoay đúng hướng.

Script đọc file local, không gửi video lên mạng. Chưa phải API streaming.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fingerspelling.inference.openfs_service import OpenFSInferenceService


def decode(service, right, left):
    with tempfile.TemporaryDirectory(prefix="openfs-prefix-") as directory:
        path = Path(directory) / "input.npz"
        np.savez(path, vidnames=np.array(["video"], dtype=object),
                 right_hand_poses=np.array([{0: np.asarray(right, dtype=np.float32).reshape(-1, 21, 3)}], dtype=object),
                 left_hand_poses=np.array([{0: np.asarray(left, dtype=np.float32).reshape(-1, 21, 3)}], dtype=object),
                 words=np.array([""], dtype=object))
        ds = service._dataset_type(data_path=str(path), vocab=service.vocabulary, representation="2d",
                                   return_video_name=False, do_augm=False, do_reverse=False)
        item = ds[0]
        poses = torch.from_numpy(item["poses"]).unsqueeze(0).to(service.device)
        seg = torch.from_numpy(item["rlh_seg"]).unsqueeze(0).long().to(service.device)
        idx = torch.from_numpy(item["frame_idx"]).unsqueeze(0).long().to(service.device)
        with torch.inference_mode():
            output = service.model.generate(poses, seg, idx, max_len=32,
                                            bos_token_id=len(service.chars), eos_token_id=0)
        if service.device.type == "cuda":
            torch.cuda.synchronize()
        result = ""
        for token in output["output_ids"][0, 1:].tolist():
            if token == 0:
                break
            if 0 <= token < len(service.chars):
                result += service.chars[token]
        return result, list(item["poses"].shape)


def run(service, video, targets, repeated):
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError("Không mở được video")
    right, left, rows = [], [], []
    frames = 0
    extraction_s = 0.0
    start = time.perf_counter()
    holistic = None
    try:
        def new_tracker():
            return mp.solutions.holistic.Holistic(min_detection_confidence=0.5, min_tracking_confidence=0.5,
                static_image_mode=False, model_complexity=2, enable_segmentation=False, refine_face_landmarks=True)

        holistic = new_tracker()
        for target in targets:
            if repeated:
                holistic.close()
                holistic = new_tracker()
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                right, left, frames = [], [], 0
            while frames < target:
                ok, frame = cap.read()
                if not ok:
                    raise RuntimeError(f"Thiếu frame: {frames}/{target}")
                h, w = frame.shape[:2]
                t = time.perf_counter()
                result = holistic.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                extraction_s += time.perf_counter() - t
                for landmarks, store in ((result.right_hand_landmarks, right), (result.left_hand_landmarks, left)):
                    if landmarks:
                        pose = np.array([[p.x * w, p.y * h, p.z] for p in landmarks.landmark], dtype=np.float32)
                        store.append(pose)
                frames += 1
            t = time.perf_counter()
            prediction, shape = decode(service, right, left) if right or left else ("", [0, 42])
            rows.append({"frame": target, "prediction": prediction, "feature_shape": shape,
                         "right_landmarks": len(right), "left_landmarks": len(left),
                         "decode_ms": round((time.perf_counter() - t) * 1000, 2),
                         "elapsed_ms": round((time.perf_counter() - start) * 1000, 2)})
            print(f"{'Lặp lại' if repeated else 'Cache'} · {target} frame · {prediction!r}", flush=True)
    finally:
        if holistic is not None:
            holistic.close()
        cap.release()
    return {"rows": rows, "processed_frames": sum(targets) if repeated else targets[-1],
            "extract_ms": round(extraction_s * 1000, 2), "total_ms": round((time.perf_counter() - start) * 1000, 2)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("video", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = ROOT / "test_assets/model_tests/openfs"
    service = OpenFSInferenceService(base / "source", base / "weights/recognizer_fsboard/best_model.pth")
    cap = cv2.VideoCapture(str(args.video))
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    rotation = cap.get(cv2.CAP_PROP_ORIENTATION_META)
    cap.release()
    if frames < 2 or fps <= 0 or rotation:
        raise ValueError("Cần video có metadata hợp lệ và đã xoay frame về đúng hướng (metadata xoay phải bằng 0)")
    targets = sorted(set(min(frames, n) for n in [round(fps * 2), round(fps * 4), round(fps * 6), frames]))
    cached = run(service, args.video, targets, False)
    repeated = run(service, args.video, targets, True)
    result = {"video": str(args.video), "fps": fps, "targets": targets, "device": str(service.device),
              "cached": cached, "repeated": repeated,
              "predictions_match": [a["prediction"] == b["prediction"] for a, b in zip(cached["rows"], repeated["rows"])]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
