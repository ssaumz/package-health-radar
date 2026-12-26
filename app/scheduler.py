"""Background daily package snapshot scheduler."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import HTTPException

from app.db import database

SCHEDULE_STOP = threading.Event()


def daily_snapshot_loop(report_fn: Callable[[str], Any]) -> None:
    """Check tracked packages at most once per 24 hours while the server runs."""
    while not SCHEDULE_STOP.is_set():
        try:
            now = datetime.now(timezone.utc)
            with database() as connection:
                last_run = connection.execute(
                    "SELECT value FROM app_meta WHERE key = 'last_daily_run'"
                ).fetchone()
                if last_run:
                    previous = datetime.fromisoformat(last_run[0])
                    seconds_left = 24 * 60 * 60 - (now - previous).total_seconds()
                    if seconds_left > 0:
                        if SCHEDULE_STOP.wait(seconds_left):
                            break
                        continue
                connection.execute(
                    "INSERT OR REPLACE INTO app_meta(key, value) VALUES ('last_daily_run', ?)",
                    (now.isoformat(),),
                )
                packages = [
                    row[0]
                    for row in connection.execute(
                        "SELECT package_name FROM tracked_packages"
                    ).fetchall()
                ]
            for package in packages:
                if SCHEDULE_STOP.is_set():
                    break
                try:
                    report_fn(package)
                except Exception as exc:
                    reason = exc.detail if isinstance(exc, HTTPException) else str(exc)
                    print(f"Scheduled check failed for {package}: {reason}")
                time.sleep(1)
        except Exception as exc:
            print(f"Scheduled package check failed: {exc}")
        if SCHEDULE_STOP.wait(24 * 60 * 60):
            break
