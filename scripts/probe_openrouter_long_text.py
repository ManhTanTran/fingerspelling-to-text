"""Thử prompt cho chuỗi dài; chỉ gửi output nhận dạng, không gửi nhãn/video."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from fingerspelling.inference.openrouter_corrector import load_environment_file
from benchmark_openfs_hand_roi import distance


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample-results", type=Path, required=True)
    parser.add_argument("--concatenated-result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.sample_results.read_text(encoding="utf-8"))
    concat = json.loads(args.concatenated_result.read_text(encoding="utf-8"))
    if isinstance(concat, list):
        concat = concat[0]
    sample = next(x for x in data["samples"] if x["reference"] == "modesto ca")
    items = [("single", sample["prediction"], sample["reference"]),
             ("assembled", data["assembled"]["raw"], data["assembled"]["reference"]),
             ("long_onepass", concat["prediction"], concat["reference"])]
    load_environment_file(ROOT / ".env")
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        raise RuntimeError("Chưa cấu hình OPENROUTER_API_KEY")
    rows = []
    for name, raw, reference in items:
        payload = {"model": os.environ.get("OPENROUTER_MODEL", "openai/gpt-oss-20b"), "temperature": 0,
                   "reasoning_effort": "low", "max_tokens": 1024,
                   "messages": [{"role": "system", "content": "Conservatively fix clearly obvious spelling and missing spaces in this ASL fingerspelling transcription. You may add spaces, but do not invent words, change digits, translate, or add context. Preserve names and numbers when uncertain. Output only corrected text."},
                                {"role": "user", "content": raw}]}
        request = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(payload).encode(),
                    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=35) as response:
                body = json.load(response)
            choice = body["choices"][0]
            content = choice["message"].get("content")
            predicted = content.strip() if isinstance(content, str) and content.strip() else raw
            row = {"name": name, "raw": raw, "reference": reference, "candidate": content,
                   "finish_reason": choice.get("finish_reason"), "elapsed_ms": round((time.perf_counter()-start)*1000, 1),
                   "raw_cer": distance(reference.lower(), raw.lower())/len(reference),
                   "corrected_cer": distance(reference.lower(), predicted.lower())/len(reference),
                   "raw_wer": distance(reference.lower().split(), raw.lower().split())/len(reference.split()),
                   "corrected_wer": distance(reference.lower().split(), predicted.lower().split())/len(reference.split())}
        except Exception as exc:
            row = {"name": name, "error_type": type(exc).__name__}
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
