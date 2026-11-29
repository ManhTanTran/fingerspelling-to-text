"""So sánh transcript benchmark trước và sau hiệu đính bằng OpenRouter."""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fingerspelling.inference.openrouter_corrector import load_environment_file
from benchmark_continuous_asl_pipeline import aggregate_edits, edit_counts
from score_continuous_asl_metrics import metric_bundle

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
load_environment_file(ROOT / ".env")
KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
MODEL = os.environ.get("OPENROUTER_MODEL", "openai/gpt-oss-20b")
FOLDER = ROOT / "test_assets/continuous_how2sign/continuous_how2sign_long/continuous_pipeline_297_test"
OUT = FOLDER / "llm_correction_297.jsonl"
PROMPT = ("You are a conservative editor of an ASL-to-English machine translation draft. "
          "Fix only obvious grammar, spelling and accidental repetitions. Preserve all factual "
          "content, names, numbers, uncertainty and sentence order. Do not infer missing content, "
          "add details, answer questions, or summarize. If unsure, keep the original. "
          "Return only the corrected transcript, without quotes or commentary.")

def correct(row):
    raw = row["result"]["prediction"].strip()
    if not raw:
        return {"stream_id": row["stream_id"], "raw": raw, "corrected": raw, "status": "empty"}
    payload = {"model": MODEL, "temperature": 0, "reasoning_effort": "low", "max_tokens": 2048,
               "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": raw}]}
    request = Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(payload).encode(),
                      {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"}, method="POST")
    for attempt in range(4):
        try:
            with urlopen(request, timeout=120) as response:
                data = json.load(response)
            choice = data["choices"][0]
            output = (choice["message"].get("content") or "").strip()
            if not output or choice.get("finish_reason") == "length":
                raise ValueError("Đầu ra rỗng hoặc bị cắt")
            return {"stream_id": row["stream_id"], "raw": raw, "corrected": output,
                    "status": "ok", "usage": data.get("usage", {}), "model": data.get("model", MODEL)}
        except (HTTPError, OSError, ValueError, KeyError, IndexError) as exc:
            error = f"{type(exc).__name__}: {getattr(exc, 'code', '')}"
            if attempt < 3:
                time.sleep(2 ** attempt)
    return {"stream_id": row["stream_id"], "raw": raw, "corrected": raw, "status": "error", "error": error}

def main():
    if not KEY:
        raise SystemExit("Thiếu OPENROUTER_API_KEY trong môi trường hoặc .env.")
    rows = [json.loads(line) for line in (FOLDER / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [row for row in rows if row["run_status"] == "success"]
    previous = {}
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            if item["status"] in {"ok", "empty"}:
                previous[item["stream_id"]] = item
    pending = [row for row in rows if row["stream_id"] not in previous]
    print(f"Model {MODEL}; {len(rows)} stream; còn {len(pending)} cần xử lý", flush=True)
    with OUT.open("a", encoding="utf-8") as output, ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(correct, row) for row in pending]
        for index, future in enumerate(as_completed(futures), 1):
            item = future.result()
            previous[item["stream_id"]] = item
            output.write(json.dumps(item, ensure_ascii=False) + "\n")
            output.flush()
            if index % 10 == 0 or index == len(pending):
                print(f"Đã xử lý {index}/{len(pending)}; lỗi: {sum(x['status'] == 'error' for x in previous.values())}", flush=True)
    success = [row for row in rows if previous[row["stream_id"]]["status"] in {"ok", "empty"}]
    refs = [row["manifest"]["reference_text"] for row in success]
    raw = [previous[row["stream_id"]]["raw"] for row in success]
    corrected = [previous[row["stream_id"]]["corrected"] for row in success]
    report = {"model": MODEL, "total": len(rows), "successful": len(success), "failed": len(rows)-len(success),
              "prompt": PROMPT, "raw": {"wer": aggregate_edits(list(zip(refs, raw))), "metrics": metric_bundle(refs, raw)},
              "llm": {"wer": aggregate_edits(list(zip(refs, corrected))), "metrics": metric_bundle(refs, corrected)}}
    with (FOLDER / "llm_correction_297_comparison.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["stream_id", "reference", "raw", "corrected", "raw_edits", "corrected_edits"])
        for row, ref, before, after in zip(success, refs, raw, corrected):
            a, b = edit_counts(ref, before), edit_counts(ref, after)
            writer.writerow([row["stream_id"], ref, before, after, sum(a[k] for k in ("S", "D", "I")), sum(b[k] for k in ("S", "D", "I"))])
    (FOLDER / "llm_correction_297_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)

if __name__ == "__main__":
    main()
