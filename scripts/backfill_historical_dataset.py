"""Build estimated monthly training examples from public GitHub history."""

import csv
import argparse
import json
import os
import re
import sqlite3
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from calendar import monthrange
from datetime import datetime, timedelta, timezone
from pathlib import Path

import certifi
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=True)
DB_PATH = Path(os.getenv("PACKAGE_RADAR_DB", ROOT / "package_health.db"))
OUTPUT_PATH = ROOT / "datasets" / "package-health-historical.csv"
MONTHS_TO_FETCH = 180
CURATED_CONTROL_PACKAGES = (
    "pycrypto",
    "nose",
    "pep8",
    "flask-script",
    "onedrivesdk",
    "google-generativeai",
    "boto",
    "pyrogram",
    "gurobipy-stubs",
    "typed-ast",
)
CURATED_REPOSITORIES = {
    "pycrypto": "pycrypto/pycrypto",
    "nose": "nose-devs/nose",
    "pep8": "PyCQA/pep8",
    "flask-script": "smurfix/flask-script",
    "onedrivesdk": "OneDrive/onedrive-sdk-python",
    "google-generativeai": "google-gemini/deprecated-generative-ai-python",
    "boto": "boto/boto",
    "pyrogram": "pyrogram/pyrogram",
    "gurobipy-stubs": "Gurobi/gurobipy-stubs",
    "typed-ast": "python/typed_ast",
}
DOCUMENTED_STATUS_EVENTS = {
    "onedrivesdk": {
        "date": "2024-10-02T00:00:00+00:00",
        "kind": "SDK deprecation and repository archive",
        "source": "https://github.com/OneDrive/onedrive-sdk-python/issues/209",
    },
    "google-generativeai": {
        "date": "2025-12-16T00:00:00+00:00",
        "kind": "Repository archive after SDK end of support",
        "source": "https://github.com/google-gemini/deprecated-generative-ai-python",
    },
    "boto": {
        "date": "2024-05-10T00:00:00+00:00",
        "kind": "Deprecated and replaced by Boto3; repository archived",
        "source": "https://github.com/boto/boto",
    },
    "pyrogram": {
        "date": "2024-12-23T00:00:00+00:00",
        "kind": "Project no longer maintained; repository archived",
        "source": "https://github.com/pyrogram/pyrogram",
    },
    "gurobipy-stubs": {
        "date": "2024-03-11T00:00:00+00:00",
        "kind": "Package no longer maintained; repository archived",
        "source": "https://github.com/Gurobi/gurobipy-stubs",
    },
    "typed-ast": {
        "date": "2023-07-05T00:00:00+00:00",
        "kind": "Project no longer maintained; repository archived",
        "source": "https://github.com/python/typed_ast",
    },
}
GITHUB_RESERVED_PATHS = {"sponsors", "orgs", "topics", "settings", "login", "features", "marketplace", "pricing", "about", "explore", "collections", "trending", "codespaces", "new"}


def shift_month(year: int, month: int, offset: int) -> tuple[int, int]:
    index = year * 12 + month - 1 + offset
    return index // 12, index % 12 + 1


def request_json(url: str) -> tuple[object, str]:
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("Set GITHUB_TOKEN in the project .env file before running this script.")
    request = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "PackageHealthRadar/0.1",
    })
    try:
        with urllib.request.urlopen(request, timeout=20, context=ssl.create_default_context(cafile=certifi.where())) as response:
            return json.load(response), response.headers.get("Link", "")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub returned HTTP {exc.code} for {url.split('?')[0]}") from exc


def github_repo(package: str) -> str | None:
    encoded = urllib.parse.quote(package, safe="")
    request = urllib.request.Request(
        f"https://pypi.org/pypi/{encoded}/json",
        headers={"User-Agent": "PackageHealthRadar/0.1"},
    )
    with urllib.request.urlopen(request, timeout=20, context=ssl.create_default_context(cafile=certifi.where())) as response:
        info = json.load(response).get("info", {})
    urls = [info.get("home_page") or "", *(info.get("project_urls") or {}).values()]
    for url in urls:
        match = re.search(r"github\.com/([^/\s]+)/([^/#?\s]+)", url, re.I)
        if match:
            if match.group(1).lower() in GITHUB_RESERVED_PATHS:
                continue
            return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    return None


def monthly_commit_count(repo: str, start: datetime, end: datetime) -> int:
    query = urllib.parse.urlencode({
        "since": start.isoformat().replace("+00:00", "Z"),
        "until": end.isoformat().replace("+00:00", "Z"),
        "per_page": 1,
    })
    result, link = request_json(f"https://api.github.com/repos/{repo}/commits?{query}")
    if not result:
        return 0
    last_link = next((part for part in link.split(",") if 'rel="last"' in part), "")
    match = re.search(r"[?&]page=(\d+)", last_link)
    return int(match.group(1)) if match else 1


def release_dates(package: str) -> list[datetime]:
    encoded = urllib.parse.quote(package, safe="")
    request = urllib.request.Request(
        f"https://pypi.org/pypi/{encoded}/json",
        headers={"User-Agent": "PackageHealthRadar/0.1"},
    )
    with urllib.request.urlopen(request, timeout=20, context=ssl.create_default_context(cafile=certifi.where())) as response:
        data = json.load(response)
    dates = []
    for files in data.get("releases", {}).values():
        uploads = []
        for file_info in files:
            value = file_info.get("upload_time_iso_8601") or file_info.get("upload_time")
            if value:
                uploads.append(datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc))
        if uploads:
            dates.append(min(uploads))
    return sorted(set(dates))


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill monthly historical package activity labels.")
    parser.add_argument("--refresh", action="store_true", help="Re-fetch all tracked packages instead of reusing existing CSV rows.")
    args = parser.parse_args()
    if not DB_PATH.exists():
        raise SystemExit(f"Database not found at {DB_PATH}. Run the app once first.")
    with sqlite3.connect(DB_PATH) as connection:
        packages = [row[0] for row in connection.execute("SELECT package_name FROM tracked_packages ORDER BY package_name COLLATE NOCASE")]
    if not packages:
        raise SystemExit("No tracked packages found. Add packages to the watchlist first.")
    now = datetime.now(timezone.utc)
    months = []
    for offset in range(MONTHS_TO_FETCH, 0, -1):
        year, month = shift_month(now.year, now.month, -offset)
        next_year, next_month = shift_month(year, month, 1)
        start = datetime(year, month, 1, tzinfo=timezone.utc)
        end = datetime(next_year, next_month, 1, tzinfo=timezone.utc) - timedelta(seconds=1)
        months.append({"start": start, "end": end})

    examples = []
    already_collected = set()
    if OUTPUT_PATH.exists() and not args.refresh:
        with OUTPUT_PATH.open(newline="", encoding="utf-8") as handle:
            # Samples before the first PyPI release have no meaningful package activity label.
            examples = [row for row in csv.DictReader(handle) if row.get("days_since_release")]
        already_collected = {row.get("package_name", "").lower() for row in examples}
    packages = list(dict.fromkeys([*packages, *CURATED_CONTROL_PACKAGES]))
    for package in packages:
        if package.lower() in already_collected:
            print(f"Reusing existing rows for {package}.")
            continue
        try:
            repo = CURATED_REPOSITORIES.get(package.lower()) or github_repo(package)
        except Exception as exc:
            print(f"Skipping {package}: could not read PyPI metadata ({exc}).")
            continue
        if not repo:
            print(f"Skipping {package}: no GitHub repository found on PyPI.")
            continue
        print(f"Collecting monthly history for {package} ({repo})…")
        try:
            counts = []
            for month in months:
                counts.append(monthly_commit_count(repo, month["start"], month["end"]))
                time.sleep(0.15)
            releases = release_dates(package)
            time.sleep(0.15)
        except Exception as exc:
            print(f"Skipping {package}: could not read {repo} history ({exc}).")
            continue

        # Require 12 months of prior features and 12 months of later outcome data.
        for index in range(11, len(months) - 12):
            feature_end = months[index]["end"]
            outcome_start = months[index + 1]["start"]
            outcome_end = months[index + 12]["end"]
            prior_releases = [stamp for stamp in releases if stamp <= feature_end]
            last_release = prior_releases[-1] if prior_releases else None
            if last_release is None:
                continue
            future_release = any(outcome_start <= stamp <= outcome_end for stamp in releases)
            future_commits = sum(counts[index + 1:index + 13])
            examples.append({
                "package_name": package,
                "repository": f"https://github.com/{repo}",
                "observed_at": feature_end.isoformat(),
                "days_since_release": (feature_end - last_release).days if last_release else "",
                "commits_last_year": sum(counts[index - 11:index + 1]),
                "open_issues": "",
                "inactive_proxy_at_12_months": int(future_commits == 0 and not future_release),
                "outcome_window_end": outcome_end.isoformat(),
                "label_source": "historical GitHub commit/release proxy",
                "dataset_role": "curated control" if package.lower() in {name.lower() for name in CURATED_CONTROL_PACKAGES} else "tracked package",
            })
        print(f"  Added {max(0, len(months) - 23)} candidate monthly rows.")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    documented_label_count = 0
    documented_positive_count = 0
    documented_packages = set()
    for row in examples:
        event = DOCUMENTED_STATUS_EVENTS.get(row.get("package_name", "").lower())
        row["documented_status_event_in_next_12_months"] = ""
        row["documented_status_event"] = ""
        row["documented_status_source"] = ""
        if not event:
            continue
        observed_at = datetime.fromisoformat(row["observed_at"])
        outcome_end = datetime.fromisoformat(row["outcome_window_end"])
        event_at = datetime.fromisoformat(event["date"])
        # Only score rows observed before the documented event. Post-event rows
        # are not at risk of a first declared deprecation/archive event.
        if event_at <= observed_at:
            continue
        is_event_soon = int(event_at <= outcome_end)
        row["documented_status_event_in_next_12_months"] = is_event_soon
        row["documented_status_event"] = event["kind"]
        row["documented_status_source"] = event["source"]
        documented_label_count += 1
        documented_positive_count += is_event_soon
        documented_packages.add(row["package_name"])

    fields = [
        "package_name", "repository", "observed_at", "days_since_release",
        "commits_last_year", "open_issues", "inactive_proxy_at_12_months",
        "outcome_window_end", "label_source", "dataset_role",
        "documented_status_event_in_next_12_months", "documented_status_event",
        "documented_status_source",
    ]
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(examples)
    print(f"Wrote {len(examples)} estimated labeled rows to {OUTPUT_PATH}")
    print(
        "Documented-status labels: "
        f"{documented_label_count} eligible rows across {len(documented_packages)} packages, "
        f"including {documented_positive_count} event-within-12-month rows."
    )
    print("Labels are research proxies based only on release and commit history, not confirmed maintainer abandonment.")


if __name__ == "__main__":
    main()
