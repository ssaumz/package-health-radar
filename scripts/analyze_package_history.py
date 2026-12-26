"""Run basic SQL coverage and activity summaries on the local history store."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from collect_package_history import DATABASE_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DATABASE_PATH)
    args = parser.parse_args()
    if not args.database.exists():
        raise SystemExit(f"History database not found: {args.database}. Run collect_package_history.py first.")
    with sqlite3.connect(args.database) as connection:
        packages = connection.execute("""
            SELECT collection_status, COUNT(*)
            FROM packages GROUP BY collection_status ORDER BY collection_status
        """).fetchall()
        coverage = connection.execute("""
            SELECT COUNT(*), COUNT(DISTINCT package_name), MIN(month_start), MAX(month_start),
                   SUM(CASE WHEN commit_count = 0 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN release_count = 0 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN response_history_complete = 1 THEN 1 ELSE 0 END)
            FROM monthly_activity
        """).fetchone()
        cohort_size = connection.execute("SELECT COUNT(*), COUNT(DISTINCT repository) FROM packages WHERE repository IS NOT NULL").fetchone()
        shared_repositories = connection.execute("""
            SELECT repository, GROUP_CONCAT(package_name, ', ')
            FROM packages WHERE repository IS NOT NULL
            GROUP BY repository HAVING COUNT(*) > 1 ORDER BY repository
        """).fetchall()
        by_package = connection.execute("""
            SELECT p.package_name, p.repository, p.collection_status,
                   COUNT(m.month_start), COALESCE(SUM(m.commit_count), 0),
                   COALESCE(SUM(m.release_count), 0)
            FROM packages p LEFT JOIN monthly_activity m ON m.package_name = p.package_name
            GROUP BY p.package_name, p.repository, p.collection_status, p.cohort_rank
            ORDER BY p.cohort_rank
        """).fetchall()

    print("Package collection status:")
    for status, count in packages:
        print(f"  {status}: {count}")
    print(f"Resolved package names: {cohort_size[0]} across {cohort_size[1]} distinct repositories")
    for repository, package_names in shared_repositories:
        print(f"  shared repository {repository}: {package_names}")
    print(f"Monthly rows: {coverage[0]} across {coverage[1]} packages ({coverage[2]} through {coverage[3]})")
    if coverage[0]:
        print(f"  zero-commit months: {coverage[4]} · zero-release months: {coverage[5]}")
        print(f"  months with complete maintainer-response history: {coverage[6]}")
    print("Per-package SQL summary (package, repository, status, months, commits, releases):")
    for row in by_package:
        print("  " + " | ".join("" if value is None else str(value) for value in row))
    print("No inactivity labels are computed because maintainer-response history is not collected yet.")


if __name__ == "__main__":
    main()
