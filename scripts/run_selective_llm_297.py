"""Chạy chính sách sửa transcript chọn lọc trên benchmark 297 stream."""
from __future__ import annotations

import csv
import difflib
import hashlib
import json
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import selective_llm_experiment as selective  # noqa: E402
from benchmark_continuous_asl_pipeline import aggregate_edits, edit_counts, tokens  # noqa: E402
from score_continuous_asl_metrics import metric_bundle  # noqa: E402

SOURCE_DIR = ROOT / "test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test"
PREDICTIONS = SOURCE_DIR / "predictions.jsonl"
MANIFEST = ROOT / "test_assets/continuous_how2sign/continuous_how2sign_long/rescue_how2sign_long_297_manifest.csv"
LOCK_PATH = selective.BASE / "locked_policy.json"
OUT_DIR = SOURCE_DIR / "llm_selective_policy_v1"
CACHE_PATH = OUT_DIR / "segment_edits.jsonl"
REPORT_PATH = OUT_DIR / "report.json"
OUTPUT_CSV = OUT_DIR / "predictions.csv"
MAX_WORKERS = 4


def read_inputs() -> list[dict]:
    with MANIFEST.open(encoding="utf-8-sig", newline="") as source:
        manifest = list(csv.DictReader(source))
    predictions = [json.loads(line) for line in PREDICTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_id = {
        row["stream_id"]: row
        for row in predictions
        if row.get("run_status") == "success" and row.get("result", {}).get("segments")
    }
    rows = []
    for item in manifest:
        stream_id = item["stream_id"]
        record = by_id.get(stream_id)
        if record is None:
            raise RuntimeError(f"Thiếu dự đoán thành công cho stream {stream_id}")
        segments = [segment["translation"].strip() for segment in record["result"]["segments"]]
        if not segments or " ".join(segments).strip() != record["result"]["prediction"].strip():
            raise RuntimeError(f"Đoạn DGS không khớp transcript gốc: {stream_id}")
        rows.append({"id": stream_id, "reference": item["reference_text"].strip(), "segments": segments})
    if len(rows) != 297 or len({row["id"] for row in rows}) != 297:
        raise RuntimeError(f"Cần đúng 297 stream duy nhất, nhận được {len(rows)}")
    return rows


def source_fingerprint(rows: list[dict]) -> str:
    digest = hashlib.sha256()
    for row in rows:
        digest.update(row["id"].encode("utf-8"))
        digest.update("\0".join(row["segments"]).encode("utf-8"))
        digest.update(row["reference"].encode("utf-8"))
    return digest.hexdigest()


def process_segment(item: dict) -> dict:
    original = item["original"]
    started = time.perf_counter()
    data, usage, error = selective.request_json(
        selective.EDITOR,
        {"previous": item["previous"], "target": original, "next": item["next"]},
    )
    latency_ms = (time.perf_counter() - started) * 1000
    result = {**item, "editor_usage": usage, "editor": data, "candidate": original,
              "llm_latency_ms": round(latency_ms, 3)}
    if error:
        return {**result, "status": "editor_error", "error": error}
    if data.get("original") != original or data.get("action") not in ("KEEP", "EDIT"):
        return {**result, "status": "schema_error"}
    if data["action"] == "KEEP":
        return {**result, "status": "keep"}
    candidate = data.get("proposed")
    problem = selective.validate(original, candidate, data.get("edits"))
    if problem:
        return {**result, "status": problem}
    return {**result, "status": "candidate", "candidate": candidate}


def load_cache(rows: list[dict], signature: str, fingerprint: str) -> dict[tuple[str, int], dict]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    metadata_path = OUT_DIR / "metadata.json"
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("signature") != signature or metadata.get("source_fingerprint") != fingerprint:
            raise RuntimeError("Cache hiện có không khớp model/prompt hoặc dữ liệu nguồn.")
    else:
        metadata_path.write_text(json.dumps({
            "dataset": "How2Sign reconstructed 297 streams; previously inspected benchmark",
            "model": selective.MODEL,
            "policy": "locked validation policy: rules, max token change 0.10; no LLM judge",
            "signature": signature,
            "source_fingerprint": fingerprint,
            "stream_count": len(rows),
            "segment_count": sum(len(row["segments"]) for row in rows),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    cache = {}
    if CACHE_PATH.exists():
        for line in CACHE_PATH.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            key = (item["id"], item["index"])
            cache[key] = item
    return cache


def generate(rows: list[dict], cache: dict[tuple[str, int], dict]) -> tuple[dict, float]:
    jobs = []
    for row in rows:
        for index, original in enumerate(row["segments"]):
            key = (row["id"], index)
            if key in cache:
                if cache[key]["original"] != original:
                    raise RuntimeError(f"Cache không khớp transcript gốc: {row['id']} đoạn {index}")
                continue
            jobs.append({
                "id": row["id"], "index": index, "original": original,
                "previous": row["segments"][index - 1] if index else "",
                "next": row["segments"][index + 1] if index + 1 < len(row["segments"]) else "",
            })
    print(f"Còn {len(jobs)} / {sum(len(r['segments']) for r in rows)} đoạn cần xử lý; đã có cache {len(cache)}.", flush=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    with CACHE_PATH.open("a", encoding="utf-8") as output, ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [pool.submit(process_segment, job) for job in jobs]
        for completed, future in enumerate(as_completed(futures), 1):
            result = future.result()
            cache[(result["id"], result["index"])] = result
            output.write(json.dumps(result, ensure_ascii=False) + "\n")
            output.flush()
            if completed % 25 == 0 or completed == len(jobs):
                print(f"Đã xử lý {completed} / {len(jobs)} đoạn mới.", flush=True)
    return cache, time.perf_counter() - started


def apply_policy(rows: list[dict], cache: dict, max_change: float) -> tuple[list[dict], list[str]]:
    streams, selected_texts = [], []
    for row in rows:
        chosen, applied = [], 0
        for index, original in enumerate(row["segments"]):
            item = cache[(row["id"], index)]
            candidate = item.get("candidate", original)
            before, after = tokens(original), tokens(candidate)
            change = 1 - difflib.SequenceMatcher(None, before, after, autojunk=False).ratio()
            length_ratio = len(after) / max(1, len(before))
            use_edit = item.get("status") == "candidate" and change <= max_change and 0.7 <= length_ratio <= 1.3
            chosen.append(candidate if use_edit else original)
            applied += int(use_edit)
        raw = " ".join(row["segments"]).strip()
        selected = " ".join(chosen).strip()
        streams.append({"id": row["id"], "reference": row["reference"], "raw": raw,
                        "selected": selected, "applied_segments": applied})
        selected_texts.append(selected)
    return streams, selected_texts


def main() -> None:
    if not selective.KEY:
        raise RuntimeError("Thiếu OPENROUTER_API_KEY trong .env.")
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    if lock.get("policy") != "rules" or float(lock.get("max_change", -1)) != 0.10:
        raise RuntimeError("Chính sách khóa không phải rules 10%; dừng để tránh đổi protocol.")
    signature = hashlib.sha256((selective.EDITOR + selective.JUDGE + selective.MODEL).encode()).hexdigest()
    if lock.get("signature") != signature or lock.get("model") != selective.MODEL:
        raise RuntimeError("Prompt/model không khớp chính sách đã khóa trên validation.")

    rows = read_inputs()
    fingerprint = source_fingerprint(rows)
    cache = load_cache(rows, signature, fingerprint)
    cache, wall_seconds = generate(rows, cache)
    expected = {(row["id"], i) for row in rows for i in range(len(row["segments"]))}
    if set(cache) != expected:
        raise RuntimeError(f"Cache chưa đủ đoạn: {len(cache)} / {len(expected)}")

    streams, selected = apply_policy(rows, cache, float(lock["max_change"]))
    # Nếu lần chạy API đã hoàn tất nhưng tổng hợp bị ngắt, lần chạy tiếp theo dùng
    # mốc tạo cache và lần ghi cuối để giữ lại thời gian batch ban đầu.
    metadata_path = OUT_DIR / "metadata.json"
    observed_wall = max(0.0, CACHE_PATH.stat().st_mtime - metadata_path.stat().st_ctime)
    wall_seconds = max(wall_seconds, observed_wall)
    references = [row["reference"] for row in rows]
    raw = [row["raw"] for row in streams]
    statuses = Counter(item["status"] for item in cache.values())
    applied = sum(item["applied_segments"] for item in streams)
    latencies = [float(item.get("llm_latency_ms", 0)) for item in cache.values()]
    usage = Counter()
    for item in cache.values():
        for key, value in (item.get("editor_usage") or {}).items():
            if isinstance(value, (int, float)):
                usage[key] += value

    per_stream = []
    for item in streams:
        old_counts = edit_counts(item["reference"], item["raw"])
        new_counts = edit_counts(item["reference"], item["selected"])
        old = old_counts["S"] + old_counts["D"] + old_counts["I"]
        new = new_counts["S"] + new_counts["D"] + new_counts["I"]
        per_stream.append({"id": item["id"], "raw_edits": old, "selected_edits": new,
                           "delta_edits": new - old, "applied_segments": item["applied_segments"]})
    report = {
        "dataset": "How2Sign reconstructed 297-stream benchmark; exploratory, not held-out",
        "model": selective.MODEL,
        "policy": lock["policy"], "max_token_change": lock["max_change"],
        "judge_used": False,
        "stream_count": len(rows), "segment_count": len(cache),
        "api_editor_calls": len(cache), "status_counts": dict(statuses),
        "applied_segment_count": applied,
        "llm_request_elapsed_ms_sum_including_retries": round(sum(latencies), 3),
        "llm_request_latency_ms_mean": round(statistics.mean(latencies), 3) if latencies else 0,
        "llm_request_latency_ms_median": round(statistics.median(latencies), 3) if latencies else 0,
        "llm_request_latency_ms_p90": round(sorted(latencies)[int(0.9 * (len(latencies) - 1))], 3) if latencies else 0,
        "llm_batch_wall_clock_seconds": round(wall_seconds, 3),
        "api_usage_sum": dict(usage),
        "raw": {"wer": aggregate_edits(list(zip(references, raw))), "metrics": metric_bundle(references, raw)},
        "selective_llm": {"wer": aggregate_edits(list(zip(references, selected))),
                           "metrics": metric_bundle(references, selected)},
        "better_streams": sum(x["delta_edits"] < 0 for x in per_stream),
        "worse_streams": sum(x["delta_edits"] > 0 for x in per_stream),
        "same_streams": sum(x["delta_edits"] == 0 for x in per_stream),
        "per_stream": per_stream,
        "interpretation": "Tập 297 đã được dùng trong các lần thử trước; đây là so sánh thăm dò, không phải test độc lập.",
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["stream_id", "reference", "raw_prediction",
                                                     "selective_llm_prediction", "applied_segments"])
        writer.writeheader()
        for row in streams:
            writer.writerow({"stream_id": row["id"], "reference": row["reference"],
                             "raw_prediction": row["raw"], "selective_llm_prediction": row["selected"],
                             "applied_segments": row["applied_segments"]})
    print(f"Hoàn tất {len(rows)} stream / {len(cache)} đoạn.")
    print(f"WER raw: {report['raw']['wer']['wer']:.4%}; WER LLM chọn lọc: {report['selective_llm']['wer']['wer']:.4%}.")
    print(f"Thời gian LLM cộng dồn: {report['llm_request_elapsed_ms_sum_including_retries']/1000:.1f} giây; "
          f"thời gian chạy đồng thời: {wall_seconds:.1f} giây.")
    print(f"Báo cáo: {REPORT_PATH}")


if __name__ == "__main__":
    main()
