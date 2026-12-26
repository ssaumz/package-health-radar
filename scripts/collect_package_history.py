"""Build a resumable SQLite store of monthly PyPI/GitHub activity for a cohort."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sqlite3
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import certifi
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=True)
COHORT_PATH = ROOT / "datasets" / "package-cohort-top-pypi.csv"
DATABASE_PATH = ROOT / "datasets" / "package-history.sqlite3"
COHORT_SOURCE = "https://hugovk.dev/top-pypi-packages/top-pypi-packages.min.json"
RESERVED_GITHUB_PATHS = {
    "sponsors", "orgs", "topics", "settings", "login", "features", "marketplace",
    "pricing", "about", "explore", "collections", "trending", "codespaces", "new",
}


class RateLimitExceeded(RuntimeError):
    """Stop the batch cleanly instead of burning the remaining requests."""


def month_windows(count: int, now: datetime | None = None) -> list[tuple[str, datetime, datetime]]:
    """Return complete UTC calendar months, ending with the previous month."""
    now = now or datetime.now(timezone.utc)
    current_index = now.year * 12 + now.month - 1
    windows = []
    for offset in range(count, 0, -1):
        index = current_index - offset
        year, month_zero = divmod(index, 12)
        month = month_zero + 1
        next_year, next_month_zero = divmod(index + 1, 12)
        start = datetime(year, month, 1, tzinfo=timezone.utc)
        end = datetime(next_year, next_month_zero + 1, 1, tzinfo=timezone.utc) - timedelta(seconds=1)
        windows.append((start.date().isoformat(), start, end))
    return windows


def open_database(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=30)
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS packages (
            package_name TEXT PRIMARY KEY COLLATE NOCASE,
            repository TEXT,
            cohort_rank INTEGER NOT NULL,
            monthly_download_count INTEGER NOT NULL,
            cohort_as_of TEXT NOT NULL,
            collection_status TEXT NOT NULL,
            collection_error TEXT,
            metadata_checked_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS monthly_activity (
            package_name TEXT NOT NULL COLLATE NOCASE,
            month_start TEXT NOT NULL,
            commit_count INTEGER NOT NULL,
            release_count INTEGER NOT NULL,
            maintainer_response_count INTEGER,
            response_history_complete INTEGER NOT NULL DEFAULT 0,
            retrieved_at TEXT NOT NULL,
            PRIMARY KEY (package_name, month_start),
            FOREIGN KEY (package_name) REFERENCES packages(package_name)
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS monthly_activity_month ON monthly_activity(month_start)")
    connection.commit()
    return connection


def request_json(url: str, *, github: bool = False) -> tuple[Any, str]:
    headers = {"User-Agent": "PackageHealthRadar/0.1", "Accept": "application/vnd.github+json"}
    if github:
        token = os.getenv("GITHUB_TOKEN")
        if not token:
            raise RuntimeError("Set GITHUB_TOKEN in the project .env file before collecting GitHub history.")
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=25, context=ssl.create_default_context(cafile=certifi.where())) as response:
            return json.load(response), response.headers.get("Link", "")
    except urllib.error.HTTPError as exc:
        if exc.code == 403 and github:
            raise RateLimitExceeded("GitHub rate limit reached. Wait for reset, then rerun to resume.") from exc
        raise RuntimeError(f"Data source returned HTTP {exc.code} for {url.split('?')[0]}") from exc


def resolve_repository(package: str) -> str | None:
    encoded = urllib.parse.quote(package, safe="")
    payload, _ = request_json(f"https://pypi.org/pypi/{encoded}/json")
    info = payload.get("info", {})
    urls = [info.get("home_page") or "", *(info.get("project_urls") or {}).values()]
    for value in urls:
        match = re.search(r"github\.com/([^/\s]+)/([^/#?\s]+)", value, re.I)
        if match and match.group(1).lower() not in RESERVED_GITHUB_PATHS:
            return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    return None


def release_counts(package: str, windows: list[tuple[str, datetime, datetime]]) -> dict[str, int]:
    encoded = urllib.parse.quote(package, safe="")
    payload, _ = request_json(f"https://pypi.org/pypi/{encoded}/json")
    counts = {month_start: 0 for month_start, _, _ in windows}
    for files in payload.get("releases", {}).values():
        uploads = []
        for file_info in files:
            value = file_info.get("upload_time_iso_8601") or file_info.get("upload_time")
            if value:
                uploads.append(datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc))
        if not uploads:
            continue
        first_upload = min(uploads)
        for month_start, start, end in windows:
            if start <= first_upload <= end:
                counts[month_start] += 1
                break
    return counts


def monthly_commit_count(repository: str, start: datetime, end: datetime) -> int:
    query = urllib.parse.urlencode({
        "since": start.isoformat().replace("+00:00", "Z"),
        "until": end.isoformat().replace("+00:00", "Z"),
        "per_page": 1,
    })
    result, link = request_json(f"https://api.github.com/repos/{repository}/commits?{query}", github=True)
    if not result:
        return 0
    last_link = next((part for part in link.split(",") if 'rel="last"' in part), "")
    match = re.search(r"[?&]page=(\d+)", last_link)
    return int(match.group(1)) if match else 1


def read_cohort(path: Path, limit: int) -> list[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    rows.sort(key=lambda row: int(row["rank"]))
    return rows[:limit] if limit > 0 else rows


def collect_package(connection: sqlite3.Connection, package_row: dict[str, Any], windows: list[tuple[str, datetime, datetime]], pause: float) -> None:
    package = package_row["package_name"]
    print(f"Starting {package} (rank {package_row['rank']})…", flush=True)
    checked_at = datetime.now(timezone.utc).isoformat()
    try:
        repository = resolve_repository(package)
        if not repository:
            connection.execute("""
                INSERT OR REPLACE INTO packages VALUES (?, NULL, ?, ?, ?, 'no_repository', NULL, ?)
            """, (package, int(package_row["rank"]), int(package_row["monthly_download_count"]), package_row["cohort_as_of"], checked_at))
            connection.commit()
            print(f"{package}: skipped, PyPI has no GitHub repository link")
            return
        connection.execute("""
            INSERT INTO packages VALUES (?, ?, ?, ?, ?, 'collecting', NULL, ?)
            ON CONFLICT(package_name) DO UPDATE SET repository=excluded.repository,
              cohort_rank=excluded.cohort_rank, monthly_download_count=excluded.monthly_download_count,
              cohort_as_of=excluded.cohort_as_of, collection_status='collecting',
              collection_error=NULL, metadata_checked_at=excluded.metadata_checked_at
        """, (package, repository, int(package_row["rank"]), int(package_row["monthly_download_count"]), package_row["cohort_as_of"], checked_at))
        connection.commit()

        releases = release_counts(package, windows)
        time.sleep(pause)
        existing = {row[0] for row in connection.execute("SELECT month_start FROM monthly_activity WHERE package_name=?", (package,))}
        missing = [window for window in windows if window[0] not in existing]
        for month_start, start, end in missing:
            commits = monthly_commit_count(repository, start, end)
            connection.execute("""
                INSERT OR REPLACE INTO monthly_activity
                (package_name, month_start, commit_count, release_count,
                 maintainer_response_count, response_history_complete, retrieved_at)
                VALUES (?, ?, ?, ?, NULL, 0, ?)
            """, (package, month_start, commits, releases[month_start], datetime.now(timezone.utc).isoformat()))
            connection.commit()
            time.sleep(pause)
        connection.execute("UPDATE packages SET collection_status='complete', collection_error=NULL WHERE package_name=?", (package,))
        connection.commit()
        print(f"{package} ({repository}): {len(windows)} months stored; {len(missing)} commit windows fetched")
    except Exception as exc:
        connection.execute("""
            INSERT INTO packages VALUES (?, NULL, ?, ?, ?, 'error', ?, ?)
            ON CONFLICT(package_name) DO UPDATE SET collection_status='error',
              collection_error=excluded.collection_error, metadata_checked_at=excluded.metadata_checked_at
        """, (package, int(package_row["rank"]), int(package_row["monthly_download_count"]), package_row["cohort_as_of"], str(exc)[:500], checked_at))
        connection.commit()
        print(f"{package}: collection paused/failed ({exc}); rerun to resume")
        if isinstance(exc, RateLimitExceeded):
            raise SystemExit(str(exc)) from exc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=25, help="Number of top-ranked packages to process; use 250 for the full cohort.")
    parser.add_argument("--months", type=int, default=36, help="Number of complete recent calendar months to store (12–180).")
    parser.add_argument("--pause", type=float, default=0.15, help="Seconds between source requests.")
    parser.add_argument("--cohort", type=Path, default=COHORT_PATH)
    parser.add_argument("--database", type=Path, default=DATABASE_PATH)
    args = parser.parse_args()
    if not 12 <= args.months <= 180:
        parser.error("--months must be between 12 and 180")
    if args.limit < 0 or args.pause < 0:
        parser.error("--limit and --pause cannot be negative")
    if not os.getenv("GITHUB_TOKEN"):
        raise SystemExit("Set GITHUB_TOKEN in the project .env file before collecting history.")
    packages = read_cohort(args.cohort, args.limit)
    if not packages:
        raise SystemExit(f"No packages found in {args.cohort}")
    windows = month_windows(args.months)
    connection = open_database(args.database)
    try:
        for package_row in packages:
            collect_package(connection, package_row, windows, args.pause)
    finally:
        connection.close()
    print(f"SQLite history: {args.database}")
    print("Maintainer-response counts are intentionally unknown until that event history is collected; no inactivity labels are generated yet.")


if __name__ == "__main__":
    main()
