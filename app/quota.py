"""Persistent daily quotas (UTC) with all-or-nothing reservation, and a lookup throttle."""

from __future__ import annotations

import math
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app import limits, visitors
from app.db import connect_db

CHECK = "check"
AI = "ai"
LABELS = {CHECK: "live checks", AI: "AI investigations"}
KEEP_DAYS = 7

_lookups: dict[str, deque[float]] = {}
_lookup_lock = threading.Lock()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def reset_time(now: datetime) -> datetime:
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


class QuotaExceeded(HTTPException):
    def __init__(self, detail: str, limit: int, reset_at: datetime, retry_after: float) -> None:
        super().__init__(status_code=429, detail=detail, headers={"Retry-After": str(max(1, math.ceil(retry_after)))})
        self.limit = limit
        self.reset_at = reset_at.isoformat()


def _buckets(action: str, who: visitors.Principal, day: str) -> list[tuple[str, str, int]]:
    """(scope, subject, limit): every one of these must have room."""
    if who.is_owner:
        buckets = [("owner", "", limits.OWNER_DAILY[action])]
    else:
        buckets = [
            ("visitor", visitors.keyed_hash("visitor", who.visitor_id), limits.VISITOR_DAILY[action]),
            ("ip", visitors.keyed_hash("ip", f"{day}:{who.ip}"), limits.IP_DAILY[action]),
            ("public", "", limits.PUBLIC_DAILY[action]),
        ]
    if action == AI:
        buckets.append(("total", "", limits.TOTAL_AI_DAILY))
    return buckets


def _used(connection: sqlite3.Connection, day: str, action: str, scope: str, subject: str) -> int:
    row = connection.execute(
        "SELECT used FROM quota_usage WHERE day = ? AND action = ? AND scope = ? AND subject = ?",
        (day, action, scope, subject),
    ).fetchone()
    return row[0] if row else 0


def _refusal(action: str, scope: str, limit: int, now: datetime) -> QuotaExceeded:
    who = {
        "visitor": "You have used your",
        "owner": "The owner has used today's",
        "ip": "This network has used its",
        "public": "The public demo has used today's",
        "total": "The server has used today's",
    }[scope]
    reset = reset_time(now)
    return QuotaExceeded(
        f"{who} {limit} {LABELS[action]}. The limit resets at 00:00 UTC.",
        limit, reset, (reset - now).total_seconds(),
    )


def status(who: visitors.Principal, action: str) -> dict[str, int]:
    """Read only. `remaining` is the tightest of all the limits that apply."""
    now = utcnow()
    day = now.date().isoformat()
    buckets = _buckets(action, who, day)
    connection = connect_db()
    try:
        remaining = min(limit - _used(connection, day, action, scope, subject) for scope, subject, limit in buckets)
    finally:
        connection.close()
    return {"limit": buckets[0][2], "remaining": max(0, remaining)}


def ensure_available(who: visitors.Principal, action: str) -> None:
    """Cheap early refusal. `reserve` is what actually enforces the limit."""
    now = utcnow()
    day = now.date().isoformat()
    connection = connect_db()
    try:
        for scope, subject, limit in _buckets(action, who, day):
            if _used(connection, day, action, scope, subject) >= limit:
                raise _refusal(action, scope, limit, now)
    finally:
        connection.close()


def reserve(who: visitors.Principal, action: str) -> None:
    """Charge every applicable counter or none. There are no refunds."""
    now = utcnow()
    day = now.date().isoformat()
    connection = connect_db()
    connection.isolation_level = None  # manage the transaction by hand
    try:
        # IMMEDIATE takes the write lock before reading, so two requests cannot both see the last slot.
        connection.execute("BEGIN IMMEDIATE")
        buckets = _buckets(action, who, day)
        for scope, subject, limit in buckets:
            if _used(connection, day, action, scope, subject) >= limit:
                raise _refusal(action, scope, limit, now)
        for scope, subject, _ in buckets:
            connection.execute(
                "INSERT INTO quota_usage(day, action, scope, subject, used) VALUES (?, ?, ?, ?, 1) "
                "ON CONFLICT(day, action, scope, subject) DO UPDATE SET used = used + 1",
                (day, action, scope, subject),
            )
        connection.execute(
            "DELETE FROM quota_usage WHERE day < ?", ((now - timedelta(days=KEEP_DAYS)).date().isoformat(),)
        )
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()


def reset_lookups() -> None:
    with _lookup_lock:
        _lookups.clear()


def throttle_lookup(who: visitors.Principal) -> None:
    """Limits free PyPI existence checks made before any quota is charged. In memory."""
    now = time.monotonic()
    with _lookup_lock:
        for key in [k for k, times in _lookups.items() if times[-1] <= now - limits.LOOKUP_WINDOW_SECONDS]:
            del _lookups[key]
        times = _lookups.setdefault(visitors.keyed_hash("lookup", who.ip), deque())
        while times and times[0] <= now - limits.LOOKUP_WINDOW_SECONDS:
            times.popleft()
        if len(times) >= limits.LOOKUPS_PER_WINDOW:
            wait = times[0] + limits.LOOKUP_WINDOW_SECONDS - now
            raise QuotaExceeded(
                "Too many package lookups. Try again in a few minutes.",
                limits.LOOKUPS_PER_WINDOW, utcnow() + timedelta(seconds=wait), wait,
            )
        times.append(now)
