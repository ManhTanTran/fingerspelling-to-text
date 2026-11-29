"""Chạy pipeline DGS → Uni-Sign trên 297 luồng How2Sign dài tái dựng."""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import tempfile
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = (
    PROJECT_ROOT
    / "test_assets"
    / "continuous_how2sign"
    / "continuous_how2sign_long"
    / "rescue_how2sign_long_297_manifest.csv"
)
DEFAULT_ANNOTATIONS = (
    PROJECT_ROOT
    / "test_assets"
    / "continuous_how2sign"
    / "continuous_how2sign_long"
    / "how2sign_realigned_test.csv"
)
DEFAULT_OUTPUT = (
    PROJECT_ROOT
    / "test_assets"
    / "continuous_how2sign"
    / "continuous_how2sign_long"
    / "continuous_pipeline_297_test"
)

sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from fingerspelling.inference.continuous_asl_service import ContinuousAslService  # noqa: E402
from benchmark_continuous_asl_pipeline import save_json, score_results  # noqa: E402


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def load_completed(path: Path) -> dict[str, dict[str, Any]]:
    completed: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return completed
    with path.open("r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                print(f"Bỏ qua dòng JSON lỗi {line_number} trong {path}.", flush=True)
                continue
            if row.get("run_status") == "success" and row.get("stream_id"):
                completed[str(row["stream_id"])] = row
    return completed


def extract_clip(source_path: Path, start_seconds: float, end_seconds: float, target: Path) -> dict[str, Any]:
    capture = cv2.VideoCapture(str(source_path))
    if not capture.isOpened():
        raise RuntimeError(f"Không mở được video nguồn: {source_path}")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if not math.isfinite(fps) or fps <= 0 or frame_count <= 0 or width <= 0 or height <= 0:
        capture.release()
        raise RuntimeError(f"Metadata video không hợp lệ: {source_path}")

    first_frame = max(0, int(round(start_seconds * fps)))
    after_last_frame = min(frame_count, int(round(end_seconds * fps)))
    if after_last_frame <= first_frame:
        capture.release()
        raise RuntimeError(f"Khoảng cắt rỗng: {start_seconds:.3f}–{end_seconds:.3f}s")

    target.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(target), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        capture.release()
        raise RuntimeError("OpenCV không khởi tạo được bộ ghi MP4 (mp4v).")

    capture.set(cv2.CAP_PROP_POS_FRAMES, first_frame)
    written = 0
    try:
        for _ in range(first_frame, after_last_frame):
            ok, frame = capture.read()
            if not ok:
                break
            writer.write(frame)
            written += 1
    finally:
        capture.release()
        writer.release()

    if written == 0:
        target.unlink(missing_ok=True)
        raise RuntimeError(f"Không trích được frame: {source_path}")
    return {
        "source_fps": fps,
        "source_width": width,
        "source_height": height,
        "source_frame_count": frame_count,
        "first_frame": first_frame,
        "end_frame_exclusive": first_frame + written,
        "written_frames": written,
        "clip_duration_seconds": written / fps,
        "clip_encoding": "OpenCV mp4v; không thay đổi pipeline/model preprocessing.",
    }


def make_reference_map(
    manifest: list[dict[str, str]], annotation_rows: list[dict[str, str]]
) -> dict[str, list[dict[str, Any]]]:
    annotations_by_video: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in annotation_rows:
        annotations_by_video[row["VIDEO_NAME"].strip()].append(
            {
                "sentence_id": row["SENTENCE_NAME"].strip(),
                "start": float(row["START_REALIGNED"]),
                "end": float(row["END_REALIGNED"]),
                "text": row["SENTENCE"].strip(),
            }
        )

    references: dict[str, list[dict[str, Any]]] = {}
    for stream in manifest:
        start = float(stream["start_seconds"])
        end = float(stream["end_seconds"])
        selected = [
            row
            for row in annotations_by_video[stream["video_name"]]
            if row["start"] >= start - 0.03 and row["end"] <= end + 0.03
        ]
        selected.sort(key=lambda row: row["start"])
        if len(selected) != int(stream["sentence_count"]):
            raise RuntimeError(
                f"Số annotation không khớp {stream['stream_id']}: "
                f"manifest={stream['sentence_count']}, tìm được={len(selected)}"
            )
        references[stream["stream_id"]] = [
            {
                "sentence_id": row["sentence_id"],
                "start": max(0.0, row["start"] - start),
                "end": max(0.0, row["end"] - start),
                "text": row["text"],
            }
            for row in selected
        ]
    return references


def update_report(
    output: Path,
    manifest: list[dict[str, str]],
    completed: dict[str, dict[str, Any]],
    references: dict[str, list[dict[str, Any]]],
    health: dict[str, Any],
    started_at: str,
) -> dict[str, Any]:
    results = []
    annotations_by_stream: dict[str, list[dict[str, Any]]] = {}
    for stream in manifest:
        stream_id = stream["stream_id"]
        if stream_id not in completed:
            continue
        row = completed[stream_id]
        results.append({"video_id": stream_id, "result": row["result"]})
        annotations_by_stream[stream_id] = references[stream_id]

    report, matched_rows = score_results(results, annotations_by_stream)
    ordered_completed = [completed[row["stream_id"]] for row in manifest if row["stream_id"] in completed]
    reference_transcripts = [
        " ".join(sentence["text"] for sentence in references[row["stream_id"]])
        for row in manifest
        if row["stream_id"] in completed
    ]
    hypothesis_transcripts = [str(row["result"].get("prediction", "")) for row in ordered_completed]
    try:
        from score_continuous_asl_metrics import metric_bundle

        text_metrics = metric_bundle(reference_transcripts, hypothesis_transcripts)
    except Exception as exc:
        text_metrics = {"unavailable_reason": f"{type(exc).__name__}: {exc}"}

    report.update(
        {
            "benchmark": "ReSCUE How2Sign-Long 297 reconstructed streams; DGS → Uni-Sign local evaluation",
            "run_status": "complete" if len(completed) == len(manifest) else "in_progress",
            "completed_stream_count": len(completed),
            "requested_stream_count": len(manifest),
            "evaluation_scope": (
                "297 streams reconstructed from the official How2Sign test realigned annotations: "
                "group adjacent sentences from the same VIDEO_NAME when the inter-sentence gap is "
                "at most 2 seconds, then retain groups with at least 2 sentences."
            ),
            "stream_duration_total_seconds": sum(float(row["duration_seconds"]) for row in manifest),
            "stream_duration_mean_seconds": (
                sum(float(row["duration_seconds"]) for row in manifest) / len(manifest) if manifest else 0
            ),
            "reconstruction_note": (
                "Count and mean duration closely match the ReSCUE paper (297; 53.69s), but this is "
                "a local rule-based reconstruction, not the authors' manually verified official manifest."
            ),
            "clip_preparation": "OpenCV frame-accurate crop to temporary mp4v MP4; inference uses the existing production pipeline.",
            "pipeline": "DGS How2Sign run_011 sentence count/boundaries → Uni-Sign How2Sign pose-only",
            "runtime_health": health,
            "translation_full_transcript_text_metrics": text_metrics,
            "paper_comparison_context": {
                "source": "ReSCUE, Table 15",
                "url": "https://arxiv.org/html/2610.03022v1",
                "unisign_direct_how2sign_long": {"bleu_1": 1.93, "bleu_4": 0.59, "rouge_l": 26.32},
                "rescue": {"bleu_1": 49.11, "bleu_2": 31.12, "bleu_3": 20.97, "bleu_4": 14.71, "rouge_l": 38.42},
                "comparability_note": (
                    "So sánh chỉ mang tính tham khảo vì manifest local được tái dựng tự động theo quy tắc gap ≤2s; "
                    "paper mô tả có bước xác minh thủ công. Đây cũng là pipeline offline upload, không phải streaming."
                ),
            },
            "started_at": started_at,
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "notes": [
                "WER là tỷ lệ lỗi từ vựng, không phải phần trăm ý nghĩa được bảo toàn.",
                "Các khoảng câu tham chiếu dùng thời gian căn chỉnh với bản dịch tiếng Anh; không khẳng định là ranh giới ngôn ngữ ASL chính xác.",
                "Không dùng oracle segmentation; DGS dự đoán số câu và vị trí cắt trước khi Uni-Sign dịch từng đoạn.",
                "297 luồng là kết quả tái dựng từ 184 video nguồn; không phải 297 file MP4 độc lập trong archive.",
            ],
        }
    )
    save_json(output / "evaluation_report.json", report)
    with (output / "matched_segments_iou_03.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as destination:
        fieldnames = list(matched_rows[0]) if matched_rows else ["video_id"]
        writer = csv.DictWriter(destination, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(matched_rows)
    with (output / "per_stream_summary.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as destination:
        fields = [
            "stream_id", "video_id", "duration_seconds", "sentence_count",
            "predicted_segments", "matched_at_iou_03", "wer", "processing_time_ms", "run_status",
        ]
        writer = csv.DictWriter(destination, fieldnames=fields)
        writer.writeheader()
        for stream in manifest:
            row = completed.get(stream["stream_id"])
            if row is None:
                continue
            item = next((entry for entry in report["per_video"] if entry["video_id"] == stream["stream_id"]), {})
            wer = item.get("micro_wer_full_transcript", {}).get("wer")
            writer.writerow(
                {
                    "stream_id": stream["stream_id"],
                    "video_id": stream["video_name"],
                    "duration_seconds": stream["duration_seconds"],
                    "sentence_count": stream["sentence_count"],
                    "predicted_segments": item.get("predicted_segments", ""),
                    "matched_at_iou_03": item.get("matched_at_iou_03", ""),
                    "wer": wer if wer is not None else "",
                    "processing_time_ms": item.get("processing_time_ms", ""),
                    "run_status": row.get("run_status", "success"),
                }
            )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Đánh giá pipeline ASL trên 297 luồng How2Sign dài.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--annotations", type=Path, default=DEFAULT_ANNOTATIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--max-streams", type=int, default=0, help="0 nghĩa là chạy toàn bộ 297 luồng.")
    parser.add_argument("--no-resume", action="store_true", help="Bỏ qua kết quả đã lưu và chạy lại từ đầu.")
    args = parser.parse_args()

    manifest = read_csv(args.manifest.resolve())
    if args.max_streams > 0:
        manifest = manifest[: args.max_streams]
    if not manifest:
        raise RuntimeError("Manifest không có luồng để chạy.")
    annotation_rows = read_csv(args.annotations.resolve())
    references = make_reference_map(manifest, annotation_rows)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    results_path = output / "predictions.jsonl"
    completed = {} if args.no_resume else load_completed(results_path)
    manifest_ids = {row["stream_id"] for row in manifest}
    completed = {key: value for key, value in completed.items() if key in manifest_ids}

    maximum_duration = max(float(row["duration_seconds"]) for row in manifest)
    service = ContinuousAslService(
        project_root=PROJECT_ROOT,
        max_duration_seconds=maximum_duration + 2.0,
        timeout_seconds=7200,
    )
    health = service.health_info()
    if not health["configured"]:
        raise RuntimeError("Thiếu runtime hoặc checkpoint: " + "; ".join(health["blockers"]))
    print("Runtime pipeline:", health["pipeline"], flush=True)
    print("Thiết bị Uni-Sign:", health["pose_device"], flush=True)
    print(f"Luồng trong lượt chạy: {len(manifest)}; đã có kết quả thành công: {len(completed)}.", flush=True)
    print(f"Tổng thời lượng video: {sum(float(r['duration_seconds']) for r in manifest) / 3600:.3f} giờ.", flush=True)

    started_at = datetime.now(timezone.utc).isoformat()
    mode = "a" if results_path.is_file() and not args.no_resume else "w"
    with results_path.open(mode, encoding="utf-8", newline="\n") as destination:
        for index, stream in enumerate(manifest, start=1):
            stream_id = stream["stream_id"]
            if stream_id in completed:
                print(f"[{index}/{len(manifest)}] Đã có, bỏ qua: {stream_id}", flush=True)
                continue
            source = Path(stream["source_video_path"])
            if not source.is_file():
                raise FileNotFoundError(f"Thiếu video nguồn {stream_id}: {source}")
            print(
                f"[{index}/{len(manifest)}] Đang cắt và chạy {stream_id} "
                f"({float(stream['duration_seconds']):.1f}s, {stream['sentence_count']} câu).",
                flush=True,
            )
            started = time.perf_counter()
            try:
                with tempfile.TemporaryDirectory(prefix="how2sign-297-") as temp_dir:
                    clip_path = Path(temp_dir) / "stream.mp4"
                    crop_metadata = extract_clip(
                        source,
                        float(stream["start_seconds"]),
                        float(stream["end_seconds"]),
                        clip_path,
                    )
                    prediction = service.predict_path(clip_path)
                    result = prediction.to_dict()
                record = {
                    "stream_id": stream_id,
                    "run_status": "success",
                    "manifest": stream,
                    "reference_sentences": references[stream_id],
                    "crop_metadata": crop_metadata,
                    "wall_clock_seconds": time.perf_counter() - started,
                    "result": result,
                }
                destination.write(json.dumps(record, ensure_ascii=False) + "\n")
                destination.flush()
                completed[stream_id] = record
                print(
                    f"Xong {stream_id}: {result['segment_count']} đoạn; "
                    f"{result['processing_time_ms'] / 1000:.1f}s xử lý, "
                    f"{record['wall_clock_seconds']:.1f}s thực tế; thiết bị {result['device']}.",
                    flush=True,
                )
            except Exception as exc:
                record = {
                    "stream_id": stream_id,
                    "run_status": "error",
                    "manifest": stream,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "wall_clock_seconds": time.perf_counter() - started,
                }
                destination.write(json.dumps(record, ensure_ascii=False) + "\n")
                destination.flush()
                print(f"Lỗi {stream_id}: {type(exc).__name__}: {exc}", flush=True)
                continue

            report = update_report(output, manifest, completed, references, health, started_at)
            boundary_f1 = report["boundary_metrics_temporal_iou"]["0.3"]["f1"]
            wer = report["translation_full_transcript_micro"]["wer"]
            print(
                f"Tiến độ {len(completed)}/{len(manifest)}; "
                f"F1 boundary@0.3={boundary_f1:.3f}; WER tạm tính={wer:.3f}.",
                flush=True,
            )

    report = update_report(output, manifest, completed, references, health, started_at)
    report["run_status"] = "complete" if len(completed) == len(manifest) else "partial_with_errors"
    report["failed_stream_count"] = len(manifest) - len(completed)
    save_json(output / "evaluation_report.json", report)
    print(f"Kết thúc lượt chạy: {len(completed)}/{len(manifest)} luồng thành công.", flush=True)
    print(f"Báo cáo: {output / 'evaluation_report.json'}", flush=True)
    print(f"Dự đoán tăng dần: {results_path}", flush=True)


if __name__ == "__main__":
    main()
