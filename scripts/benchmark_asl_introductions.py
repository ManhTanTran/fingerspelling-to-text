"""Chạy thử video ASL giới thiệu, không chấm nhãn dịch như fingerspelling."""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from benchmark_openfs_hand_roi import run
from fingerspelling.inference.openfs_service import OpenFSInferenceService
from fingerspelling.inference.openrouter_corrector import OpenRouterCorrector, load_environment_file


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    ids = ["g0iNy-yPisM_0", "g2nvBjp0loQ_0", "g3V0BsmDUgY_0"]
    with (ROOT / "test_assets/p6/how2sign_annotations.csv").open(encoding="utf-8", newline="") as stream:
        annotations = {r["id"]: r for r in csv.DictReader(stream) if r["id"] in ids}
    base = ROOT / "test_assets/model_tests/openfs"
    service = OpenFSInferenceService(base / "source", base / "weights/recognizer_fsboard/best_model.pth")
    load_environment_file(ROOT / ".env")
    corrector = OpenRouterCorrector.from_environment()
    rows = []
    for clip_id in ids:
        video = ROOT / "test_assets/p6/self_intro" / f"{clip_id}.mp4"
        row = run(service, video, "hands_full", "unscored")
        for key in ("cer", "reference", "landmarks"):
            row.pop(key, None)
        row.update({"id": clip_id, "video": str(video), "english_reference": annotations[clip_id]["text"],
                    "annotation_fps": float(annotations[clip_id]["fps"]),
                    "annotation_frames": int(annotations[clip_id]["n_frames"]),
                    "scoring": "unscored: English translation is not a fingerspelling transcript"})
        start = time.perf_counter()
        correction = corrector.correct(row["prediction"])
        row["llm_current"] = {"text": correction.text, "status": correction.status, "model": correction.model,
                              "elapsed_ms": round((time.perf_counter() - start) * 1000, 1)}
        key = os.environ.get("OPENROUTER_API_KEY", "")
        if key:
            payload = {"model": os.environ.get("OPENROUTER_MODEL", "openai/gpt-oss-20b"), "temperature": 0,
                       "reasoning_effort": "low", "max_tokens": 1024,
                       "messages": [{"role": "system", "content": "Conservatively fix clearly obvious spelling and missing spaces in this ASL fingerspelling transcription. You may add spaces, but do not invent words, change digits, translate, or add context. Preserve names and numbers when uncertain. Output only corrected text."},
                                    {"role": "user", "content": row["prediction"]}]}
            request = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(payload).encode(),
                         headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
            start = time.perf_counter()
            try:
                with urllib.request.urlopen(request, timeout=35) as response:
                    choice = json.load(response)["choices"][0]
                row["llm_experiment"] = {"text": choice["message"].get("content"), "finish_reason": choice.get("finish_reason"),
                                         "elapsed_ms": round((time.perf_counter() - start) * 1000, 1)}
            except Exception as exc:
                row["llm_experiment"] = {"error_type": type(exc).__name__}
        rows.append(row)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
