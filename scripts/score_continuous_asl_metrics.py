"""Tính BLEU/chrF/ROUGE-L bổ sung cho báo cáo benchmark ASL liên tục."""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(PROJECT_ROOT / "src"))


def normalize_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", html.unescape(text).lower())


def lcs_length(reference: list[str], hypothesis: list[str]) -> int:
    previous = [0] * (len(hypothesis) + 1)
    for ref_token in reference:
        current = [0]
        for index, hyp_token in enumerate(hypothesis, start=1):
            if ref_token == hyp_token:
                current.append(previous[index - 1] + 1)
            else:
                current.append(max(previous[index], current[-1]))
        previous = current
    return previous[-1]


def rouge_l_micro(references: list[str], hypotheses: list[str]) -> dict[str, float | int]:
    matched = reference_count = hypothesis_count = 0
    for reference, hypothesis in zip(references, hypotheses, strict=True):
        ref_tokens, hyp_tokens = normalize_tokens(reference), normalize_tokens(hypothesis)
        matched += lcs_length(ref_tokens, hyp_tokens)
        reference_count += len(ref_tokens)
        hypothesis_count += len(hyp_tokens)
    recall = matched / reference_count if reference_count else 0.0
    precision = matched / hypothesis_count if hypothesis_count else 0.0
    f1 = 2 * recall * precision / (recall + precision) if recall + precision else 0.0
    return {
        "matched_lcs_tokens": matched,
        "reference_tokens": reference_count,
        "hypothesis_tokens": hypothesis_count,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def read_annotations(path: Path) -> dict[str, list[tuple[float, str]]]:
    grouped: dict[str, list[tuple[float, str]]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            video_id = row["VIDEO_NAME"].strip()
            grouped.setdefault(video_id, []).append((float(row["START_REALIGNED"]), row["SENTENCE"].strip()))
    return {video_id: [text for _, text in sorted(rows)] for video_id, rows in grouped.items()}


def read_prediction(path: Path) -> str:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return str(payload.get("prediction", "")).strip()


def metric_bundle(references: list[str], hypotheses: list[str]) -> dict[str, Any]:
    try:
        import sacrebleu
        from sacrebleu.metrics import BLEU, CHRF
    except ImportError as exc:
        raise RuntimeError("Thiếu SacreBLEU. Cài bằng: pip install sacrebleu==2.5.1") from exc

    bleu1 = BLEU(max_ngram_order=1, lowercase=True, tokenize="13a", smooth_method="exp")
    bleu4 = BLEU(max_ngram_order=4, lowercase=True, tokenize="13a", smooth_method="exp")
    chrf = CHRF(char_order=6, word_order=0, beta=2, lowercase=True)
    score_bleu1 = bleu1.corpus_score(hypotheses, [references])
    score_bleu4 = bleu4.corpus_score(hypotheses, [references])
    score_chrf = chrf.corpus_score(hypotheses, [references])
    return {
        "bleu_1": score_bleu1.score,
        "bleu_4": score_bleu4.score,
        "bleu_1_details": {
            "system_length": score_bleu1.sys_len,
            "reference_length": score_bleu1.ref_len,
            "brevity_penalty": score_bleu1.bp,
            "ngram_precisions": score_bleu1.precisions,
        },
        "bleu_4_details": {
            "system_length": score_bleu4.sys_len,
            "reference_length": score_bleu4.ref_len,
            "brevity_penalty": score_bleu4.bp,
            "ngram_precisions": score_bleu4.precisions,
        },
        "chrf": score_chrf.score,
        "rouge_l_micro": rouge_l_micro(references, hypotheses),
        "sacrebleu_version": sacrebleu.__version__,
        "bleu_1_signature": str(bleu1.get_signature()),
        "bleu_4_signature": str(bleu4.get_signature()),
        "chrf_signature": str(chrf.get_signature()),
        "reference_unit_count": len(references),
        "reference_token_count": sum(len(normalize_tokens(text)) for text in references),
        "hypothesis_token_count": sum(len(normalize_tokens(text)) for text in hypotheses),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Chấm thêm BLEU-1, BLEU-4, chrF và ROUGE-L.")
    parser.add_argument(
        "--benchmark-root",
        type=Path,
        default=PROJECT_ROOT / "test_assets" / "continuous_how2sign",
    )
    args = parser.parse_args()
    root = args.benchmark_root.resolve()
    annotations = read_annotations(root / "selected_sentence_annotations.csv")
    integrated_dir = root / "continuous_pipeline_benchmark"
    baseline_dir = root / "continuous_baseline_benchmark"
    manifest_path = root / "selected_video_manifest.csv"
    with manifest_path.open("r", encoding="utf-8-sig", newline="") as source:
        video_ids = [row["name"].strip() for row in csv.DictReader(source)]

    references, integrated_hypotheses, baseline_hypotheses = [], [], []
    for video_id in video_ids:
        references.append(" ".join(annotations[video_id]))
        integrated_hypotheses.append(read_prediction(integrated_dir / f"{video_id}.json"))
        baseline_hypotheses.append(read_prediction(baseline_dir / f"{video_id}.json"))

    report_path = baseline_dir / "comparison_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    baseline_metrics = metric_bundle(references, baseline_hypotheses)
    integrated_metrics = metric_bundle(references, integrated_hypotheses)
    report["additional_text_metrics"] = {
        "scope": "Corpus metrics over five full-video transcripts; each video is one sample, with realigned How2Sign sentence references concatenated chronologically.",
        "normalization": "BLEU/chrF are case-insensitive SacreBLEU corpus metrics with one reference per video and 13a BLEU tokenization; ROUGE-L uses lowercased alphanumeric/apostrophe tokens and micro-aggregated LCS F1.",
        "baseline_unisign_whole_video": baseline_metrics,
        "integrated_dgs_then_unisign": integrated_metrics,
        "integrated_minus_baseline": {
            "bleu_1": integrated_metrics["bleu_1"] - baseline_metrics["bleu_1"],
            "bleu_4": integrated_metrics["bleu_4"] - baseline_metrics["bleu_4"],
            "chrf": integrated_metrics["chrf"] - baseline_metrics["chrf"],
            "rouge_l_f1_percentage_points": (
                integrated_metrics["rouge_l_micro"]["f1"] - baseline_metrics["rouge_l_micro"]["f1"]
            ) * 100,
        },
    }
    report["updated_text_metrics_at_utc"] = datetime.now(timezone.utc).isoformat()
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    metrics = report["additional_text_metrics"]
    print("Đơn vị chấm: 5 transcript video; reference ghép theo thứ tự thời gian.")
    print("Metric                       Baseline Uni-Sign    DGS + Uni-Sign")
    for key, label in (("bleu_1", "BLEU-1"), ("bleu_4", "BLEU-4"), ("chrf", "chrF")):
        left = metrics["baseline_unisign_whole_video"][key]
        right = metrics["integrated_dgs_then_unisign"][key]
        print(f"{label:<28} {left:>12.6g}             {right:>8.3f}")
    for system, label in (("baseline_unisign_whole_video", "Baseline Uni-Sign"), ("integrated_dgs_then_unisign", "DGS + Uni-Sign")):
        values = metrics[system]["rouge_l_micro"]
        print(f"ROUGE-L micro F1 ({label})    {values['f1'] * 100:.3f}")
    print(f"Đã cập nhật: {report_path}")


if __name__ == "__main__":
    main()
