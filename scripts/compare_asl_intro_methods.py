"""So sánh detector trên các clip ASL tự giới thiệu; không tính CER câu dịch."""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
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
    with (ROOT / "test_assets/p6/how2sign_annotations.csv").open(encoding="utf-8", newline="") as file:
        meta = {r["id"]: r for r in csv.DictReader(file) if r["id"] in ids}
    base = ROOT / "test_assets/model_tests/openfs"
    service = OpenFSInferenceService(base / "source", base / "weights/recognizer_fsboard/best_model.pth")
    load_environment_file(ROOT / ".env")
    corrector = OpenRouterCorrector.from_environment()
    results = []
    for video_id in ids:
        video = ROOT / "test_assets/p6/self_intro" / f"{video_id}.mp4"
        for mode in ("holistic", "roi_1_5", "roi_2_5"):
            print(f"Đang xử lý {video_id}: {mode}", flush=True)
            row = run(service, video, mode, "unscored")
            for key in ("cer", "reference", "landmarks"):
                row.pop(key, None)
            row.update({"id": video_id, "english_reference": meta[video_id]["text"],
                        "annotation_fps": float(meta[video_id]["fps"]),
                        "annotation_frames": int(meta[video_id]["n_frames"]),
                        "scoring": "not scored: translation is not fingerspelling label"})
            start = time.perf_counter()
            result = corrector.correct(row["prediction"])
            row["llm"] = {"text": result.text, "status": result.status, "model": result.model,
                          "elapsed_ms": round((time.perf_counter() - start) * 1000, 1)}
            results.append(row)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
