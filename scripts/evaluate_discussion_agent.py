"""Evaluate the deployed tool-using discussion agent on source-labeled cases."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent import run_discussion_agent
from app.main import fetch_json, validate_findings
from scripts.evaluate_discussions import classification_metrics, load_benchmark, repository_metrics

DEFAULT_FIXTURE = ROOT / "datasets" / "discussion-eval-real.json"
DEFAULT_OUTPUT = ROOT / "artifacts" / "discussion-agent-eval-results.json"


def add_audit(total: dict[str, int], current: dict[str, int]) -> None:
    for key, value in current.items():
        total[key] = total.get(key, 0) + value


def run_evaluation(fixture_path: Path, output_path: Path, start: int = 0, limit: int = 0) -> dict[str, Any]:
    all_cases = load_benchmark(fixture_path)
    cases = all_cases[start: start + limit if limit else None]
    predicted: set[str] = set()
    output_cases: list[dict[str, Any]] = []
    audit = {"raw_findings": 0, "verified_raw_findings": 0, "unsupported_source": 0, "unsupported_quote": 0, "duplicate_quotes_collapsed": 0}
    tool_counts: Counter[str] = Counter()
    provider_model: tuple[str, str] | None = None
    stop_reason = None

    for index, case in enumerate(cases, start + 1):
        repository = case.get("repository")
        if not repository:
            raise ValueError(f"Agent evaluation case {case['case_id']} needs a repository.")
        print(f"[{index}/{len(all_cases)}] {case['case_id']} ({repository})", flush=True)
        try:
            result = run_discussion_agent(repository, [case["discussion"]], fetch_json)
        except Exception as exc:
            stop_reason = str(getattr(exc, "detail", exc))
            print(f"Stopped at {case['case_id']}: {stop_reason}", flush=True)
            break
        verified, case_audit = validate_findings(result["discussions"], result["findings"])
        add_audit(audit, case_audit)
        tool_counts.update(item["tool"] for item in result["tool_trace"])
        provider_model = tuple(result["provider_model"])
        predicted_concern = bool(verified)
        if predicted_concern:
            predicted.add(case["case_id"])
        output_cases.append({
            "case_id": case["case_id"],
            "repository": repository,
            "expected": case["label"],
            "predicted_concern": predicted_concern,
            "summary": result["summary"],
            "recommendation": result["recommendation"],
            "tool_trace": result["tool_trace"],
            "source_url": case["discussion"]["url"],
            "annotation_basis": case.get("annotation_basis"),
            "findings": verified,
            "evidence_validation": case_audit,
        })

    labels = {case["case_id"]: case["label"] == "concern" for case in cases[:len(output_cases)]}
    provider, model = provider_model or (os.getenv("LLM_PROVIDER", "groq").lower(), "not called")
    result = {
        "benchmark": fixture_path.name,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "provider": provider,
        "model": model,
        "status": "complete" if len(output_cases) == len(cases) else "partial",
        "requested_cases": len(cases),
        "evaluated_cases": len(output_cases),
        "classification": classification_metrics(labels, predicted),
        "per_repository": repository_metrics(cases[:len(output_cases)], predicted),
        "evidence_validation": audit,
        "tool_calls": dict(sorted(tool_counts.items())),
        "cases": output_cases,
        "stop_reason": stop_reason,
        "caveat": "Small pilot with provisional single-review labels on selected discussion excerpts. Metrics describe this set only and are not general accuracy estimates.",
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--start", type=int, default=0, help="Zero-based fixture offset for resuming a partial run.")
    parser.add_argument("--limit", type=int, default=0, help="Maximum cases to evaluate; 0 means all remaining cases.")
    args = parser.parse_args()
    result = run_evaluation(args.fixtures, args.output, args.start, args.limit)
    metrics = result["classification"]
    print(f"Status: {result['status']} · evaluated {result['evaluated_cases']}/{result['requested_cases']}")
    print(f"Provider/model: {result['provider']} / {result['model']}")
    print(f"Precision {metrics['precision']:.3f} · recall {metrics['recall']:.3f} · F1 {metrics['f1']:.3f}")
    print(f"Confusion matrix [ [TN, FP], [FN, TP] ]: {metrics['confusion_matrix']}")
    print(f"Tool calls: {result['tool_calls']}")
    print(f"Exact-quote findings: {result['evidence_validation']['verified_raw_findings']}/{result['evidence_validation']['raw_findings']}")
    print(result["caveat"])
    print(f"Saved report: {args.output}")


if __name__ == "__main__":
    main()
