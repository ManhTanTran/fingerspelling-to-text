"""Đánh giá Qwen đa phương thức với video và bản nháp Uni-Sign trên 297 stream."""
from __future__ import annotations

import argparse
import base64
import csv
import difflib
import hashlib
import html
import json
import os
import re
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from benchmark_continuous_asl_pipeline import aggregate_edits, edit_counts, tokens  # noqa: E402
from score_continuous_asl_metrics import metric_bundle  # noqa: E402
from fingerspelling.inference.openrouter_corrector import load_environment_file  # noqa: E402

load_environment_file(ROOT / ".env")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = ROOT / "test_assets" / "continuous_how2sign" / "continuous_how2sign_long"
SOURCE_DIR = BASE_DIR / "continuous_pipeline_297_test"
MANIFEST_PATH = BASE_DIR / "rescue_how2sign_long_297_manifest.csv"
PREDICTIONS_PATH = SOURCE_DIR / "predictions.jsonl"
OUT_DIR = SOURCE_DIR / "video_llm_qwen3_8_omni"
CACHE_PATH = OUT_DIR / "segment_reviews.jsonl"
REPORT_PATH = OUT_DIR / "report.json"
SEGMENT_CSV_PATH = OUT_DIR / "segment_results.csv"
MODEL = os.environ.get("OPENROUTER_VIDEO_MODEL", "qwen/qwen3.8-omni-flash")
API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
API_URL = "https://openrouter.ai/api/v1/chat/completions"
PROMPT_VERSION = "video-plus-unisign-draft-v1"
SYSTEM_PROMPT = (
    "You are a cautious ASL-to-English transcript verifier. You receive a silent video of one "
    "predicted DGS segment and a Uni-Sign draft. Judge only whether the visible signing supports "
    "the draft. Do not infer content from audio (the supplied clip is silent), titles, or outside "
    "knowledge. Previous and next drafts are weak context only. If the signs are unclear, incomplete, "
    "or not confidently interpretable, preserve the exact draft and choose UNCERTAIN or KEEP. "
    "Only choose REVISE when the video gives clear visual evidence for a better English rendering. "
    "Do not add facts, names, numbers, or words based only on grammar. Return one JSON object with "
    "keys decision (KEEP, REVISE, or UNCERTAIN), text (complete segment transcript), and reason "
    "(brief). For KEEP/UNCERTAIN, text must exactly equal the supplied draft."
)


def json_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_inputs() -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as source:
        manifest = list(csv.DictReader(source))
    records = [
        json.loads(line)
        for line in PREDICTIONS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_id = {
        item["stream_id"]: item
        for item in records
        if item.get("run_status") == "success" and item.get("result", {}).get("segments")
    }
    if len(manifest) != 297 or len(by_id) != 297:
        raise RuntimeError(f"Cần đủ 297 stream; manifest={len(manifest)}, dự đoán={len(by_id)}.")

    jobs: list[dict[str, Any]] = []
    baseline_by_stream: dict[str, dict[str, Any]] = {}
    for row in manifest:
        stream_id = row["stream_id"]
        record = by_id.get(stream_id)
        if record is None:
            raise RuntimeError(f"Thiếu kết quả Uni-Sign cho {stream_id}.")
        crop = record.get("crop_metadata") or {}
        source_path = Path(row["source_video_path"])
        if not source_path.is_file():
            raise FileNotFoundError(f"Thiếu video nguồn: {source_path}")
        first_frame = int(crop.get("first_frame", -1))
        source_fps = float(crop.get("source_fps", 0))
        if first_frame < 0 or source_fps <= 0:
            raise RuntimeError(f"Metadata crop không hợp lệ cho {stream_id}.")

        segments = record["result"]["segments"]
        draft_texts = [str(segment.get("translation", "")).strip() for segment in segments]
        if not draft_texts or " ".join(draft_texts).strip() != str(record["result"].get("prediction", "")).strip():
            raise RuntimeError(f"Các đoạn DGS không khớp transcript Uni-Sign: {stream_id}")
        baseline_by_stream[stream_id] = {
            "reference": row["reference_text"].strip(),
            "draft_segments": draft_texts,
            "duration_seconds": float(row["duration_seconds"]),
        }

        for index, segment in enumerate(segments):
            relative_start = int(segment["start_frame"])
            relative_end = int(segment["end_frame_exclusive"])
            if relative_end <= relative_start:
                raise RuntimeError(f"Đoạn DGS rỗng: {stream_id} / {index + 1}.")
            start_frame = first_frame + relative_start
            end_frame = first_frame + relative_end
            jobs.append({
                "job_id": f"{stream_id}::segment_{index + 1:03d}",
                "stream_id": stream_id,
                "video_name": row["video_name"],
                "source_path": str(source_path),
                "source_fps": source_fps,
                "start_frame": start_frame,
                "end_frame_exclusive": end_frame,
                "duration_seconds": (end_frame - start_frame) / source_fps,
                "segment_index": index,
                "draft": draft_texts[index],
                "previous": draft_texts[index - 1] if index else "",
                "next": draft_texts[index + 1] if index + 1 < len(draft_texts) else "",
            })

    if len(jobs) != 2486:
        raise RuntimeError(f"Cần 2.486 đoạn DGS; tìm thấy {len(jobs)}.")
    source_digest = hashlib.sha256()
    for path in (MANIFEST_PATH, PREDICTIONS_PATH):
        source_digest.update(path.name.encode("utf-8"))
        source_digest.update(path.read_bytes())
    return jobs, [
        {"stream_id": row["stream_id"], **baseline_by_stream[row["stream_id"]]}
        for row in manifest
    ], source_digest.hexdigest()


def select_pilot(jobs: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    if limit <= 0 or limit >= len(jobs):
        return jobs
    ordered = sorted(jobs, key=lambda row: row["duration_seconds"])
    picked: list[dict[str, Any]] = []
    seen: set[str] = set()
    for slot in range(limit):
        target = round((slot + 0.5) * (len(ordered) - 1) / limit)
        candidate = ordered[target]
        if candidate["job_id"] not in seen:
            picked.append(candidate)
            seen.add(candidate["job_id"])
    if len(picked) < limit:
        for candidate in ordered:
            if candidate["job_id"] not in seen:
                picked.append(candidate)
                seen.add(candidate["job_id"])
                if len(picked) == limit:
                    break
    return picked


def make_silent_clip(job: dict[str, Any]) -> tuple[bytes, int, int]:
    """Cắt chính xác đoạn DGS từ nguồn, giữ toàn khung hình và bỏ âm thanh."""
    capture = cv2.VideoCapture(job["source_path"])
    if not capture.isOpened():
        raise RuntimeError(f"Không mở được video: {job['source_path']}")
    actual_fps = float(capture.get(cv2.CAP_PROP_FPS) or job["source_fps"])
    if abs(actual_fps - float(job["source_fps"])) > 0.25:
        capture.release()
        raise RuntimeError(
            f"FPS nguồn lệch metadata: actual={actual_fps}, expected={job['source_fps']}"
        )

    source_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    source_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    out_width = min(640, source_width)
    out_height = max(2, int(round(source_height * out_width / source_width / 2) * 2))
    sample_step = max(1, round(actual_fps / 10.0))
    target_fps = actual_fps / sample_step

    handle = tempfile.NamedTemporaryFile(prefix="asl_video_dgs_", suffix=".mp4", delete=False)
    temp_path = Path(handle.name)
    handle.close()
    writer = cv2.VideoWriter(
        str(temp_path), cv2.VideoWriter_fourcc(*"mp4v"), target_fps, (out_width, out_height)
    )
    if not writer.isOpened():
        capture.release()
        temp_path.unlink(missing_ok=True)
        raise RuntimeError("Không tạo được video MP4 tạm cho request.")

    capture.set(cv2.CAP_PROP_POS_FRAMES, int(job["start_frame"]))
    total_frames = int(job["end_frame_exclusive"]) - int(job["start_frame"])
    written = 0
    last_output_frame = None
    try:
        for local_index in range(total_frames):
            ok, frame = capture.read()
            if not ok:
                raise RuntimeError(
                    f"Đọc video dừng sớm tại frame {job['start_frame'] + local_index}."
                )
            if local_index % sample_step == 0 or local_index == total_frames - 1:
                frame = cv2.resize(frame, (out_width, out_height), interpolation=cv2.INTER_AREA)
                writer.write(frame)
                last_output_frame = frame
                written += 1
        # Alibaba yêu cầu video dài tối thiểu khoảng một giây; giữ frame cuối để đệm
        # clip ngắn mà không tạo thêm chuyển động hoặc thay đổi nội dung dấu.
        minimum_frames = max(1, int(round(target_fps * 1.2)))
        while written < minimum_frames and last_output_frame is not None:
            writer.write(last_output_frame)
            written += 1
    finally:
        capture.release()
        writer.release()

    try:
        content = temp_path.read_bytes()
    finally:
        temp_path.unlink(missing_ok=True)
    if not content:
        raise RuntimeError("Video tạm không có dữ liệu.")
    return content, written, len(content)


def parse_response_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "\n".join(
            str(item.get("text", "")) for item in value if isinstance(item, dict)
        ).strip()
    return ""


def parse_json_object(value: str) -> dict[str, Any]:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", value.strip(), flags=re.IGNORECASE)
    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        result = json.loads(match.group(0))
    if not isinstance(result, dict):
        raise ValueError("Phản hồi JSON không phải object.")
    return result


def call_model(job: dict[str, Any], timeout: int) -> dict[str, Any]:
    started = time.perf_counter()
    frame_count = 0
    clip_size = 0
    usage: dict[str, Any] = {}
    raw_text = ""
    result: dict[str, Any] = {}
    clip_bytes, frame_count, clip_size = make_silent_clip(job)
    data_url = "data:video/mp4;base64," + base64.b64encode(clip_bytes).decode("ascii")
    prompt = (
        "Review this one silent video segment against the ASL-to-English draft.\n"
        f"Previous segment draft (context only): {job['previous'] or '[none]'}\n"
        f"Current Uni-Sign draft: {job['draft']}\n"
        f"Next segment draft (context only): {job['next'] or '[none]'}\n"
        "Return JSON only: {\"decision\":\"KEEP|REVISE|UNCERTAIN\","
        "\"text\":\"complete English transcript for this segment\",\"reason\":\"brief\"}."
    )
    body = {
        "model": MODEL,
        "temperature": 0,
        "max_tokens": 512,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "video_url", "video_url": {"url": data_url}},
            ]},
        ],
    }
    request = Request(
        API_URL,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + API_KEY,
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost",
            "X-Title": "ASL video-conditioned correction 297-stream benchmark",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
        usage = result.get("usage") or {}
        choice = (result.get("choices") or [{}])[0]
        raw_text = parse_response_text((choice.get("message") or {}).get("content"))
        if choice.get("finish_reason") == "length":
            return {
                **job,
                "status": "response_error",
                "decision": "UNCERTAIN",
                "proposed": job["draft"],
                "error": "Phản hồi model bị cắt ở giới hạn token.",
                "raw_response": raw_text,
                "frame_count_sent": frame_count,
                "clip_bytes": clip_size,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "model": result.get("model", MODEL),
                "provider": result.get("provider"),
                "generation_id": result.get("id"),
                "usage": usage,
            }
        parsed = parse_json_object(raw_text)
        decision = str(parsed.get("decision", "")).strip().upper()
        proposed = parsed.get("text")
        if decision not in {"KEEP", "REVISE", "UNCERTAIN"} or not isinstance(proposed, str):
            raise ValueError("Thiếu decision/text hợp lệ trong JSON.")
        if decision in {"KEEP", "UNCERTAIN"}:
            proposed = job["draft"]
        return {
            **job,
            "status": decision.lower(),
            "decision": decision,
            "proposed": proposed.strip(),
            "reason": str(parsed.get("reason", ""))[:600],
            "raw_response": raw_text,
            "frame_count_sent": frame_count,
            "clip_bytes": clip_size,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "model": result.get("model", MODEL),
            "provider": result.get("provider"),
            "generation_id": result.get("id"),
            "usage": usage,
        }
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")[:1200]
        return {
            **job,
            "status": "api_error",
            "decision": "UNCERTAIN",
            "proposed": job["draft"],
            "error": f"HTTP {exc.code}: {details}",
            "frame_count_sent": frame_count,
            "clip_bytes": clip_size,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "usage": {},
        }
    except (URLError, TimeoutError, OSError) as exc:
        return {
            **job,
            "status": "ambiguous_transport_error",
            "decision": "UNCERTAIN",
            "proposed": job["draft"],
            "error": f"{type(exc).__name__}: {str(exc)[:500]}",
            "frame_count_sent": frame_count,
            "clip_bytes": clip_size,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "usage": {},
        }
    except Exception as exc:
        return {
            **job,
            "status": "response_error",
            "decision": "UNCERTAIN",
            "proposed": job["draft"],
            "error": f"{type(exc).__name__}: {str(exc)[:500]}",
            "raw_response": raw_text,
            "frame_count_sent": frame_count,
            "clip_bytes": clip_size,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "model": result.get("model", MODEL),
            "provider": result.get("provider"),
            "generation_id": result.get("id"),
            "usage": usage,
        }


def read_cache(signature: str, fingerprint: str) -> dict[str, dict[str, Any]]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    metadata_path = OUT_DIR / "metadata.json"
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("signature") != signature or metadata.get("source_fingerprint") != fingerprint:
            raise RuntimeError("Cache đã có không khớp model/prompt/input; không ghi đè.")
    else:
        json_write(metadata_path, {
            "dataset": "How2Sign reconstructed 297 streams",
            "model": MODEL,
            "prompt_version": PROMPT_VERSION,
            "signature": signature,
            "source_fingerprint": fingerprint,
            "requested_stream_count": 297,
            "requested_segment_count": 2486,
            "video_input": "silent MP4, full frame resized to max width 640, sampled at approximately 10 fps; segments shorter than 1.2s are padded by repeating the final frame to meet the provider minimum",
            "guard": "report unguarded suggestions and a separate <=10% token-change heuristic; the guard has not been validated for this video-conditioned model",
        })
    cache: dict[str, dict[str, Any]] = {}
    if CACHE_PATH.exists():
        for line in CACHE_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                cache[item["job_id"]] = item
    return cache


def generate(
    jobs: list[dict[str, Any]], cache: dict[str, dict[str, Any]], workers: int, timeout: int
) -> tuple[dict[str, dict[str, Any]], float]:
    missing = [job for job in jobs if job["job_id"] not in cache]
    print(f"Còn {len(missing)} / {len(jobs)} đoạn mới; cache hiện có {len(cache)}.", flush=True)
    if not missing:
        return cache, 0.0
    started = time.perf_counter()
    with CACHE_PATH.open("a", encoding="utf-8") as output, ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(call_model, job, timeout) for job in missing]
        for completed, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            cache[result["job_id"]] = result
            output.write(json.dumps(result, ensure_ascii=False) + "\n")
            output.flush()
            if completed % 25 == 0 or completed == len(missing):
                print(f"Đã nhận phản hồi {completed} / {len(missing)} đoạn mới.", flush=True)
    return cache, time.perf_counter() - started


def changed_fraction(original: str, proposed: str) -> float:
    before, after = tokens(original), tokens(proposed)
    return 1.0 - difflib.SequenceMatcher(None, before, after, autojunk=False).ratio()


def number_signature(text: str) -> list[str]:
    return re.findall(r"\d+(?:[.,]\d+)*", text)


def names_signature(text: str) -> list[str]:
    matches = []
    for match in re.finditer(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b", text):
        prefix = text[:match.start()].rstrip()
        if prefix and prefix[-1] not in ".!?":
            matches.append(match.group().casefold())
    return matches


def repeated_fourgrams(text: str) -> int:
    words = tokens(text)
    return sum(words[i:i + 4] == words[i + 4:i + 8] for i in range(max(0, len(words) - 7)))


def is_safe_revision(original: str, proposed: str) -> tuple[bool, str]:
    if not proposed.strip():
        return False, "empty"
    before, after = tokens(original), tokens(proposed)
    if not before or not after:
        return False, "empty_tokens"
    length_ratio = len(after) / len(before)
    if not 0.7 <= length_ratio <= 1.3:
        return False, "length_ratio"
    if changed_fraction(original, proposed) > 0.10:
        return False, "change_over_10pct"
    if number_signature(original) != number_signature(proposed):
        return False, "numbers_changed"
    if names_signature(original) != names_signature(proposed):
        return False, "names_changed"
    if repeated_fourgrams(proposed) > repeated_fourgrams(original):
        return False, "repetition_increased"
    return True, "accepted"


def metric_summary(rows: list[dict[str, Any]], hypotheses_by_stream: dict[str, str]) -> dict[str, Any]:
    references = [row["reference"] for row in rows]
    hypotheses = [hypotheses_by_stream[row["stream_id"]] for row in rows]
    errors = aggregate_edits(list(zip(references, hypotheses)))
    return {"wer": errors, "text_metrics": metric_bundle(references, hypotheses)}


def summarize(
    selected_jobs: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    baseline: dict[str, dict[str, Any]],
    cache: dict[str, dict[str, Any]],
    wall_seconds: float,
    pilot_limit: int,
) -> dict[str, Any]:
    by_stream_unchecked: dict[str, list[str]] = {
        row["stream_id"]: list(row["draft_segments"]) for row in rows
    }
    by_stream_guarded: dict[str, list[str]] = {
        row["stream_id"]: list(row["draft_segments"]) for row in rows
    }
    status_counts: dict[str, int] = {}
    applied_unchecked = applied_guarded = 0
    guard_rejections: dict[str, int] = {}
    completed_jobs = [job for job in selected_jobs if job["job_id"] in cache]

    for job in completed_jobs:
        item = cache[job["job_id"]]
        status = str(item.get("status", "unknown"))
        status_counts[status] = status_counts.get(status, 0) + 1
        if item.get("decision") != "REVISE":
            continue
        proposed = str(item.get("proposed", "")).strip()
        if proposed and proposed != job["draft"]:
            by_stream_unchecked[job["stream_id"]][job["segment_index"]] = proposed
            applied_unchecked += 1
            safe, reason = is_safe_revision(job["draft"], proposed)
            if safe:
                by_stream_guarded[job["stream_id"]][job["segment_index"]] = proposed
                applied_guarded += 1
            else:
                guard_rejections[reason] = guard_rejections.get(reason, 0) + 1

    baseline_text = {
        row["stream_id"]: " ".join(row["draft_segments"]).strip() for row in rows
    }
    unchecked_text = {
        stream_id: " ".join(parts).strip() for stream_id, parts in by_stream_unchecked.items()
    }
    guarded_text = {
        stream_id: " ".join(parts).strip() for stream_id, parts in by_stream_guarded.items()
    }
    target_jobs = {(job["stream_id"], job["segment_index"]) for job in selected_jobs}
    full_coverage = len(target_jobs) == 2486 and len(completed_jobs) == 2486
    all_streams = len(selected_jobs) == 2486 and len(completed_jobs) == 2486
    baseline_summary = metric_summary(rows, baseline_text) if all_streams else None
    unchecked_summary = metric_summary(rows, unchecked_text) if all_streams else None
    guarded_summary = metric_summary(rows, guarded_text) if all_streams else None

    cost = 0.0
    prompt_tokens = completion_tokens = cached_tokens = 0
    latencies: list[float] = []
    for item in (cache[job["job_id"]] for job in completed_jobs):
        usage = item.get("usage") or {}
        cost += float(usage.get("cost", 0) or 0)
        prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
        completion_tokens += int(usage.get("completion_tokens", 0) or 0)
        cached_tokens += int((usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0)
        if item.get("latency_ms") is not None:
            latencies.append(float(item["latency_ms"]))

    per_stream: list[dict[str, Any]] = []
    if all_streams:
        for row in rows:
            stream_id = row["stream_id"]
            before = edit_counts(row["reference"], baseline_text[stream_id])
            after = edit_counts(row["reference"], guarded_text[stream_id])
            before_edits = before["S"] + before["D"] + before["I"]
            after_edits = after["S"] + after["D"] + after["I"]
            per_stream.append({
                "stream_id": stream_id,
                "raw_edits": before_edits,
                "guarded_edits": after_edits,
                "delta_edits": after_edits - before_edits,
            })

    report = {
        "dataset": "How2Sign reconstructed 297 streams; exploratory video-conditioned LLM post-edit",
        "run_status": "complete" if all_streams else ("pilot_complete" if len(completed_jobs) == len(selected_jobs) else "in_progress"),
        "model": MODEL,
        "prompt_version": PROMPT_VERSION,
        "stream_count_requested": 297,
        "dgs_segment_count_total": 2486,
        "segments_requested_this_run": len(selected_jobs),
        "segments_completed_this_run": len(completed_jobs),
        "full_297_coverage": full_coverage,
        "api_calls": len(completed_jobs),
        "max_workers": None,
        "status_counts": status_counts,
        "decision_counts": {
            decision: sum(cache[job["job_id"]].get("decision") == decision for job in completed_jobs)
            for decision in ("KEEP", "REVISE", "UNCERTAIN")
        },
        "applied_revision_count_unchecked": applied_unchecked,
        "applied_revision_count_guarded_10pct": applied_guarded,
        "guard_rejection_counts": guard_rejections,
        "guard_note": "10% token-change, 0.7–1.3 length, unchanged numeric/name signatures, no new 4-gram repetition. Inherited heuristic, not validated for this video-conditioned model.",
        "api_usage": {
            "reported_cost_usd": round(cost, 8),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "cached_prompt_tokens": cached_tokens,
            "cost_note": "Tổng usage.cost do OpenRouter trả về; không ước tính lại từ giá niêm yết.",
        },
        "latency": {
            "wall_clock_seconds": round(wall_seconds, 2),
            "request_mean_seconds": round(statistics.mean(latencies) / 1000, 2) if latencies else None,
            "request_median_seconds": round(statistics.median(latencies) / 1000, 2) if latencies else None,
            "request_p90_seconds": round(sorted(latencies)[int(0.9 * (len(latencies) - 1))] / 1000, 2) if latencies else None,
        },
        "metrics": {
            "baseline_unisign": baseline_summary,
            "video_llm_unchecked": unchecked_summary,
            "video_llm_guarded_10pct": guarded_summary,
        },
        "better_streams_guarded": sum(row["delta_edits"] < 0 for row in per_stream) if per_stream else None,
        "worse_streams_guarded": sum(row["delta_edits"] > 0 for row in per_stream) if per_stream else None,
        "same_streams_guarded": sum(row["delta_edits"] == 0 for row in per_stream) if per_stream else None,
        "per_stream": per_stream,
        "evaluation_caveat": "297-stream reference set has been inspected in prior experiments. This result is exploratory, not an independent test. The VLM can hallucinate and its decision is not calibrated.",
        "video_processing": {
            "source": "Original How2Sign RGB video crops matching each predicted DGS segment",
            "audio": "Removed; MP4 is rebuilt from video frames only",
            "crop": "Exact source frames from crop_metadata.first_frame plus DGS start/end frame",
            "resize": "Entire frame, aspect ratio preserved, maximum width 640 px",
            "sampling": "Approximately 10 fps from source 50 fps; short outputs are padded by holding the last frame to 1.2 seconds for provider compatibility",
        },
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    return report


def write_segment_csv(selected_jobs: list[dict[str, Any]], cache: dict[str, dict[str, Any]]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fields = [
        "stream_id", "job_id", "segment_index", "duration_seconds", "draft", "decision",
        "proposed", "status", "guarded", "guard_reason", "reason", "latency_ms",
        "provider", "generation_id", "prompt_tokens", "completion_tokens", "cached_tokens",
        "api_cost_usd", "error",
    ]
    with SEGMENT_CSV_PATH.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for job in selected_jobs:
            item = cache.get(job["job_id"])
            if not item:
                continue
            proposed = str(item.get("proposed", job["draft"]))
            safe, guard_reason = is_safe_revision(job["draft"], proposed)
            usage = item.get("usage") or {}
            writer.writerow({
                "stream_id": job["stream_id"],
                "job_id": job["job_id"],
                "segment_index": job["segment_index"] + 1,
                "duration_seconds": round(job["duration_seconds"], 3),
                "draft": job["draft"],
                "decision": item.get("decision", "UNCERTAIN"),
                "proposed": proposed,
                "status": item.get("status", "missing"),
                "guarded": bool(item.get("decision") == "REVISE" and proposed != job["draft"] and safe),
                "guard_reason": guard_reason,
                "reason": item.get("reason", ""),
                "latency_ms": item.get("latency_ms", ""),
                "provider": item.get("provider", ""),
                "generation_id": item.get("generation_id", ""),
                "prompt_tokens": usage.get("prompt_tokens", ""),
                "completion_tokens": usage.get("completion_tokens", ""),
                "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens", ""),
                "api_cost_usd": usage.get("cost", ""),
                "error": item.get("error", ""),
            })


def main() -> None:
    parser = argparse.ArgumentParser(description="Đánh giá LLM có đầu vào video trên benchmark 297 stream.")
    parser.add_argument("--pilot", type=int, default=0, help="Chạy N đoạn đại diện để ước tính trước.")
    parser.add_argument("--workers", type=int, default=4, help="Số request đồng thời.")
    parser.add_argument("--timeout", type=int, default=180, help="Timeout mỗi request (giây).")
    parser.add_argument("--retry-errors", action="store_true", help="Gửi lại các request lỗi đã cache.")
    args = parser.parse_args()
    if not API_KEY:
        raise RuntimeError("Thiếu OPENROUTER_API_KEY trong .env.")
    if args.workers < 1 or args.workers > 12:
        raise ValueError("--workers phải từ 1 đến 12.")

    all_jobs, rows, fingerprint = read_inputs()
    jobs = select_pilot(all_jobs, args.pilot) if args.pilot else all_jobs
    signature = hashlib.sha256(
        f"{MODEL}\n{PROMPT_VERSION}\n640px\n10fps\n{SYSTEM_PROMPT}".encode("utf-8")
    ).hexdigest()
    cache = read_cache(signature, fingerprint)
    if args.retry_errors:
        for job in jobs:
            item = cache.get(job["job_id"])
            error = str((item or {}).get("error", "")).casefold()
            permanently_filtered = "data_inspection_failed" in error or "inappropriate content" in error
            if (
                item
                and not permanently_filtered
                and item.get("status") in {"api_error", "ambiguous_transport_error", "response_error"}
            ):
                del cache[job["job_id"]]
        if CACHE_PATH.exists():
            retained = [
                line for line in CACHE_PATH.read_text(encoding="utf-8").splitlines()
                if line.strip() and json.loads(line).get("job_id") in cache
            ]
            CACHE_PATH.write_text("\n".join(retained) + ("\n" if retained else ""), encoding="utf-8")
    print(f"Benchmark: {len(rows)} stream, {len(all_jobs)} đoạn; model: {MODEL}.", flush=True)
    print(f"Video nguồn đã sẵn sàng: {len({job['source_path'] for job in all_jobs})} file.", flush=True)
    cache, wall = generate(jobs, cache, args.workers, args.timeout)
    report = summarize(jobs, rows, {row["stream_id"]: row for row in rows}, cache, wall, args.pilot)
    report["max_workers"] = args.workers
    report["run_scope"] = "pilot" if args.pilot else "full_297"
    report["pilot_limit"] = args.pilot or None
    json_write(REPORT_PATH, report)
    write_segment_csv(jobs, cache)
    print(f"Hoàn tất {report['segments_completed_this_run']} / {report['segments_requested_this_run']} đoạn.", flush=True)
    print(f"Chi phí API được báo cáo: ${report['api_usage']['reported_cost_usd']:.8f} USD.", flush=True)
    print(f"Thời gian request cộng dồn chưa gồm song song: {sum(float(cache[job['job_id']].get('latency_ms', 0)) for job in jobs if job['job_id'] in cache) / 1000:.1f} giây.", flush=True)
    print(f"Thời gian chạy theo đồng hồ: {wall:.1f} giây.", flush=True)
    if report["metrics"]["baseline_unisign"] is not None:
        baseline = report["metrics"]["baseline_unisign"]["wer"]["wer"]
        direct = report["metrics"]["video_llm_unchecked"]["wer"]["wer"]
        guarded = report["metrics"]["video_llm_guarded_10pct"]["wer"]["wer"]
        print(f"WER raw: {baseline:.4%}; VLM trực tiếp: {direct:.4%}; VLM guard 10%: {guarded:.4%}.", flush=True)
    print(f"Báo cáo: {REPORT_PATH}", flush=True)


if __name__ == "__main__":
    main()
