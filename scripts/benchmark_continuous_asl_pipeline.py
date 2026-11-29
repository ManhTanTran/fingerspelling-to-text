"""Benchmark DGS sentence segmentation + Uni-Sign on local How2Sign videos."""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fingerspelling.inference.continuous_asl_service import ContinuousAslService


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = PROJECT_ROOT / "test_assets" / "continuous_how2sign" / "selected_video_manifest.csv"
DEFAULT_ANNOTATIONS = PROJECT_ROOT / "test_assets" / "continuous_how2sign" / "selected_sentence_annotations.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "test_assets" / "continuous_how2sign" / "continuous_pipeline_benchmark"


def tokens(text: str) -> list[str]:
    """Chuẩn hóa giống bộ chấm WER Uni-Sign pilot trong repo."""
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", html.unescape(text).lower())


def edit_counts(reference: str, hypothesis: str) -> dict[str, int]:
    ref, hyp = tokens(reference), tokens(hypothesis)
    costs = [[0] * (len(hyp) + 1) for _ in range(len(ref) + 1)]
    backs: list[list[str | None]] = [[None] * (len(hyp) + 1) for _ in range(len(ref) + 1)]
    for i in range(1, len(ref) + 1):
        costs[i][0], backs[i][0] = i, "D"
    for j in range(1, len(hyp) + 1):
        costs[0][j], backs[0][j] = j, "I"
    for i in range(1, len(ref) + 1):
        for j in range(1, len(hyp) + 1):
            if ref[i - 1] == hyp[j - 1]:
                costs[i][j], backs[i][j] = costs[i - 1][j - 1], "="
            else:
                options = [
                    (costs[i - 1][j - 1] + 1, "S"),
                    (costs[i - 1][j] + 1, "D"),
                    (costs[i][j - 1] + 1, "I"),
                ]
                costs[i][j], backs[i][j] = min(options)
    result = {"S": 0, "D": 0, "I": 0}
    i, j = len(ref), len(hyp)
    while i or j:
        operation = backs[i][j]
        if operation in ("=", "S"):
            if operation == "S":
                result["S"] += 1
            i, j = i - 1, j - 1
        elif operation == "D":
            result["D"] += 1
            i -= 1
        else:
            result["I"] += 1
            j -= 1
    return {"reference_words": len(ref), **result}


def interval_iou(a: dict[str, float], b: dict[str, float]) -> float:
    intersection = max(0.0, min(a["end"], b["end"]) - max(a["start"], b["start"]))
    union = max(a["end"], b["end"]) - min(a["start"], b["start"])
    return intersection / union if union > 0 else 0.0


def match_segments(
    predicted: list[dict[str, Any]], references: list[dict[str, Any]], threshold: float
) -> list[tuple[float, int, int]]:
    candidates = sorted(
        (
            (interval_iou(pred, ref), pred_index, ref_index)
            for pred_index, pred in enumerate(predicted)
            for ref_index, ref in enumerate(references)
        ),
        reverse=True,
    )
    used_predictions: set[int] = set()
    used_references: set[int] = set()
    pairs = []
    for iou, pred_index, ref_index in candidates:
        if iou < threshold:
            break
        if pred_index not in used_predictions and ref_index not in used_references:
            used_predictions.add(pred_index)
            used_references.add(ref_index)
            pairs.append((iou, pred_index, ref_index))
    return pairs


def aggregate_edits(rows: list[tuple[str, str]]) -> dict[str, Any]:
    totals = {"reference_words": 0, "S": 0, "D": 0, "I": 0}
    for reference, hypothesis in rows:
        counts = edit_counts(reference, hypothesis)
        for key, value in counts.items():
            totals[key] += value
    edits = totals["S"] + totals["D"] + totals["I"]
    return {**totals, "edit_count": edits, "wer": edits / totals["reference_words"] if totals["reference_words"] else None}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def score_results(
    video_results: list[dict[str, Any]],
    annotations_by_video: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    boundary_counts = {
        threshold: {"matched": 0, "predicted": 0, "references": 0}
        for threshold in (0.1, 0.3, 0.5)
    }
    full_text_rows: list[tuple[str, str]] = []
    matched_text_rows: list[tuple[str, str]] = []
    segment_rows: list[dict[str, Any]] = []
    per_video = []
    total_duration = 0.0
    total_processing_ms = 0.0
    total_predicted_segments = 0
    total_references = 0

    for item in video_results:
        video_id = item["video_id"]
        result = item["result"]
        references = sorted(annotations_by_video[video_id], key=lambda row: row["start"])
        predicted = [
            {
                "index": int(row["index"]),
                "start": float(row["start_seconds"]),
                "end": float(row["end_seconds"]),
                "translation": str(row.get("translation", "")),
            }
            for row in result["segments"]
        ]
        refs_for_iou = [{"start": row["start"], "end": row["end"]} for row in references]
        video_pairs = {
            threshold: match_segments(predicted, refs_for_iou, threshold)
            for threshold in boundary_counts
        }
        for threshold, pairs in video_pairs.items():
            boundary_counts[threshold]["matched"] += len(pairs)
            boundary_counts[threshold]["predicted"] += len(predicted)
            boundary_counts[threshold]["references"] += len(references)

        ref_text = " ".join(row["text"] for row in references)
        hyp_text = " ".join(row["translation"] for row in predicted if row["translation"])
        full_text_rows.append((ref_text, hyp_text))
        matched_at_03 = video_pairs[0.3]
        for iou, pred_index, ref_index in matched_at_03:
            pred = predicted[pred_index]
            ref = references[ref_index]
            matched_text_rows.append((ref["text"], pred["translation"]))
            segment_rows.append({
                "video_id": video_id,
                "segment_index": pred["index"],
                "pred_start_seconds": pred["start"],
                "pred_end_seconds": pred["end"],
                "reference_sentence_id": ref["sentence_id"],
                "reference_start_seconds": ref["start"],
                "reference_end_seconds": ref["end"],
                "temporal_iou": iou,
                "reference": ref["text"],
                "prediction": pred["translation"],
            })

        duration = float(result["input_duration_seconds"])
        processing = float(result["processing_time_ms"])
        total_duration += duration
        total_processing_ms += processing
        total_predicted_segments += len(predicted)
        total_references += len(references)
        per_video.append({
            "video_id": video_id,
            "duration_seconds": duration,
            "reference_sentences": len(references),
            "predicted_segments": len(predicted),
            "matched_at_iou_03": len(matched_at_03),
            "missed_references_at_iou_03": len(references) - len(matched_at_03),
            "unmatched_predictions_at_iou_03": len(predicted) - len(matched_at_03),
            "micro_wer_full_transcript": aggregate_edits([(ref_text, hyp_text)]),
            "processing_time_ms": processing,
            "stage_timings_ms": result["stage_timings_ms"],
        })

    boundary_metrics = {}
    for threshold, counts in boundary_counts.items():
        precision = counts["matched"] / counts["predicted"] if counts["predicted"] else 0.0
        recall = counts["matched"] / counts["references"] if counts["references"] else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        boundary_metrics[str(threshold)] = {**counts, "precision": precision, "recall": recall, "f1": f1}

    report = {
        "benchmark": "How2Sign local 5-video continuous ASL end-to-end pilot",
        "video_count": len(video_results),
        "reference_sentence_count": total_references,
        "predicted_segment_count": total_predicted_segments,
        "total_video_duration_seconds": total_duration,
        "mean_processing_seconds_per_video_second": total_processing_ms / 1000 / total_duration if total_duration else None,
        "boundary_metrics_temporal_iou": boundary_metrics,
        "translation_full_transcript_micro": aggregate_edits(full_text_rows),
        "translation_matched_segments_iou_0_3_micro": aggregate_edits(matched_text_rows),
        "matched_segment_count_iou_0_3": len(matched_text_rows),
        "per_video": per_video,
        "notes": [
            "WER is exploratory word error, not semantic accuracy or percent of meaning preserved.",
            "Boundary references are English translation alignments and may not be linguistic ASL boundaries.",
            "The five local videos were selected for high annotation counts; this is a small, biased pilot, not the full official test set.",
            "The integrated pipeline uses the predicted sentence boundaries; no oracle segmentation is included in this run.",
        ],
    }
    return report, segment_rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Chấm DGS + Uni-Sign trên video How2Sign liên tục.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--annotations", type=Path, default=DEFAULT_ANNOTATIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--max-videos", type=int, default=5)
    parser.add_argument("--max-duration-seconds", type=float, default=360.0)
    parser.add_argument("--resume", action="store_true", help="Dùng lại kết quả JSON đã có cho từng video.")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    manifest_rows = read_csv(args.manifest.resolve())[: args.max_videos]
    annotation_rows = read_csv(args.annotations.resolve())
    annotations_by_video: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in annotation_rows:
        name = row["VIDEO_NAME"].strip()
        annotations_by_video[name].append({
            "sentence_id": row["SENTENCE_NAME"].strip(),
            "start": float(row["START_REALIGNED"]),
            "end": float(row["END_REALIGNED"]),
            "text": row["SENTENCE"].strip(),
        })

    if not manifest_rows:
        raise RuntimeError("Manifest không có video để benchmark.")
    max_duration = max(args.max_duration_seconds, max(float(row["end_s"]) + 5 for row in manifest_rows))
    service = ContinuousAslService(
        project_root=PROJECT_ROOT,
        max_duration_seconds=max_duration,
        timeout_seconds=7200,
    )
    health = service.health_info()
    if not health["configured"]:
        raise RuntimeError("Thiếu runtime hoặc checkpoint: " + "; ".join(health["blockers"]))

    results: list[dict[str, Any]] = []
    for index, row in enumerate(manifest_rows, start=1):
        video_id = row["name"].strip()
        video_path = Path(row["path"])
        result_path = output / f"{video_id}.json"
        if not video_path.is_file():
            raise FileNotFoundError(f"Thiếu video How2Sign: {video_path}")
        if video_id not in annotations_by_video:
            raise RuntimeError(f"Không có annotation cho {video_id}.")
        print(f"Đang chạy video {index}/{len(manifest_rows)}: {video_id}.", flush=True)
        if args.resume and result_path.is_file():
            result = json.loads(result_path.read_text(encoding="utf-8"))
            print(f"Dùng lại kết quả đã lưu: {result_path}.", flush=True)
        else:
            started = time.perf_counter()
            prediction = service.predict_path(video_path)
            result = prediction.to_dict()
            result["wall_clock_seconds"] = time.perf_counter() - started
            save_json(result_path, result)
            print(
                f"Xong {video_id}: {result['segment_count']} đoạn, "
                f"{result['processing_time_ms'] / 1000:.1f} giây xử lý.",
                flush=True,
            )
        results.append({"video_id": video_id, "result": result})
        report, matched_rows = score_results(results, annotations_by_video)
        report["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["runtime_health"] = health
        report["model_versions"] = sorted({item["result"]["model_version"] for item in results})
        save_json(output / "evaluation_report.json", report)
        with (output / "matched_segments_iou_03.csv").open("w", encoding="utf-8-sig", newline="") as destination:
            writer = csv.DictWriter(destination, fieldnames=list(matched_rows[0]) if matched_rows else ["video_id"])
            writer.writeheader()
            writer.writerows(matched_rows)
        print(
            f"Tạm tính: {report['reference_sentence_count']} nhãn, "
            f"{report['predicted_segment_count']} đoạn dự đoán; "
            f"F1 boundary@0.3={report['boundary_metrics_temporal_iou']['0.3']['f1']:.3f}; "
            f"WER toàn transcript={report['translation_full_transcript_micro']['wer']:.3f}.",
            flush=True,
        )

    print(f"Đã lưu báo cáo tại {output / 'evaluation_report.json'}.", flush=True)


if __name__ == "__main__":
    main()
