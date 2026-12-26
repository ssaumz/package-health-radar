"""Compare two baselines with whole-package holdout splits.

These are research checks, not production risk models. The targets are either
activity-based proxies or a small set of curated documented-status events.
"""

import csv
import math
from collections import Counter
from datetime import datetime
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, precision_score, recall_score
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "datasets" / "package-health-historical.csv"


def load_samples(target_field: str) -> list[tuple[str, list[float], int]]:
    with DATA_PATH.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    history = {}
    parsed_rows = []
    for row in rows:
        try:
            observed = datetime.fromisoformat(row["observed_at"])
            month_key = observed.year * 12 + observed.month - 1
            release_age = max(0.0, float(row["days_since_release"]))
            commits = max(0.0, float(row["commits_last_year"]))
        except (KeyError, TypeError, ValueError):
            continue
        package = row["package_name"]
        history[(package, month_key)] = (release_age, commits)
        parsed_rows.append((row, package, month_key, release_age, commits))

    samples = []
    for row, package, month_key, release_age, commits in parsed_rows:
        try:
            raw_target = row.get(target_field, "").strip()
            if raw_target not in {"0", "1"}:
                continue
            previous = history.get((package, month_key - 6))
            if previous is None:
                continue
            previous_release_age, previous_commits = previous
            # Negative commit trend means fewer commits than six months earlier.
            commit_trend = math.log1p(commits) - math.log1p(previous_commits)
            release_age_change = (release_age - previous_release_age) / 30.0
            features = [
                math.log1p(release_age),
                math.log1p(commits),
                commit_trend,
                release_age_change,
            ]
            samples.append((package, features, int(raw_target)))
        except (TypeError, ValueError):
            continue
    return samples


def run_model(
    title: str,
    samples: list[tuple[str, list[float], int]],
    feature_count: int,
    class_names: tuple[str, str],
) -> None:
    groups = [sample[0] for sample in samples]
    x = [sample[1][:feature_count] for sample in samples]
    y = [sample[2] for sample in samples]
    predictions: list[int | None] = [None] * len(samples)
    probabilities: list[float | None] = [None] * len(samples)
    for train_indices, test_indices in LeaveOneGroupOut().split(x, y, groups):
        train_y = [y[index] for index in train_indices]
        if len(set(train_y)) < 2:
            continue
        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(class_weight="balanced", max_iter=2000, random_state=0),
        )
        model.fit([x[index] for index in train_indices], train_y)
        positive_index = list(model[-1].classes_).index(1)
        fold_probabilities = model.predict_proba([x[index] for index in test_indices])[:, positive_index]
        for index, probability in zip(test_indices, fold_probabilities):
            probabilities[index] = float(probability)
            predictions[index] = int(probability >= 0.5)

    evaluated = [
        (truth, prediction)
        for truth, prediction in zip(y, predictions)
        if prediction is not None
    ]
    if not evaluated:
        print(f"  {title}: no package-held-out folds could be evaluated.")
        return
    truth = [item[0] for item in evaluated]
    predicted = [item[1] for item in evaluated]
    print(f"  {title}")
    print(f"    Balanced accuracy: {balanced_accuracy_score(truth, predicted):.3f}")
    print(f"    {class_names[1]} precision: {precision_score(truth, predicted, zero_division=0):.3f}")
    print(f"    {class_names[1]} recall: {recall_score(truth, predicted, zero_division=0):.3f}")
    print(f"    Confusion matrix: {confusion_matrix(truth, predicted, labels=[0, 1]).tolist()}")
    evaluated_probabilities = [
        probability for probability in probabilities if probability is not None
    ]
    print("    Threshold comparison (false alarms / missed events):")
    for threshold in (0.30, 0.50, 0.70, 0.90):
        threshold_predictions = [int(probability >= threshold) for probability in evaluated_probabilities]
        matrix = confusion_matrix(truth, threshold_predictions, labels=[0, 1])
        balanced = balanced_accuracy_score(truth, threshold_predictions)
        precision = precision_score(truth, threshold_predictions, zero_division=0)
        recall = recall_score(truth, threshold_predictions, zero_division=0)
        print(
            f"      {threshold:.2f}: balanced_accuracy={balanced:.3f}, "
            f"precision={precision:.3f}, recall={recall:.3f}, "
            f"false_alarms={matrix[0, 1]}, missed_events={matrix[1, 0]}"
        )

    by_package: dict[str, list[tuple[int, int]]] = {}
    for sample, prediction in zip(samples, predictions):
        if prediction is not None:
            by_package.setdefault(sample[0], []).append((sample[2], prediction))
    print("    Per-package held-out confusion matrices:")
    for package, values in sorted(by_package.items()):
        matrix = confusion_matrix(
            [item[0] for item in values],
            [item[1] for item in values],
            labels=[0, 1],
        ).tolist()
        print(f"      {package}: {matrix}")


def evaluate_target(target_name: str, target_field: str, class_names: tuple[str, str]) -> None:
    samples = load_samples(target_field)
    counts: dict[str, Counter] = {}
    for package, _, label in samples:
        counts.setdefault(package, Counter())[label] += 1

    print(f"\n=== {target_name} ===")
    print(f"Usable rows with six-month history: {len(samples)} across {len(counts)} packages")
    print(f"Label counts: {dict(sorted(Counter(sample[2] for sample in samples).items()))}")
    if len(samples) < 2 or len(set(sample[2] for sample in samples)) < 2:
        print("Not enough labeled rows from both classes to evaluate.")
        return
    for package, package_counts in sorted(counts.items()):
        print(f"  {package}: {class_names[0]}={package_counts[0]}, {class_names[1]}={package_counts[1]}")

    print("Package-held-out comparison:")
    run_model("Existing features: release age and commits in prior year", samples, 2, class_names)
    run_model("Plus six-month commit and release-age trends", samples, 4, class_names)


def main() -> None:
    if not DATA_PATH.exists():
        raise SystemExit(f"Dataset not found: {DATA_PATH}\nRun scripts/backfill_historical_dataset.py first.")

    evaluate_target(
        "Activity proxy: no commits and no release in the following 12 months",
        "inactive_proxy_at_12_months",
        ("active proxy", "inactive proxy"),
    )
    evaluate_target(
        "Documented event: official deprecation or archive in the following 12 months",
        "documented_status_event_in_next_12_months",
        ("no event", "event soon"),
    )
    print("\nTreat both evaluations as exploratory; neither target is verified abandonment across the ecosystem.")


if __name__ == "__main__":
    main()
