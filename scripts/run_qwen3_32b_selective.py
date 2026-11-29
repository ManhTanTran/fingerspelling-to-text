"""Đánh giá Qwen3-32B sửa transcript theo đoạn DGS trên validation và 297 stream."""
from __future__ import annotations

import csv
import difflib
import hashlib
import json
import os
import re
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from fingerspelling.inference.openrouter_corrector import load_environment_file  # noqa: E402
from benchmark_continuous_asl_pipeline import aggregate_edits, edit_counts, tokens  # noqa: E402
from score_continuous_asl_metrics import metric_bundle  # noqa: E402
import selective_llm_experiment as prior  # noqa: E402

load_environment_file(ROOT / ".env")
API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
MODEL = "qwen/qwen3-32b"
PROVIDER = "deepinfra"
MAX_WORKERS = 8
TEMPERATURE = 0.7
TOP_P = 0.8
TOP_K = 20
SEED = 20261127
MAX_TOKENS = 1400
SYSTEM_PROMPT = prior.EDITOR + "\n/no_think"
CONFIG_SIGNATURE = hashlib.sha256(json.dumps({
    "model": MODEL, "provider": PROVIDER, "prompt": SYSTEM_PROMPT,
    "temperature": TEMPERATURE, "top_p": TOP_P, "top_k": TOP_K,
    "seed": SEED, "max_tokens": MAX_TOKENS,
    "chat_template_kwargs": {"enable_thinking": False},
}, sort_keys=True).encode("utf-8")).hexdigest()

SOURCE_DIR = ROOT / "test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test"
MANIFEST = ROOT / "test_assets/continuous_how2sign/continuous_how2sign_long/rescue_how2sign_long_297_manifest.csv"
OUT_DIR = SOURCE_DIR / "qwen3_32b_selective_policy"
VALIDATION_SOURCE = prior.BASE / "validation"


def inputs_297() -> list[dict]:
    with MANIFEST.open(encoding="utf-8-sig", newline="") as source:
        manifest = list(csv.DictReader(source))
    predictions = [json.loads(line) for line in (SOURCE_DIR / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    by_id = {
        row["stream_id"]: row
        for row in predictions
        if row.get("run_status") == "success" and row.get("result", {}).get("segments")
    }
    result = []
    for item in manifest:
        record = by_id.get(item["stream_id"])
        if record is None:
            raise RuntimeError(f"Thiếu dự đoán cho stream {item['stream_id']}")
        segments = [segment["translation"].strip() for segment in record["result"]["segments"]]
        if " ".join(segments).strip() != record["result"]["prediction"].strip():
            raise RuntimeError(f"Đoạn DGS không khớp transcript gốc: {item['stream_id']}")
        result.append({"id": item["stream_id"], "reference": item["reference_text"].strip(), "segments": segments})
    if len(result) != 297:
        raise RuntimeError(f"Cần 297 stream, tìm thấy {len(result)}")
    return result


def fingerprint(rows: list[dict]) -> str:
    digest = hashlib.sha256()
    for row in rows:
        digest.update(row["id"].encode("utf-8"))
        digest.update("\0".join(row["segments"]).encode("utf-8"))
        digest.update(row["reference"].encode("utf-8"))
    return digest.hexdigest()


def api_request(payload: dict) -> tuple[dict | None, dict, str | None, float, str | None]:
    body = {
        "model": MODEL,
        "provider": {"only": [PROVIDER], "allow_fallbacks": False},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "temperature": TEMPERATURE,
        "top_p": TOP_P,
        "top_k": TOP_K,
        "seed": SEED,
        "max_tokens": MAX_TOKENS,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    request = Request(
        "https://openrouter.ai/api/v1/chat/completions",
        json.dumps(body).encode("utf-8"),
        {"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json",
         "X-OpenRouter-Metadata": "enabled"},
        method="POST",
    )
    last_error = "request_failed"
    started = time.perf_counter()
    for attempt in range(3):
        try:
            with urlopen(request, timeout=90) as response:
                result = json.load(response)
            choice = result["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ValueError("Đầu ra bị cắt")
            message = choice["message"]
            content = (message.get("content") or "").strip()
            content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.I)
            data = json.loads(content)
            if not isinstance(data, dict):
                raise ValueError("JSON không phải object")
            metadata = result.get("openrouter_metadata") or {}
            summary = (metadata.get("summary") or "")
            selected_provider = "DeepInfra" if "DeepInfra" in summary else None
            if not selected_provider:
                selected_provider = next((endpoint.get("provider") for endpoint in metadata.get("endpoints", {}).get("available", [])
                                          if endpoint.get("selected")), None)
            return data, result.get("usage", {}), None, (time.perf_counter() - started) * 1000, selected_provider
        except HTTPError as exc:
            last_error = f"http_{exc.code}"
        except Exception as exc:
            last_error = type(exc).__name__
        if attempt < 2:
            time.sleep(2 ** attempt)
    return None, {}, last_error, (time.perf_counter() - started) * 1000, None


def process(item: dict) -> dict:
    data, usage, error, latency_ms, provider = api_request({
        "previous": item["previous"], "target": item["original"], "next": item["next"]
    })
    result = {**item, "editor": data, "editor_usage": usage,
              "llm_latency_ms": round(latency_ms, 3), "selected_provider": provider,
              "candidate": item["original"]}
    if error:
        return {**result, "status": "editor_error", "error": error}
    if data.get("original") != item["original"] or data.get("action") not in ("KEEP", "EDIT"):
        return {**result, "status": "schema_error"}
    if data["action"] == "KEEP":
        return {**result, "status": "keep"}
    problem = prior.validate(item["original"], data.get("proposed"), data.get("edits"))
    if problem:
        return {**result, "status": problem}
    return {**result, "status": "candidate", "candidate": data["proposed"]}


def run_editor(split: str, rows: list[dict]) -> tuple[dict, float]:
    split_dir = OUT_DIR / split
    split_dir.mkdir(parents=True, exist_ok=True)
    cache_path = split_dir / "segments.jsonl"
    metadata_path = split_dir / "metadata.json"
    source_hash = fingerprint(rows)
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("signature") != CONFIG_SIGNATURE or metadata.get("source_fingerprint") != source_hash:
            raise RuntimeError(f"Cache {split} không khớp cấu hình hoặc nguồn.")
    else:
        metadata_path.write_text(json.dumps({
            "split": split, "model": MODEL, "provider": PROVIDER,
            "signature": CONFIG_SIGNATURE, "source_fingerprint": source_hash,
            "stream_count": len(rows), "segment_count": sum(len(row["segments"]) for row in rows),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    cache = {}
    if cache_path.exists():
        for line in cache_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                cache[(item["id"], item["index"])] = item
    jobs = []
    for row in rows:
        for index, original in enumerate(row["segments"]):
            key = (row["id"], index)
            if key in cache:
                if cache[key]["original"] != original:
                    raise RuntimeError(f"Cache không khớp {row['id']} đoạn {index}")
                continue
            jobs.append({"id": row["id"], "index": index, "original": original,
                         "previous": row["segments"][index - 1] if index else "",
                         "next": row["segments"][index + 1] if index + 1 < len(row["segments"]) else ""})
    print(f"{split}: còn {len(jobs)} đoạn; đã có cache {len(cache)}.", flush=True)
    started = time.perf_counter()
    with cache_path.open("a", encoding="utf-8") as output, ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [pool.submit(process, job) for job in jobs]
        for completed, future in enumerate(as_completed(futures), 1):
            item = future.result()
            cache[(item["id"], item["index"])] = item
            output.write(json.dumps(item, ensure_ascii=False) + "\n")
            output.flush()
            if completed % 25 == 0 or completed == len(jobs):
                print(f"{split}: {completed}/{len(jobs)} đoạn mới.", flush=True)
    expected = {(row["id"], i) for row in rows for i in range(len(row["segments"]))}
    if set(cache) != expected:
        raise RuntimeError(f"Cache {split} thiếu đoạn: {len(cache)} / {len(expected)}")
    observed_wall = max(0.0, cache_path.stat().st_mtime - metadata_path.stat().st_ctime)
    return cache, max(time.perf_counter() - started, observed_wall)


def apply(rows: list[dict], cache: dict, policy: str, threshold: float) -> list[dict]:
    outputs = []
    for row in rows:
        texts, applied = [], 0
        for index, original in enumerate(row["segments"]):
            item = cache[(row["id"], index)]
            candidate = item.get("candidate", original)
            before, after = tokens(original), tokens(candidate)
            change = 1 - difflib.SequenceMatcher(None, before, after, autojunk=False).ratio()
            length_ratio = len(after) / max(1, len(before))
            allowed = policy == "rules" and item.get("status") == "candidate" and change <= threshold and 0.7 <= length_ratio <= 1.3
            texts.append(candidate if allowed else original)
            applied += int(allowed)
        outputs.append({"id": row["id"], "reference": row["reference"],
                        "raw": " ".join(row["segments"]).strip(),
                        "selected": " ".join(texts).strip(), "applied_segments": applied})
    return outputs


def score(rows: list[dict], outputs: list[dict]) -> dict:
    references = [row["reference"] for row in outputs]
    hypotheses = [row["selected"] for row in outputs]
    return {"wer": aggregate_edits(list(zip(references, hypotheses))),
            "metrics": metric_bundle(references, hypotheses),
            "applied_segments": sum(row["applied_segments"] for row in outputs)}


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def latency_report(cache: dict, wall: float) -> dict:
    records = list(cache.values())
    latencies = [float(row.get("llm_latency_ms", 0)) for row in records]
    usage = Counter()
    providers = Counter()
    for row in records:
        for key, value in (row.get("editor_usage") or {}).items():
            if isinstance(value, (int, float)):
                usage[key] += value
        providers[row.get("selected_provider") or "unknown"] += 1
    ordered = sorted(latencies)
    return {
        "api_calls": len(records), "latency_sum_ms": round(sum(latencies), 3),
        "latency_mean_ms": round(statistics.mean(latencies), 3) if latencies else 0,
        "latency_median_ms": round(statistics.median(latencies), 3) if latencies else 0,
        "latency_p90_ms": round(ordered[int(0.9 * (len(ordered) - 1))], 3) if ordered else 0,
        "batch_wall_seconds": round(wall, 3), "provider_counts": dict(providers),
        "usage": dict(usage), "status_counts": dict(Counter(row["status"] for row in records)),
    }


def main() -> None:
    if not API_KEY:
        raise RuntimeError("Thiếu OPENROUTER_API_KEY trong .env")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    validation_rows = prior.inputs("validation")
    validation_cache, validation_wall = run_editor("validation", validation_rows)
    raw_val = apply(validation_rows, validation_cache, "raw", 0.0)
    raw_score = score(validation_rows, raw_val)
    threshold_scores = []
    for threshold in (0.10, 0.20, 0.30):
        candidate = apply(validation_rows, validation_cache, "rules", threshold)
        threshold_scores.append({"threshold": threshold, "score": score(validation_rows, candidate)})
    best = min(threshold_scores, key=lambda item: item["score"]["wer"]["wer"])
    if best["score"]["wer"]["wer"] >= raw_score["wer"]["wer"]:
        locked_policy, locked_threshold, locked_score = "raw", 0.0, raw_score
    else:
        locked_policy, locked_threshold, locked_score = "rules", best["threshold"], best["score"]
    lock = {"model": MODEL, "provider": PROVIDER, "signature": CONFIG_SIGNATURE,
            "policy": locked_policy, "max_change": locked_threshold,
            "selection": "chọn micro-WER thấp nhất trên 5 video validation; nếu không hơn raw thì KEEP",
            "raw_validation": raw_score, "threshold_validation": threshold_scores,
            "locked_validation": locked_score}
    write_json(OUT_DIR / "locked_policy.json", lock)
    val_report = {"split": "5 How2Sign validation clips (already used in earlier development)",
                  "model": MODEL, "provider": PROVIDER, "locked_policy": locked_policy,
                  "locked_threshold": locked_threshold, "raw": raw_score,
                  "thresholds": threshold_scores,
                  "llm_latency": latency_report(validation_cache, validation_wall)}
    write_json(OUT_DIR / "validation_report.json", val_report)
    print(f"Validation khóa chính sách: {locked_policy}, ngưỡng {locked_threshold:.0%}; "
          f"WER raw {raw_score['wer']['wer']:.4%}, sau chọn {locked_score['wer']['wer']:.4%}.", flush=True)

    rows_297 = inputs_297()
    cache_297, wall_297 = run_editor("benchmark_297", rows_297)
    raw_outputs = apply(rows_297, cache_297, "raw", 0.0)
    selected_outputs = apply(rows_297, cache_297, locked_policy, locked_threshold)
    references = [row["reference"] for row in rows_297]
    raw_texts = [row["raw"] for row in raw_outputs]
    selected_texts = [row["selected"] for row in selected_outputs]
    raw_score_297 = {"wer": aggregate_edits(list(zip(references, raw_texts))),
                     "metrics": metric_bundle(references, raw_texts)}
    selected_score = {"wer": aggregate_edits(list(zip(references, selected_texts))),
                      "metrics": metric_bundle(references, selected_texts),
                      "applied_segments": sum(row["applied_segments"] for row in selected_outputs)}
    # Explicit apples-to-apples variant using the same 10% edit cap and guards as GPT-OSS.
    # This is an exploratory user-requested comparison, not Qwen's validation-locked policy.
    gpt_comparable_outputs = apply(rows_297, cache_297, "rules", 0.10)
    gpt_comparable_texts = [row["selected"] for row in gpt_comparable_outputs]
    gpt_comparable_score = {
        "wer": aggregate_edits(list(zip(references, gpt_comparable_texts))),
        "metrics": metric_bundle(references, gpt_comparable_texts),
        "applied_segments": sum(row["applied_segments"] for row in gpt_comparable_outputs),
        "policy": "same structured editor, validation guards, and 10% token-change cap as GPT-OSS",
        "selection_note": "Explicit exploratory comparison requested by user; Qwen validation-selected policy remains KEEP.",
    }
    exploratory_thresholds = {}
    for threshold in (0.10, 0.20, 0.30):
        threshold_outputs = apply(rows_297, cache_297, "rules", threshold)
        threshold_texts = [row["selected"] for row in threshold_outputs]
        exploratory_thresholds[f"{threshold:.2f}"] = {
            "wer": aggregate_edits(list(zip(references, threshold_texts))),
            "metrics": metric_bundle(references, threshold_texts),
            "applied_segments": sum(row["applied_segments"] for row in threshold_outputs),
            "note": "Thăm dò trên 297 stream đã xem; không dùng để chọn chính sách cuối.",
        }
    per_stream = []
    for before, after in zip(raw_outputs, selected_outputs):
        old = edit_counts(before["reference"], before["raw"])
        new = edit_counts(after["reference"], after["selected"])
        old_errors = old["S"] + old["D"] + old["I"]
        new_errors = new["S"] + new["D"] + new["I"]
        per_stream.append({"id": before["id"], "raw_edits": old_errors,
                           "selected_edits": new_errors, "delta_edits": new_errors - old_errors,
                           "applied_segments": after["applied_segments"]})
    report = {
        "dataset": "How2Sign reconstructed 297 stream benchmark; previously inspected, exploratory only",
        "model": MODEL, "provider_pinned": PROVIDER, "policy": locked_policy,
        "max_token_change": locked_threshold, "validation_policy": lock,
        "stream_count": len(rows_297),
        "segment_count": sum(len(row["segments"]) for row in rows_297),
        "raw": raw_score_297, "qwen3_32b_selective": selected_score,
        "qwen3_32b_gpt_comparable_guarded_10pct": gpt_comparable_score,
        "exploratory_thresholds": exploratory_thresholds,
        "better_streams": sum(row["delta_edits"] < 0 for row in per_stream),
        "worse_streams": sum(row["delta_edits"] > 0 for row in per_stream),
        "same_streams": sum(row["delta_edits"] == 0 for row in per_stream),
        "llm_latency": latency_report(cache_297, wall_297),
        "per_stream": per_stream,
        "note": "Tập đã dùng trong thử nghiệm trước; không phải test độc lập. Không dùng video/reference trong prompt editor.",
    }
    write_json(OUT_DIR / "benchmark_297_report.json", report)
    with (OUT_DIR / "benchmark_297_predictions.csv").open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["stream_id", "reference", "raw_prediction",
                                                     "qwen3_32b_prediction", "applied_segments"])
        writer.writeheader()
        for before, after in zip(raw_outputs, selected_outputs):
            writer.writerow({"stream_id": before["id"], "reference": before["reference"],
                             "raw_prediction": before["raw"], "qwen3_32b_prediction": after["selected"],
                             "applied_segments": after["applied_segments"]})
    with (OUT_DIR / "benchmark_297_guarded_10pct_predictions.csv").open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["stream_id", "reference", "raw_prediction",
                                                     "qwen3_32b_guarded_10pct_prediction", "applied_segments"])
        writer.writeheader()
        for before, after in zip(raw_outputs, gpt_comparable_outputs):
            writer.writerow({"stream_id": before["id"], "reference": before["reference"],
                             "raw_prediction": before["raw"],
                             "qwen3_32b_guarded_10pct_prediction": after["selected"],
                             "applied_segments": after["applied_segments"]})
    print(f"Hoàn tất {len(rows_297)} stream / {report['segment_count']} đoạn.", flush=True)
    print(f"WER raw: {raw_score_297['wer']['wer']:.4%}; Qwen3-32B: {selected_score['wer']['wer']:.4%}; "
          f"BLEU-1/4: {selected_score['metrics']['bleu_1']:.4f}/{selected_score['metrics']['bleu_4']:.4f}.", flush=True)
    print(f"Qwen3-32B cùng guard 10% GPT: WER {gpt_comparable_score['wer']['wer']:.4%}; "
          f"đoạn được áp dụng {gpt_comparable_score['applied_segments']}.", flush=True)
    elapsed = report["llm_latency"]
    print(f"LLM 297: cộng dồn {elapsed['latency_sum_ms']/1000:.1f} giây; "
          f"batch song song {elapsed['batch_wall_seconds']:.1f} giây; "
          f"provider {elapsed['provider_counts']}.", flush=True)
    print(f"Báo cáo: {OUT_DIR / 'benchmark_297_report.json'}", flush=True)


if __name__ == "__main__":
    main()
