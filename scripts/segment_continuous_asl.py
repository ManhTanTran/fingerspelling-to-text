"""Chạy segmenter How2Sign đã fine-tune và xuất các khoảng câu dự đoán."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def say(text: str) -> None:
    print(text, flush=True)


class Segmenter:
    """DGS segmenter loaded once; ``segment`` can be called for many videos."""

    def __init__(self, checkpoint: Path, config_path: Path) -> None:
        self.checkpoint = checkpoint.resolve()
        self.config = json.loads(config_path.read_text(encoding="utf-8"))
        model_file = self.checkpoint / "model.safetensors"
        if not model_file.is_file():
            raise FileNotFoundError("Thiếu checkpoint segmenter.")
        self.sha = sha256(model_file)
        if self.sha != self.config["checkpoint_sha256"]:
            raise RuntimeError("SHA-256 checkpoint segmenter không khớp cấu hình đã đánh giá.")

        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from dgs_holistic_pose import extract_pose
        from sign_language_segmentation.bin import load_model, run_inference
        from sign_language_segmentation.utils.bio import BIO

        self._extract_pose = extract_pose
        self._run_inference = run_inference
        self._bio = BIO
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        load_started = time.perf_counter()
        self.model = load_model(
            str(self.checkpoint),
            device=self.device,
            config_overrides={"num_frames": 512},
        )
        self.model_load_seconds = time.perf_counter() - load_started

    def segment(self, video: Path, *, max_duration_seconds: float, max_pixels: int) -> dict:
        return _segment_video(self, video.resolve(), max_duration_seconds, max_pixels)


def _segment_video(ctx: Segmenter, video: Path, max_duration_seconds: float, max_pixels: int) -> dict:
    if not video.is_file():
        raise FileNotFoundError("Thiếu video cho segmenter.")
    config = ctx.config
    actual_sha = ctx.sha
    BIO = ctx._bio
    device = ctx.device

    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise RuntimeError("Không mở được video để kiểm tra metadata.")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    declared_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    capture.release()
    if not math.isfinite(fps) or fps <= 0 or declared_frames <= 0 or width <= 0 or height <= 0:
        raise ValueError("Metadata video không hợp lệ.")
    if declared_frames / fps > max_duration_seconds:
        raise ValueError(f"Video vượt giới hạn {max_duration_seconds:.0f} giây.")
    if width * height > max_pixels:
        raise ValueError("Độ phân giải video vượt giới hạn xử lý.")

    started = time.perf_counter()
    say(f"Đang trích pose Holistic trên video; segmenter chạy trên {device}.")
    pose, metadata = ctx._extract_pose(video)
    if metadata["frames"] <= 0:
        raise RuntimeError("Không đọc được frame từ video.")
    with torch.inference_mode():
        log_probs = ctx._run_inference(model=ctx.model, pose=pose, device=device)["sentence"][0]
    log_probs = log_probs.detach().float().cpu()
    if log_probs.ndim != 2 or log_probs.shape[1] <= BIO["B"]:
        raise RuntimeError("Output BIO của segmenter không đúng dạng (T, classes).")

    actual_fps = float(pose.body.fps)
    frame_count = len(log_probs)
    duration_seconds = frame_count / actual_fps
    prior = config["count_prior"]
    estimated_count = max(
        1,
        int(round(prior["intercept"] + prior["sentences_per_second"] * duration_seconds)),
    )
    spacing_seconds = float(config["minimum_boundary_spacing_seconds"])
    spacing_frames = max(1, int(round(spacing_seconds * actual_fps)))
    feasible_count = max(1, frame_count // spacing_frames + 1)
    sentence_count = min(estimated_count, feasible_count)
    scores = log_probs[:, BIO["B"]].exp().numpy()
    selected: list[int] = []
    if sentence_count > 1:
        for frame_index in np.argsort(scores)[::-1]:
            frame_index = int(frame_index)
            if frame_index <= 0 or frame_index >= frame_count - 1:
                continue
            if all(abs(frame_index - previous) >= spacing_frames for previous in selected):
                selected.append(frame_index)
            if len(selected) >= sentence_count - 1:
                break
    if len(selected) != sentence_count - 1:
        raise RuntimeError("Không tìm đủ điểm cắt theo khoảng cách tối thiểu.")

    edges = [0, *sorted(selected), frame_count]
    segments = [
        {
            "index": index,
            "start_frame": start,
            "end_frame_exclusive": end,
            "start_seconds": start / actual_fps,
            "end_seconds": end / actual_fps,
            "frame_count": end - start,
            "boundary_score": float(scores[start]) if start > 0 else None,
        }
        for index, (start, end) in enumerate(zip(edges[:-1], edges[1:]), start=1)
        if end > start
    ]
    report = {
        "status": "success",
        "segmenter": config["name"],
        "checkpoint_sha256": actual_sha,
        "device": device,
        "fps": actual_fps,
        "frame_count": frame_count,
        "duration_seconds": duration_seconds,
        "width": width,
        "height": height,
        "predicted_sentence_count": sentence_count,
        "uncapped_duration_count": estimated_count,
        "minimum_spacing_seconds": spacing_seconds,
        "feature_shape": [frame_count, 50, 6],
        "segments": segments,
        "preprocessing_seconds": float(metadata["holistic_extract_seconds"]),
        "segmenter_seconds": time.perf_counter() - started,
        "count_prior_source": prior["fit_split"],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Tách câu ASL liên tục bằng DGS-How2Sign.")
    parser.add_argument("--serve", action="store_true", help="Nạp model một lần rồi nhận yêu cầu JSON qua stdin.")
    parser.add_argument("--video", type=Path)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--max-duration-seconds", type=float, default=120.0)
    parser.add_argument("--max-pixels", type=int, default=16_777_216)
    args = parser.parse_args()

    if args.serve:
        from _worker_protocol import claim_stdout, serve

        stream = claim_stdout()
        segmenter = Segmenter(args.checkpoint, args.config)

        def handle_segment(request: dict) -> dict:
            return segmenter.segment(
                Path(request["video"]),
                max_duration_seconds=float(request.get("max_duration_seconds", args.max_duration_seconds)),
                max_pixels=int(request.get("max_pixels", args.max_pixels)),
            )

        serve(
            {"segment": handle_segment},
            stream,
            {"worker": "dgs", "device": segmenter.device, "model_load_seconds": segmenter.model_load_seconds},
        )
        return

    if args.video is None or args.output is None:
        parser.error("--video và --output là bắt buộc khi không dùng --serve")
    segmenter = Segmenter(args.checkpoint, args.config)
    report = segmenter.segment(
        args.video, max_duration_seconds=args.max_duration_seconds, max_pixels=args.max_pixels
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    say(f"Đã tìm {len(report['segments'])} đoạn từ {report['frame_count']} frame; lưu tại {args.output}.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        print(f"INPUT_ERROR: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(64) from exc
