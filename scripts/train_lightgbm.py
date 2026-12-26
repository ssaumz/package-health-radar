"""Compare LightGBM with a linear baseline using package-held-out folds.

This experiment is intentionally separate from the live heuristic score. The
curated event dataset is small and the labels are incomplete, so results are
research evidence rather than a production prediction model.
"""

from __future__ import annotations

import argparse
import csv
import math
from collections import Counter
from datetime import datetime
from pathlib import Path

from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "datasets" / "package-health-historical.csv"
OUTPUT_PATH = ROOT / "artifacts" / "lightgbm-heldout-predictions.csv"
TARGETS = {
    "documented": (
        "documented_status_event_in_next_12_months",
        "documented deprecation/archive event",
    ),
    "proxy": ("inactive_proxy_at_12_months", "activity proxy"),
}
FEATURE_NAMES = (
    "log_release_age_days",
    "log_commits_last_year",
    "six_month_commit_log_change",
    "six_month_release_age_change_months",
)


def load_samples(target_field: str) -> list[dict[str, object]]:
    with DATA_PATH.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    monthly: dict[tuple[str, int], tuple[float, float]] = {}
    parsed = []
    for row in rows:
        try:
            observed = datetime.fromisoformat(row["observed_at"])
            month_key = observed.year * 12 + observed.month - 1
            release_age = max(0.0, float(row["days_since_release"]))
            commits = max(0.0, float(row["commits_last_year"]))
            package = row["package_name"].strip().lower()
            label_text = row.get(target_field, "").strip()
            if not package or label_text not in {"0", "1"}:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        monthly[(package, month_key)] = (release_age, commits)
        parsed.append((row, package, month_key, release_age, commits, int(label_text)))

    samples = []
    for row, package, month_key, release_age, commits, label in parsed:
        previous = monthly.get((package, month_key - 6))
        if previous is None:
            continue
        previous_release_age, previous_commits = previous
        features = [
            math.log1p(release_age),
            math.log1p(commits),
            math.log1p(commits) - math.log1p(previous_commits),
            (release_age - previous_release_age) / 30.0,
        ]
        samples.append({
            "package": package,
            "observed_at": row["observed_at"],
            "features": features,
            "label": label,
            "repository": row.get("repository", ""),
        })
    return samples


def build_model(kind: str):
    if kind == "lightgbm":
        return LGBMClassifier(
            objective="binary",
            n_estimators=80,
            learning_rate=0.04,
            max_depth=2,
            num_leaves=4,
            min_child_samples=12,
            class_weight="balanced",
            reg_lambda=2.0,
            verbosity=-1,
            random_state=17,
            n_jobs=1,
        )
    return make_pipeline(
        StandardScaler(),
        LogisticRegression(class_weight="balanced", max_iter=2000, random_state=17),
    )


def evaluate(kind: str, samples: list[dict[str, object]], target_label: str) -> list[dict[str, object]]:
    features = [sample["features"] for sample in samples]
    labels = [int(sample["label"]) for sample in samples]
    packages = [str(sample["package"]) for sample in samples]
    output: list[dict[str, object]] = []

    for train_indices, test_indices in LeaveOneGroupOut().split(features, labels, packages):
        train_labels = [labels[index] for index in train_indices]
        if len(set(train_labels)) < 2:
            continue
        model = build_model(kind)
        model.fit([features[index] for index in train_indices], train_labels)
        positive_index = list(model.classes_).index(1)
        probabilities = model.predict_proba([features[index] for index in test_indices])[:, positive_index]
        for index, probability in zip(test_indices, probabilities):
            output.append({
                "target": target_label,
                "model": kind,
                "package": packages[index],
                "observed_at": samples[index]["observed_at"],
                "truth": labels[index],
                "probability": float(probability),
                "repository": samples[index]["repository"],
            })
    return output


def report(kind: str, rows: list[dict[str, object]]) -> None:
    if not rows:
        print(f"  {kind}: no eligible package-held-out folds.")
        return
    truth = [int(row["truth"]) for row in rows]
    scores = [float(row["probability"]) for row in rows]
    print(f"  {kind} · {len(rows)} held-out rows")
    if len(set(truth)) > 1:
        print(f"    AUROC: {roc_auc_score(truth, scores):.3f}")
        print(f"    Average precision: {average_precision_score(truth, scores):.3f}")
    else:
        print("    AUROC and average precision unavailable: one label class.")
    for threshold in (0.30, 0.50, 0.70, 0.90):
        predicted = [int(score >= threshold) for score in scores]
        matrix = confusion_matrix(truth, predicted, labels=[0, 1])
        print(
            f"    threshold {threshold:.2f}: balanced accuracy="
            f"{balanced_accuracy_score(truth, predicted):.3f}, "
            f"precision={precision_score(truth, predicted, zero_division=0):.3f}, "
            f"recall={recall_score(truth, predicted, zero_division=0):.3f}, "
            f"false alarms={matrix[0, 1]}, missed events={matrix[1, 0]}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("documented", "proxy", "both"), default="documented")
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    args = parser.parse_args()
    if not DATA_PATH.exists():
        raise SystemExit(f"Dataset not found: {DATA_PATH}. Run scripts/backfill_historical_dataset.py first.")

    selected = TARGETS if args.target == "both" else {args.target: TARGETS[args.target]}
    all_predictions = []
    for target_key, (target_field, target_label) in selected.items():
        samples = load_samples(target_field)
        counts = Counter((str(sample["package"]), int(sample["label"])) for sample in samples)
        packages = sorted({str(sample["package"]) for sample in samples})
        print(f"\n=== {target_label} ({target_key}) ===")
        print(f"Rows with six-month history: {len(samples)} across {len(packages)} packages")
        print(f"Package and class counts: {dict(sorted(counts.items()))}")
        if len(packages) < 2 or len({int(sample["label"]) for sample in samples}) < 2:
            print("Not enough package groups and label classes to evaluate.")
            continue
        print("Package-held-out comparison (each package is excluded from its own training fold):")
        for kind in ("logistic", "lightgbm"):
            predictions = evaluate(kind, samples, target_label)
            report(kind, predictions)
            all_predictions.extend(predictions)

    if all_predictions:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=("target", "model", "package", "observed_at", "truth", "probability", "repository"),
                lineterminator="\n",
            )
            writer.writeheader()
            writer.writerows(all_predictions)
        print(f"\nSaved held-out predictions for review: {args.output}")
    print("\nResearch only: labels are incomplete proxies/events; package-held-out results do not establish production accuracy.")


if __name__ == "__main__":
    main()
