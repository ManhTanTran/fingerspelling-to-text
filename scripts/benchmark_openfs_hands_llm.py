"""Pilot Hands toàn ảnh → OpenFS → LLM với clip FSBoard có nhãn.

Chỉ gửi output model lên OpenRouter; không gửi nhãn hoặc video. Chuỗi ghép là
ví dụ tổng hợp nhiều clip, không phải câu một người ký liên tục.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from fingerspelling.inference.openfs_service import OpenFSInferenceService
from fingerspelling.inference.openrouter_corrector import OpenRouterCorrector, load_environment_file
from benchmark_openfs_hand_roi import distance, run


def metrics(reference, prediction):
    ref, pred = reference.lower().strip(), prediction.lower().strip()
    a, b = ref.split(), pred.split()
    return {"cer": distance(ref, pred) / max(1, len(ref)), "wer": distance(a, b) / max(1, len(a)),
            "exact": ref == pred}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = ROOT / "test_assets/model_tests/openfs"
    manifest = json.loads((base / "fsboard_video_pilot/video_manifest.json").read_text(encoding="utf-8"))
    labels = ["jose mullen", "6558 tates creek centre", "modesto ca", "seattle washington", "charles mora"]
    items = [next(row for row in manifest["samples"] if row["phrase"] == label) for label in labels]
    temp = args.output.parent / "long_phrase_clips"
    temp.mkdir(parents=True, exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    service = OpenFSInferenceService(base / "source", base / "weights/recognizer_fsboard/best_model.pth")
    load_environment_file(ROOT / ".env")
    corrector = OpenRouterCorrector.from_environment()
    rows = []
    for row in items:
        source = base / "fsboard_video_pilot/videos" / row["clipFilename"]
        target = temp / row["clipFilename"]
        if not target.exists():
            subprocess.run([ffmpeg, "-y", "-v", "error", "-i", str(source), "-vf", "scale=-2:720", "-an",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(target)], check=True)
        result = run(service, target, "hands_full", row["phrase"])
        result.pop("landmarks")
        raw = result["prediction"]
        start = time.perf_counter()
        corrected = corrector.correct(raw)
        result.update({"filename": row["clipFilename"], "signer": row["signerId"],
                       "raw_metrics": metrics(row["phrase"], raw), "corrected": corrected.text,
                       "correction_status": corrected.status, "correction_model": corrected.model,
                       "correction_ms": round((time.perf_counter() - start) * 1000, 1),
                       "corrected_metrics": metrics(row["phrase"], corrected.text)})
        rows.append(result)
        print(f"{row['phrase']} | raw={raw!r} | llm={corrected.text!r} ({corrected.status})", flush=True)
    reference = " ".join(row["reference"] for row in rows)
    raw = " ".join(row["prediction"] for row in rows if row["prediction"])
    start = time.perf_counter()
    correction = corrector.correct(raw)
    combined = {"reference": reference, "raw": raw, "corrected": correction.text,
                "correction_status": correction.status, "correction_model": correction.model,
                "correction_ms": round((time.perf_counter()-start)*1000, 1),
                "raw_metrics": metrics(reference, raw), "corrected_metrics": metrics(reference, correction.text),
                "note": "Ghép output của 5 video độc lập, không phải video câu liên tục."}
    args.output.write_text(json.dumps({"samples": rows, "assembled": combined}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Chuỗi ghép:", json.dumps(combined, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
