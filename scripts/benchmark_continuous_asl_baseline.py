"""So sánh Uni-Sign nguyên video với DGS cắt đoạn + Uni-Sign trên How2Sign."""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from benchmark_continuous_asl_pipeline import (
    DEFAULT_ANNOTATIONS,
    DEFAULT_MANIFEST,
    aggregate_edits,
    read_csv,
    save_json,
)
from fingerspelling.inference.continuous_asl_service import ContinuousAslService


INTEGRATED_DIR = PROJECT_ROOT / "test_assets" / "continuous_how2sign" / "continuous_pipeline_benchmark"
DEFAULT_OUTPUT = PROJECT_ROOT / "test_assets" / "continuous_how2sign" / "continuous_baseline_benchmark"


def stream_worker(command: list[str], *, cwd: Path, env: dict[str, str], timeout: float) -> None:
    started = time.monotonic()
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    assert process.stdout is not None
    try:
        for line in process.stdout:
            print(f"  {line.rstrip()}", flush=True)
            if time.monotonic() - started > timeout:
                process.kill()
                raise TimeoutError("Uni-Sign nguyên video vượt quá thời gian chờ.")
    finally:
        process.stdout.close()
    return_code = process.wait()
    if return_code:
        raise RuntimeError(f"Worker Uni-Sign lỗi với mã {return_code}.")


def read_annotations(path: Path) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in read_csv(path):
        video_id = row["VIDEO_NAME"].strip()
        grouped.setdefault(video_id, []).append({
            "sentence_id": row["SENTENCE_NAME"].strip(),
            "start": float(row["START_REALIGNED"]),
            "end": float(row["END_REALIGNED"]),
            "text": row["SENTENCE"].strip(),
        })
    for rows in grouped.values():
        rows.sort(key=lambda item: item["start"])
    return grouped


def main() -> None:
    parser = argparse.ArgumentParser(description="So sánh baseline Uni-Sign với pipeline DGS + Uni-Sign.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--annotations", type=Path, default=DEFAULT_ANNOTATIONS)
    parser.add_argument("--integrated-dir", type=Path, default=INTEGRATED_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--max-videos", type=int, default=5)
    parser.add_argument("--resume", action="store_true", help="Dùng lại output baseline JSON đã có.")
    args = parser.parse_args()

    manifest = read_csv(args.manifest.resolve())[: args.max_videos]
    annotations = read_annotations(args.annotations.resolve())
    output_dir = args.output.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    service = ContinuousAslService(project_root=PROJECT_ROOT, max_duration_seconds=360.0, timeout_seconds=7200)
    health = service.health_info()
    if not health["configured"]:
        raise RuntimeError("Runtime chưa sẵn sàng: " + "; ".join(health["blockers"]))

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    baseline_rows: list[dict[str, Any]] = []
    baseline_texts: list[tuple[str, str]] = []
    integrated_texts: list[tuple[str, str]] = []
    comparison_rows: list[dict[str, Any]] = []

    for index, item in enumerate(manifest, start=1):
        video_id = item["name"].strip()
        video_path = Path(item["path"]).resolve()
        integrated_path = args.integrated_dir.resolve() / f"{video_id}.json"
        baseline_path = output_dir / f"{video_id}.json"
        if not video_path.is_file():
            raise FileNotFoundError(f"Thiếu video: {video_path}")
        if not integrated_path.is_file():
            raise FileNotFoundError(f"Thiếu kết quả pipeline tích hợp: {integrated_path}")
        if video_id not in annotations:
            raise RuntimeError(f"Thiếu nhãn How2Sign cho {video_id}.")

        integrated = json.loads(integrated_path.read_text(encoding="utf-8"))
        frame_count = int(integrated["input_frames"])
        duration = float(integrated["input_duration_seconds"])
        fps = float(integrated["input_fps"])
        full_segment_report = {
            "frame_count": frame_count,
            "fps": fps,
            "duration_seconds": duration,
            "predicted_sentence_count": 1,
            "segments": [{
                "index": 1,
                "start_frame": 0,
                "end_frame_exclusive": frame_count,
                "start_seconds": 0.0,
                "end_seconds": duration,
            }],
        }
        segment_path = output_dir / f"{video_id}.whole_video_input.json"
        segment_path.write_text(json.dumps(full_segment_report, ensure_ascii=False, indent=2), encoding="utf-8")

        if args.resume and baseline_path.is_file():
            baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
            print(f"[{index}/{len(manifest)}] Dùng lại baseline đã lưu: {video_id}.", flush=True)
        else:
            print(f"[{index}/{len(manifest)}] Baseline Uni-Sign nguyên video: {video_id} ({duration:.1f} giây).", flush=True)
            command = [
                str(service.unisign_runtime_python), str(service.translator_worker),
                "--video", str(video_path),
                "--segments", str(segment_path),
                "--unisign-root", str(service.unisign_root),
                "--checkpoint", str(service.unisign_checkpoint),
                "--output", str(baseline_path),
                "--pose-device", service.pose_device,
            ]
            started = time.perf_counter()
            stream_worker(command, cwd=PROJECT_ROOT, env=env, timeout=7200)
            baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
            baseline["benchmark_wall_clock_seconds"] = time.perf_counter() - started
            save_json(baseline_path, baseline)

        if not baseline.get("strict_load"):
            raise RuntimeError(f"Uni-Sign checkpoint không strict-load cho {video_id}.")
        reference = " ".join(row["text"] for row in annotations[video_id])
        baseline_prediction = str(baseline.get("prediction", "")).strip()
        integrated_prediction = str(integrated.get("prediction", "")).strip()
        baseline_texts.append((reference, baseline_prediction))
        integrated_texts.append((reference, integrated_prediction))
        baseline_rows.append({
            "video_id": video_id,
            "duration_seconds": duration,
            "reference_sentences": len(annotations[video_id]),
            "reference_words": len(reference.split()),
            "baseline_prediction": baseline_prediction,
            "baseline_word_count": len(baseline_prediction.split()),
            "sampled_frame_count": baseline.get("segments", [{}])[0].get("sampled_frame_count"),
            "frame_count": frame_count,
            "processing_seconds": baseline.get("benchmark_wall_clock_seconds"),
        })
        base_metric = aggregate_edits([(reference, baseline_prediction)])
        integrated_metric = aggregate_edits([(reference, integrated_prediction)])
        comparison_rows.append({
            "video_id": video_id,
            "reference_words": base_metric["reference_words"],
            "unisign_whole_video_wer": base_metric["wer"],
            "dgs_then_unisign_wer": integrated_metric["wer"],
            "wer_delta_integrated_minus_baseline": integrated_metric["wer"] - base_metric["wer"],
            "baseline_substitutions": base_metric["S"],
            "baseline_deletions": base_metric["D"],
            "baseline_insertions": base_metric["I"],
            "integrated_substitutions": integrated_metric["S"],
            "integrated_deletions": integrated_metric["D"],
            "integrated_insertions": integrated_metric["I"],
        })
        print(
            f"  Xong {video_id}: baseline WER={base_metric['wer']:.3f}; "
            f"DGS + Uni-Sign WER={integrated_metric['wer']:.3f}.",
            flush=True,
        )

    baseline_metric = aggregate_edits(baseline_texts)
    integrated_metric = aggregate_edits(integrated_texts)
    delta = integrated_metric["wer"] - baseline_metric["wer"]
    relative = delta / baseline_metric["wer"] if baseline_metric["wer"] else None
    total_seconds = sum(float(row["duration_seconds"]) for row in baseline_rows)
    total_runtime = sum(float(row["processing_seconds"] or 0) for row in baseline_rows)
    report = {
        "benchmark": "How2Sign available local continuous test cohort: Uni-Sign whole-video baseline vs DGS + Uni-Sign",
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "video_count": len(manifest),
        "reference_sentence_count": sum(len(annotations[row["name"].strip()]) for row in manifest),
        "video_duration_seconds": total_seconds,
        "runtime_health": health,
        "baseline_definition": "One Uni-Sign inference per whole raw video; identical How2Sign pose-only checkpoint, RTMPose pose extraction, 256-frame cap, beam=4 and max_new_tokens=100. No DGS segmentation.",
        "integrated_definition": "Previously measured DGS run11 predicted sentence boundaries followed by the same Uni-Sign checkpoint/preprocessing on each predicted segment.",
        "normalization": "WER uses the same tokenizer/normalization and micro aggregation in both systems.",
        "baseline_unisign_whole_video": baseline_metric,
        "integrated_dgs_then_unisign": integrated_metric,
        "wer_delta_integrated_minus_baseline": delta,
        "relative_wer_change_integrated_vs_baseline": relative,
        "interpretation": "Lower WER is better. Positive delta means the integrated pipeline has higher WER than Uni-Sign on full videos; WER is not semantic accuracy or percent meaning preserved.",
        "per_video": comparison_rows,
        "baseline_runtime_seconds": total_runtime,
        "notes": [
            "Only the five locally downloaded How2Sign test videos were run; this is the complete local pilot, not the full official How2Sign test split.",
            "The five-video subset was selected by high annotation counts and is not representative sampling.",
            "The baseline asks a sentence-level model to translate a long continuous video as one sample, capped at 256 sampled frames. It is a useful no-segmentation ablation, not the official Uni-Sign benchmark protocol.",
            "How2Sign English translation timestamps are approximate alignment references, not definitive ASL semantic labels.",
        ],
    }
    save_json(output_dir / "comparison_report.json", report)
    with (output_dir / "comparison_per_video.csv").open("w", encoding="utf-8-sig", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=list(comparison_rows[0]))
        writer.writeheader()
        writer.writerows(comparison_rows)
    with (output_dir / "baseline_transcripts.csv").open("w", encoding="utf-8-sig", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=list(baseline_rows[0]))
        writer.writeheader()
        writer.writerows(baseline_rows)

    print("\n=== KẾT QUẢ SO SÁNH ===", flush=True)
    print(f"Video: {len(manifest)} · nhãn câu: {report['reference_sentence_count']} · {total_seconds:.1f} giây.", flush=True)
    print(f"Uni-Sign nguyên video WER: {baseline_metric['wer']:.4f} ({baseline_metric['edit_count']}/{baseline_metric['reference_words']} edits).", flush=True)
    print(f"DGS + Uni-Sign WER: {integrated_metric['wer']:.4f} ({integrated_metric['edit_count']}/{integrated_metric['reference_words']} edits).", flush=True)
    print(f"Chênh lệch WER (tích hợp − baseline): {delta:+.4f} ({delta * 100:+.2f} điểm phần trăm).", flush=True)
    print(f"Báo cáo: {output_dir / 'comparison_report.json'}", flush=True)


if __name__ == "__main__":
    main()
