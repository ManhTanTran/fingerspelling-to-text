"""Đo batch inference Uni-Sign trên video thật và so với batch tuần tự."""
from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from translate_continuous_segments_unisign import Translator


def parse_int_list(value: str) -> list[int]:
    sizes = sorted({int(item.strip()) for item in value.split(",") if item.strip()})
    if not sizes or sizes[0] < 1:
        raise argparse.ArgumentTypeError("Các batch size phải là số nguyên dương.")
    return sizes


def main() -> None:
    parser = argparse.ArgumentParser(description="So sánh dịch tuần tự với batch Uni-Sign.")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--segments", type=Path, required=True)
    parser.add_argument("--unisign-root", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--pose-device", choices=("cpu", "cuda", "auto"), default="cuda")
    parser.add_argument("--batch-sizes", type=parse_int_list, default=parse_int_list("1,2,4,6"))
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats phải ít nhất là 1.")

    video = args.video.resolve()
    segments_path = args.segments.resolve()
    output_path = args.output.resolve()
    root = args.unisign_root.resolve()
    checkpoint = args.checkpoint.resolve()
    segment_report = json.loads(segments_path.read_text(encoding="utf-8"))

    translator = Translator(root, checkpoint, args.pose_device)
    pose = translator.extract_pose(video)
    torch = translator.torch

    def run_once(batch_size: int) -> tuple[dict, float, float | None]:
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
            torch.cuda.synchronize()
        started = time.perf_counter()
        result = translator.translate(video, pose, segment_report, batch_size=batch_size)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
            peak_memory_gib = torch.cuda.max_memory_allocated() / (1024 ** 3)
        else:
            peak_memory_gib = None
        return result, time.perf_counter() - started, peak_memory_gib

    failures: dict[int, str] = {}
    for size in args.batch_sizes:
        print(f"Khởi động lượt đo batch size {size}...", flush=True)
        try:
            run_once(size)
        except Exception as exc:  # noqa: BLE001 - ghi nhận cả OOM thay vì mất toàn bộ lượt đo
            failures[size] = f"{type(exc).__name__}: {exc}"
            print(f"Batch size {size} không chạy được: {failures[size]}", flush=True)
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    measurements: dict[int, list[dict]] = {size: [] for size in args.batch_sizes}
    for repeat in range(args.repeats):
        for size in args.batch_sizes:
            if size in failures:
                continue
            print(f"Lượt đo {repeat + 1}/{args.repeats} · batch size {size}...", flush=True)
            try:
                result, elapsed_seconds, peak_memory_gib = run_once(size)
                measurements[size].append({
                    "elapsed_seconds": elapsed_seconds,
                    "reported_translation_seconds": result["translation_seconds"],
                    "peak_gpu_memory_gib": peak_memory_gib,
                    "segment_translations": [item["translation"] for item in result["segments"]],
                    "prediction": result["prediction"],
                })
            except Exception as exc:  # noqa: BLE001 - tiếp tục với kích thước batch kế tiếp
                failures[size] = f"{type(exc).__name__}: {exc}"
                print(f"Batch size {size} gặp lỗi: {failures[size]}", flush=True)
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

    baseline_runs = measurements.get(1) or []
    if not baseline_runs:
        raise RuntimeError("Không chạy được batch size 1 để làm đối chứng.")
    baseline_texts = baseline_runs[0]["segment_translations"]
    baseline_seconds = statistics.median(
        item["reported_translation_seconds"] for item in baseline_runs
    )

    results = []
    for size in args.batch_sizes:
        runs = measurements[size]
        if not runs:
            results.append({"batch_size": size, "error": failures.get(size, "Không có lượt đo.")})
            continue
        elapsed_values = [item["reported_translation_seconds"] for item in runs]
        segment_texts = runs[0]["segment_translations"]
        repeat_texts = [item["segment_translations"] for item in runs]
        unstable_indices = [
            index + 1
            for index in range(len(segment_texts))
            if any(texts[index] != segment_texts[index] for texts in repeat_texts[1:])
        ]
        results.append({
            "batch_size": size,
            "median_translation_seconds": round(statistics.median(elapsed_values), 4),
            "runs_seconds": [round(value, 4) for value in elapsed_values],
            "speedup_vs_batch_1": round(
                baseline_seconds / statistics.median(elapsed_values), 4
            ),
            "exact_segment_text_match_vs_batch_1": segment_texts == baseline_texts,
            "stable_across_timed_repeats": not unstable_indices,
            "repeat_mismatch_segment_indices": unstable_indices,
            "peak_gpu_memory_gib_max": round(
                max(
                    item["peak_gpu_memory_gib"]
                    for item in runs
                    if item["peak_gpu_memory_gib"] is not None
                ),
                4,
            ) if any(item["peak_gpu_memory_gib"] is not None for item in runs) else None,
            "segment_translations": segment_texts,
        })

    report = {
        "protocol": "same real video, DGS boundaries, RTMPose poses, checkpoint, frame sampling, beam=4, max_new_tokens=100; only Uni-Sign inference batch size changes",
        "video": str(video),
        "video_duration_seconds": pose["frame_count"] / pose["fps"],
        "frame_count": pose["frame_count"],
        "segment_count": len(segment_report["segments"]),
        "segment_frame_counts": [int(item["frame_count"]) for item in segment_report["segments"]],
        "pose_extraction_seconds": round(pose["rtmpose_seconds"], 4),
        "device": str(translator.device),
        "dtype": str(translator.dtype),
        "pose_device": translator.pose_device,
        "pose_providers": translator.providers,
        "warmup_runs_per_batch_size": 1,
        "timed_repeats": args.repeats,
        "model_load_seconds": translator.model_load_seconds,
        "failures": failures,
        "results": results,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
