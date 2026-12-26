"""Run one LLM call against the synthetic maintenance-discussion benchmark."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import request_llm_findings, validate_findings


DEFAULT_FIXTURE = ROOT / "datasets" / "discussion-eval-fixtures.json"
DEFAULT_OUTPUT = ROOT / "artifacts" / "discussion-eval-results.json"


def classification_metrics(labels: dict[str, bool], predicted: set[str]) -> dict[str, Any]:
    positives = {case_id for case_id, is_positive in labels.items() if is_positive}
    tp = len(positives & predicted)
    fp = len(predicted - positives)
    fn = len(positives - predicted)
    tn = len(labels) - tp - fp - fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    accuracy = (tp + tn) / len(labels) if labels else 0.0
    return {
        "examples": len(labels),
        "positive_examples": len(positives),
        "negative_examples": len(labels) - len(positives),
        "true_positives": tp,
        "false_positives": fp,
        "true_negatives": tn,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "accuracy": accuracy,
        "confusion_matrix": [[tn, fp], [fn, tp]],
    }


def load_benchmark(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("Benchmark must contain a non-empty 'cases' list.")
    seen_ids = set()
    for case in cases:
        case_id = case.get("case_id")
        discussion = case.get("discussion")
        if not isinstance(case_id, str) or case_id in seen_ids:
            raise ValueError("Every benchmark case needs a unique string case_id.")
        if case.get("label") not in {"concern", "no_concern"}:
            raise ValueError(f"Invalid label for benchmark case {case_id!r}.")
        if not isinstance(discussion, dict) or not {"id", "url", "title", "text"}.issubset(discussion):
            raise ValueError(f"Benchmark case {case_id!r} has an incomplete discussion.")
        seen_ids.add(case_id)
    return cases


def run_evaluation(fixture_path: Path, output_path: Path) -> dict[str, Any]:
    cases = load_benchmark(fixture_path)
    discussions = [case["discussion"] for case in cases]
    # The complete synthetic set is sent in one provider request.
    raw_findings = request_llm_findings(discussions)
    verified, audit = validate_findings(discussions, raw_findings)

    case_id_by_url = {case["discussion"]["url"]: case["case_id"] for case in cases}
    predicted = set()
    findings_by_case: dict[str, list[dict[str, Any]]] = {case["case_id"]: [] for case in cases}
    for finding in verified:
        for source in finding["sources"]:
            case_id = case_id_by_url.get(source["url"])
            if case_id:
                predicted.add(case_id)
                findings_by_case[case_id].append({
                    "summary": finding["summary"],
                    "quote": finding["quote"],
                    "confidence": finding["confidence"],
                })

    labels = {case["case_id"]: case["label"] == "concern" for case in cases}
    provider = os.getenv("LLM_PROVIDER", "groq").lower()
    model_env = "OPENAI_MODEL" if provider == "openai" else "GROQ_MODEL"
    default_model = "gpt-4.1-mini" if provider == "openai" else "openai/gpt-oss-20b"
    result = {
        "benchmark": fixture_path.name,
        "benchmark_version": json.loads(fixture_path.read_text(encoding="utf-8")).get("benchmark_version"),
        "provider": provider,
        "model": os.getenv(model_env, default_model),
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "classification": classification_metrics(labels, predicted),
        "evidence_validation": audit,
        "cases": [
            {
                "case_id": case["case_id"],
                "expected": case["label"],
                "predicted_concern": case["case_id"] in predicted,
                "findings": findings_by_case[case["case_id"]],
            }
            for case in cases
        ],
        "caveat": "Synthetic smoke benchmark only; results do not estimate performance on real GitHub discussions.",
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = run_evaluation(args.fixtures, args.output)
    metrics = result["classification"]
    audit = result["evidence_validation"]
    print(f"Provider/model: {result['provider']} / {result['model']}")
    print(f"Cases: {metrics['examples']} ({metrics['positive_examples']} concern, {metrics['negative_examples']} no concern)")
    print(
        f"Precision {metrics['precision']:.3f} · recall {metrics['recall']:.3f} · "
        f"F1 {metrics['f1']:.3f} · accuracy {metrics['accuracy']:.3f}"
    )
    print(f"Confusion matrix [ [TN, FP], [FN, TP] ]: {metrics['confusion_matrix']}")
    print(
        "Evidence checks: "
        f"{audit['verified_raw_findings']}/{audit['raw_findings']} findings had an exact supported quote and source; "
        f"{audit['unsupported_source']} unknown sources, {audit['unsupported_quote']} unsupported quotes, "
        f"{audit['duplicate_quotes_collapsed']} duplicate quotes collapsed."
    )
    print(result["caveat"])
    print(f"Saved report: {args.output}")


if __name__ == "__main__":
    main()
