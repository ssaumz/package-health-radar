"""Training dataset row extraction and local research artifact summaries."""

from __future__ import annotations

import csv
import json
import os
import re
import sqlite3
from datetime import datetime, timedelta
from typing import Any

from app.config import ROOT
from app.db import database

INACTIVITY_PROXY = (
    "At the 12-month outcome check: no GitHub release in the prior 12 months "
    "and zero commits in the prior 12 months."
)


def snapshot_features(signals_json: str) -> dict[str, int | None]:
    signals = json.loads(signals_json)
    by_label = {item.get("label"): item.get("value") for item in signals}
    release_value = by_label.get("Latest release")
    release_match = re.search(r"(\d+)\s+days ago", str(release_value or ""))
    release_days = int(release_match.group(1)) if release_match else None
    commits = by_label.get("Commits in last year")
    open_issues = by_label.get("Open issues")
    return {
        "days_since_release": release_days,
        "commits_last_year": commits if isinstance(commits, int) else None,
        "open_issues": open_issues if isinstance(open_issues, int) else None,
    }


def build_training_rows() -> tuple[list[dict[str, Any]], int, str | None, str | None]:
    with database() as connection:
        rows = connection.execute(
            "SELECT package_name, repository, signals_json, checked_at "
            "FROM snapshots ORDER BY lower(package_name), checked_at"
        ).fetchall()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        item = dict(row)
        item["time"] = datetime.fromisoformat(item["checked_at"])
        item["features"] = snapshot_features(item["signals_json"])
        grouped.setdefault(item["package_name"].lower(), []).append(item)

    examples = []
    for package_rows in grouped.values():
        by_month: dict[str, dict[str, Any]] = {}
        for item in package_rows:
            by_month.setdefault(item["time"].strftime("%Y-%m"), item)
        for sample in by_month.values():
            start = sample["time"] + timedelta(days=365)
            end = start + timedelta(days=30)
            outcomes = [item for item in package_rows if start <= item["time"] <= end]
            if not outcomes:
                continue
            outcome = min(outcomes, key=lambda item: item["time"])
            future = outcome["features"]
            if future["days_since_release"] is None or future["commits_last_year"] is None:
                continue
            features = sample["features"]
            examples.append({
                "package_name": sample["package_name"],
                "repository": sample["repository"],
                "observed_at": sample["checked_at"],
                "days_since_release": features["days_since_release"],
                "commits_last_year": features["commits_last_year"],
                "open_issues": features["open_issues"],
                "inactive_proxy_at_12_months": int(
                    future["days_since_release"] >= 365
                    and future["commits_last_year"] == 0
                ),
                "outcome_checked_at": outcome["checked_at"],
            })
    all_times = [row["checked_at"] for row in rows]
    return (
        examples,
        len(rows),
        min(all_times) if all_times else None,
        max(all_times) if all_times else None,
    )


def get_research_summary() -> dict[str, Any]:
    historical_csv = os.path.join(ROOT, "datasets", "package-health-historical.csv")
    historical_info: dict[str, Any] = {
        "available": False, "rows": 0, "packages": 0, "documented_events": 0,
    }
    if os.path.exists(historical_csv):
        try:
            with open(historical_csv, newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                pkgs: set[str] = set()
                rows = 0
                doc_events = 0
                for row in reader:
                    rows += 1
                    if row.get("package_name"):
                        pkgs.add(row["package_name"])
                    if str(row.get("documented_status_event_in_next_12_months", "")).strip() in {"0", "1"}:
                        doc_events += 1
                historical_info = {
                    "available": True,
                    "rows": rows,
                    "packages": len(pkgs),
                    "documented_events": doc_events,
                }
        except OSError:
            pass

    history_db = os.path.join(ROOT, "datasets", "package-history.sqlite3")
    cohort_info: dict[str, Any] = {
        "available": False, "packages": 0, "monthly_rows": 0, "cohort_size": 0,
    }
    cohort_csv = os.path.join(ROOT, "datasets", "package-cohort-top-pypi.csv")
    if os.path.exists(cohort_csv):
        try:
            with open(cohort_csv, encoding="utf-8") as handle:
                cohort_info["cohort_size"] = max(0, sum(1 for _ in handle) - 1)
        except OSError:
            pass
    if os.path.exists(history_db):
        try:
            conn = sqlite3.connect(history_db, timeout=5)
            try:
                packages = conn.execute("SELECT count(*) FROM packages").fetchone()[0]
                monthly_rows = conn.execute("SELECT count(*) FROM monthly_activity").fetchone()[0]
                cohort_info.update({
                    "available": True, "packages": packages, "monthly_rows": monthly_rows,
                })
            finally:
                conn.close()
        except sqlite3.Error:
            pass

    eval_path = os.path.join(ROOT, "artifacts", "discussion-eval-real-results.json")
    eval_info: dict[str, Any] = {"available": False}
    if os.path.exists(eval_path):
        try:
            with open(eval_path, encoding="utf-8") as handle:
                data = json.load(handle)
                eval_info = {
                    "available": True,
                    "benchmark": data.get("benchmark"),
                    "provider": data.get("provider"),
                    "model": data.get("model"),
                    "evaluated_at": data.get("evaluated_at"),
                    "classification": data.get("classification"),
                }
        except (OSError, ValueError):
            pass

    lgb_path = os.path.join(ROOT, "artifacts", "lightgbm-heldout-predictions.csv")
    lgb_rows = 0
    if os.path.exists(lgb_path):
        try:
            with open(lgb_path, encoding="utf-8") as handle:
                lgb_rows = max(0, sum(1 for _ in handle) - 1)
        except OSError:
            pass

    return {
        "historical_backfill": historical_info,
        "top_pypi_cohort": cohort_info,
        "discussion_benchmark": eval_info,
        "lightgbm_predictions_rows": lgb_rows,
    }
