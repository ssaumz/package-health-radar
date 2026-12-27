"""Daily background checks of the watchlist, with persisted per-package progress.

A cycle starts at most once every 24 hours and ends in one of two states:
"completed" (every package checked successfully) or "completed_with_failures" (every
package processed, some failed for good). `last_daily_run` is written only for the
first. One process is assumed.
"""

from __future__ import annotations

import json
import logging
import random
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import HTTPException

from app import github
from app.db import database
from app.manifests import normalize_distribution_name

logger = logging.getLogger("uvicorn.error")

CYCLE_SECONDS = 24 * 60 * 60
MAX_ATTEMPTS = 3
RETRY_DELAYS = (15 * 60, 60 * 60)
PERMANENT_STATUSES = {400, 404, 422}  # retrying would give the same answer
FAILURES_BEFORE_PAUSE = 5  # several in a row points at an outage, not at the packages
OUTAGE_PAUSE = 15 * 60
MAX_IDLE = 60 * 60
STOP_TIMEOUT = 15

_run_lock = threading.Lock()


def _meta(connection, key: str) -> str | None:
    row = connection.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def _set_meta(connection, key: str, value: str) -> None:
    connection.execute("INSERT OR REPLACE INTO app_meta(key, value) VALUES (?, ?)", (key, value))


def _iso(moment: float) -> str:
    return datetime.fromtimestamp(moment, timezone.utc).isoformat()


def _cycle_start(now: float) -> float:
    """Return the current cycle's start, beginning a new cycle if 24 hours have passed."""
    with database() as connection:
        stored = _meta(connection, "daily_cycle_started")
        if stored and now - datetime.fromisoformat(stored).timestamp() < CYCLE_SECONDS:
            return datetime.fromisoformat(stored).timestamp()
        connection.execute("DELETE FROM scheduled_checks")
        connection.execute(
            "INSERT INTO scheduled_checks(package_name, status) SELECT package_name, 'pending' FROM tracked_packages"
        )
        connection.execute("DELETE FROM app_meta WHERE key = 'daily_cycle_completed'")
        _set_meta(connection, "daily_cycle_started", _iso(now))
    return now


def _rows(connection) -> list[Any]:
    """This cycle's packages that are still on the watchlist."""
    return connection.execute(
        "SELECT s.package_name, s.status, s.attempts, s.next_attempt FROM scheduled_checks s "
        "JOIN tracked_packages t ON t.package_name = s.package_name ORDER BY s.package_name"
    ).fetchall()


def _checked_since(start: float) -> set[str]:
    """Packages already saved this cycle, for example by the owner: no need to call again."""
    with database() as connection:
        rows = connection.execute(
            "SELECT DISTINCT package_name FROM snapshots WHERE checked_at >= ?", (_iso(start),)
        ).fetchall()
    return {normalize_distribution_name(row[0]) for row in rows}


def _record(package: str, status: str, attempts: int, next_attempt: float = 0, error: str | None = None) -> None:
    with database() as connection:
        connection.execute(
            "UPDATE scheduled_checks SET status = ?, attempts = ?, next_attempt = ?, last_error = ? "
            "WHERE package_name = ?",
            (status, attempts, next_attempt, error, package),
        )


def _summarize(start: float, now: float) -> None:
    with database() as connection:
        rows = _rows(connection)
        counts = {status: sum(r["status"] == status for r in rows) for status in ("ok", "pending", "failed")}
        if counts["pending"]:
            state = "in_progress"
        else:
            state = "completed_with_failures" if counts["failed"] else "completed"
        previous = json.loads(_meta(connection, "daily_run_summary") or "{}")
        finished = None
        if state != "in_progress":
            same = previous.get("started") == _iso(start) and previous.get("state") == state
            finished = previous["finished_at"] if same else _iso(now)
        summary = {"state": state, "started": _iso(start), "finished_at": finished, **counts}
        _set_meta(connection, "daily_run_summary", json.dumps(summary))
        if state == "completed" and not _meta(connection, "daily_cycle_completed"):
            _set_meta(connection, "daily_cycle_completed", "1")
            _set_meta(connection, "last_daily_run", _iso(now))


def run_pass(report_fn: Callable[[str], Any], stop: threading.Event, clock: Callable[[], float] = time.time) -> float:
    """Check whatever is due. Returns the seconds to wait before looking again."""
    if not _run_lock.acquire(blocking=False):
        return MAX_IDLE  # another pass is running; never overlap
    try:
        now = clock()
        start = _cycle_start(now)
        with database() as connection:
            rows = _rows(connection)
        done = _checked_since(start)
        for row in rows:  # a check saved since the cycle began settles it, even after a failure
            if row["status"] != "ok" and normalize_distribution_name(row["package_name"]) in done:
                _record(row["package_name"], "ok", row["attempts"])
        due = [
            r for r in rows
            if r["status"] == "pending" and r["next_attempt"] <= now
            and normalize_distribution_name(r["package_name"]) not in done
        ]
        failures_in_a_row = 0
        pause = None

        with github.background(stop):
            for row in due:
                if stop.is_set():
                    break
                package = row["package_name"]
                attempts = row["attempts"] + 1
                try:
                    report_fn(package)
                except github.Cancelled:
                    break
                except github.GitHubRateLimited as exc:
                    # Not the package's fault: keep its attempts and resume after the reset.
                    logger.warning("Scheduled checks paused: %s", exc.detail)
                    pause = min(exc.retry_after, MAX_IDLE)
                    break
                except Exception as exc:
                    reason = str(exc.detail if isinstance(exc, HTTPException) else exc)[:300]
                    permanent = isinstance(exc, HTTPException) and exc.status_code in PERMANENT_STATUSES
                    logger.warning("Scheduled check failed for %s (attempt %s): %s", package, attempts, reason)
                    if permanent or attempts >= MAX_ATTEMPTS:
                        _record(package, "failed", attempts, error=reason)
                    else:
                        delay = RETRY_DELAYS[min(attempts, len(RETRY_DELAYS)) - 1] * random.uniform(1.0, 1.25)
                        _record(package, "pending", attempts, clock() + delay, reason)
                    failures_in_a_row = 0 if permanent else failures_in_a_row + 1
                    if failures_in_a_row >= FAILURES_BEFORE_PAUSE:
                        pause = OUTAGE_PAUSE
                        break
                else:
                    _record(package, "ok", attempts)
                    failures_in_a_row = 0

        now = clock()
        _summarize(start, now)
        if pause is not None:
            return max(1.0, pause)
        with database() as connection:
            retries = [r["next_attempt"] - now for r in _rows(connection) if r["status"] == "pending"]
        next_cycle = start + CYCLE_SECONDS - now
        return max(1.0, min([next_cycle, MAX_IDLE, *retries]))
    finally:
        _run_lock.release()


class Scheduler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self, report_fn: Callable[[str], Any]) -> bool:
        """Start the background thread. Returns False if one is already running."""
        with self._lock:
            if self.running:
                return False
            self._stop = threading.Event()  # per thread, so a restart cannot revive an old one
            self._thread = threading.Thread(
                target=self._loop, args=(report_fn, self._stop), name="package-radar-daily-checks", daemon=True
            )
            self._thread.start()
            return True

    def stop(self, timeout: float = STOP_TIMEOUT) -> None:
        with self._lock:
            self._stop.set()
            if self._thread:
                self._thread.join(timeout)

    def _loop(self, report_fn: Callable[[str], Any], stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                wait = run_pass(report_fn, stop)
            except Exception:
                logger.exception("Scheduled package check failed")
                wait = OUTAGE_PAUSE
            stop.wait(wait)


scheduler = Scheduler()
