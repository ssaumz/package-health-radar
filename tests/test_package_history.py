from datetime import datetime, timezone

from scripts.collect_package_history import month_windows, open_database, read_cohort


def test_month_windows_use_complete_utc_months_and_exclude_current_month():
    windows = month_windows(3, datetime(2025, 3, 15, tzinfo=timezone.utc))

    assert [month_start for month_start, _, _ in windows] == [
        "2024-12-01", "2025-01-01", "2025-02-01"
    ]
    assert windows[0][1].isoformat() == "2024-12-01T00:00:00+00:00"
    assert windows[-1][2].isoformat() == "2025-02-28T23:59:59+00:00"


def test_history_database_is_resumable_and_leaves_maintainer_response_unknown(tmp_path):
    path = tmp_path / "history.sqlite3"
    connection = open_database(path)
    connection.execute(
        "INSERT INTO packages VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("demo", "owner/demo", 1, 500, "2025-01", "complete", None, "2025-02-01T00:00:00Z"),
    )
    connection.execute(
        "INSERT INTO monthly_activity (package_name, month_start, commit_count, release_count, retrieved_at) VALUES (?, ?, ?, ?, ?)",
        ("demo", "2025-01-01", 3, 1, "2025-02-01T00:00:00Z"),
    )
    connection.commit()
    connection.close()

    reopened = open_database(path)
    row = reopened.execute(
        "SELECT commit_count, release_count, maintainer_response_count, response_history_complete FROM monthly_activity"
    ).fetchone()
    assert row == (3, 1, None, 0)
    reopened.close()


def test_read_cohort_sorts_by_rank_and_applies_limit(tmp_path):
    path = tmp_path / "cohort.csv"
    path.write_text(
        "rank,package_name,monthly_download_count,cohort_as_of,source_url\n"
        "2,second,200,2025-01,url\n1,first,100,2025-01,url\n",
        encoding="utf-8",
    )

    rows = read_cohort(path, 1)

    assert [row["package_name"] for row in rows] == ["first"]
