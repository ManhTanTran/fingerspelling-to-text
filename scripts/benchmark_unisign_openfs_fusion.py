"""Pilot benchmark fusion với ranh giới fingerspelling oracle của ASL STEM Wiki.

Nhãn chuẩn dùng để chấm offline, không gửi cho LLM hay quyết định ghép. Video,
timestamp vùng đã có chú giải và output model phải có sẵn trong workspace.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from benchmark_openfs_hand_roi import distance, run
from fingerspelling.inference.openfs_service import OpenFSInferenceService
from fingerspelling.inference.openrouter_corrector import load_environment_file


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def conservative_merge(sentence, candidates):
    """Chỉ đề xuất thay một token gần giống, không dùng nhãn chuẩn."""
    current = sentence
    changes = []
    for candidate in candidates:
        word = candidate.strip().lower()
        if not re.fullmatch(r"[a-z]{4,}", word):
            continue
        tokens = list(re.finditer(r"[A-Za-z]+", current))
        scored = sorted(((difflib.SequenceMatcher(None, word, x.group().lower()).ratio(), x) for x in tokens),
                        key=lambda pair: pair[0], reverse=True)
        if not scored:
            continue
        best, match = scored[0]
        second = scored[1][0] if len(scored) > 1 else 0
        # Đòi hỏi một đích gần giống duy nhất; hai từ giống hệt không nên sửa.
        if best < .8 or (best - second) < .1 or match.group().lower() == word:
            continue
        replacement = word.capitalize() if match.group()[0].isupper() else word
        changes.append({"from": match.group(), "to": replacement, "similarity": round(best, 3)})
        current = current[:match.start()] + replacement + current[match.end():]
    return current, changes


def llm_merge(sentence, candidates):
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        return {"status": "not_configured", "text": sentence}
    payload = {"model": os.environ.get("OPENROUTER_MODEL", "openai/gpt-oss-20b"), "temperature": 0,
               "reasoning_effort": "low", "max_tokens": 1024,
               "messages": [{"role": "system", "content": "You receive an ASL translation draft and noisy fingerspelling candidates. The candidates can be wrong. Only replace a single existing word when a candidate is clearly the same word with an obvious spelling error. Do not add facts, invent words, change numbers, or rewrite other parts. If unsure keep the draft unchanged. Output only the resulting sentence."},
                            {"role": "user", "content": json.dumps({"draft": sentence, "candidates": candidates}, ensure_ascii=False)}]}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(payload).encode(),
          headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=35) as response:
            choice = json.load(response)["choices"][0]
        text = choice["message"].get("content")
        if not isinstance(text, str) or not text.strip() or choice.get("finish_reason") != "stop":
            return {"status": "invalid", "text": sentence, "elapsed_ms": (time.perf_counter()-start)*1000}
        return {"status": "suggestion", "text": text.strip(), "elapsed_ms": (time.perf_counter()-start)*1000}
    except Exception as exc:
        return {"status": "unavailable", "text": sentence, "error_type": type(exc).__name__,
                "elapsed_ms": (time.perf_counter()-start)*1000}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    names = ["042652690244531-14194_17_0", "822746339184516-689_9_17", "9015595343713942-4183_10_24"]
    annotations = json.loads((ROOT / "test_assets/p6/asl_stem_wiki/segments_manifest.json").read_text(encoding="utf8"))
    base = ROOT / "test_assets/model_tests/openfs"
    service = OpenFSInferenceService(base / "source", base / "weights/recognizer_fsboard/best_model.pth")
    load_environment_file(ROOT / ".env")
    samples = []
    for name in names:
        spans = [s for s in annotations if s.get("filename") == name + ".mp4" and s.get("segment_path")]
        uni = json.loads((ROOT / "test_assets/model_tests/unisign" / f"{name}.json").read_text(encoding="utf8"))
        rows = []
        for span in spans:
            path = Path(span["segment_path"])
            if not path.exists():
                raise FileNotFoundError(path)
            print(f"Đang nhận dạng span {name} [{span['span_start_frame']}:{span['span_end_frame_exclusive']}]", flush=True)
            output = run(service, path, "hands_full", span["reference"])
            output.pop("landmarks", None)
            output.update({"span_start_frame": span["span_start_frame"],
                           "span_end_frame_exclusive": span["span_end_frame_exclusive"], "path": str(path)})
            rows.append(output)
        draft = uni["prediction"]
        candidates = [x["prediction"] for x in rows]
        merge, changes = conservative_merge(draft, candidates)
        llm = llm_merge(draft, candidates)
        ref = spans[0]["sentence"]
        ref_tokens = normalize(ref).split()
        scores = {}
        for mode, text in [("uni", draft), ("conservative", merge), ("llm", llm["text"])]:
            tokens = normalize(text).split()
            scores[mode] = {"word_edits": distance(ref_tokens, tokens), "reference_words": len(ref_tokens),
                            "wer": distance(ref_tokens, tokens)/len(ref_tokens)}
        sample = {"video": name, "reference_translation": ref, "boundary_source": "oracle annotation",
                  "unisign": uni, "spans": rows, "conservative_text": merge,
                  "conservative_changes": changes, "llm": llm, "sentence_metrics_exploratory": scores}
        samples.append(sample)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({"samples": samples}, ensure_ascii=False, indent=2), encoding="utf8")
        print(json.dumps({"video": name, "draft": draft, "candidates": candidates,
                          "merge": merge, "changes": changes, "llm": llm, "scores": scores}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
