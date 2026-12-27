"""Persistent daily quotas (UTC) with all-or-nothing reservation, and a lookup throttle."""

from __future__ import annotations

import math
import secrets
import sqlite3
import threading
import time
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app import config, limits, shared_store, visitors
from app.db import connect_db
from app.errors import CodedError

CHECK = "check"
AI = "ai"
LABELS = {CHECK: "live checks", AI: "AI investigations"}
KEEP_DAYS = 7
KEY_SECONDS = 2 * 24 * 60 * 60  # a shared counter outlives its UTC day, then disappears
LOCK_SECONDS = 320  # longer than a function may run, so a crashed instance cannot hold it for good

# Check every counter, then charge every counter, as one step on the Redis server.
# Returns 0 when charged, or the position of the first counter that is full.
RESERVE_SCRIPT = """
for i, key in ipairs(KEYS) do
  if tonumber(redis.call('GET', key) or '0') >= tonumber(ARGV[i]) then return i end
end
for _, key in ipairs(KEYS) do
  redis.call('INCR', key)
  redis.call('EXPIRE', key, ARGV[#ARGV])
end
return 0
"""
THROTTLE_SCRIPT = """
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {n, redis.call('TTL', KEYS[1])}
"""
RELEASE_SCRIPT = "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end return 0"


def shared() -> bool:
    return shared_store.configured()


def enforceable() -> bool:
    """Whether limits would hold. Serverless instances need the shared store."""
    return shared() or not config.serverless()


def _key(day: str, action: str, scope: str, subject: str) -> str:
    return f"radar:quota:{day}:{action}:{scope}:{subject}"


def _counts(day: str, action: str, buckets: list[tuple[str, str, int]]) -> list[int]:
    if not enforceable():
        raise shared_store.unavailable()
    if shared():
        values = shared_store.command("MGET", *[_key(day, action, scope, subject) for scope, subject, _ in buckets])
        return [int(value or 0) for value in values]
    connection = connect_db()
    try:
        return [_used(connection, day, action, scope, subject) for scope, subject, _ in buckets]
    finally:
        connection.close()


@contextmanager
def investigation_slot():
    """One AI investigation at a time across all instances. Locally the in-process lock does this."""
    if not shared():
        yield
        return
    token = secrets.token_hex(16)
    if shared_store.command("SET", "radar:lock:ai", token, "NX", "EX", LOCK_SECONDS) != "OK":
        raise CodedError(503, "investigation_busy", "Another AI investigation is already running. Wait for it to finish, then try again.")
    try:
        yield
    finally:
        try:
            shared_store.command("EVAL", RELEASE_SCRIPT, 1, "radar:lock:ai", token)
        except CodedError:
            pass  # it expires by itself

_lookups: dict[str, deque[float]] = {}
_lookup_lock = threading.Lock()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def reset_time(now: datetime) -> datetime:
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


class QuotaExceeded(HTTPException):
    def __init__(self, detail: str, limit: int, reset_at: datetime, retry_after: float) -> None:
        self.code = "app_quota"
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
    day = utcnow().date().isoformat()
    buckets = _buckets(action, who, day)
    remaining = min(limit - used for (_, _, limit), used in zip(buckets, _counts(day, action, buckets)))
    return {"limit": buckets[0][2], "remaining": max(0, remaining)}


def ensure_available(who: visitors.Principal, action: str) -> None:
    """Cheap early refusal. `reserve` is what actually enforces the limit."""
    now = utcnow()
    day = now.date().isoformat()
    buckets = _buckets(action, who, day)
    for (scope, _, limit), used in zip(buckets, _counts(day, action, buckets)):
        if used >= limit:
            raise _refusal(action, scope, limit, now)


def reserve(who: visitors.Principal, action: str) -> None:
    """Charge every applicable counter or none. There are no refunds."""
    now = utcnow()
    day = now.date().isoformat()
    buckets = _buckets(action, who, day)
    if not enforceable():
        raise shared_store.unavailable()
    if shared():
        keys = [_key(day, action, scope, subject) for scope, subject, _ in buckets]
        full = shared_store.command("EVAL", RESERVE_SCRIPT, len(keys), *keys, *[limit for _, _, limit in buckets], KEY_SECONDS)
        if full:
            scope, _, limit = buckets[int(full) - 1]
            raise _refusal(action, scope, limit, now)
        return
    connection = connect_db()
    connection.isolation_level = None  # manage the transaction by hand
    try:
        # IMMEDIATE takes the write lock before reading, so two requests cannot both see the last slot.
        connection.execute("BEGIN IMMEDIATE")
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


def _too_many_lookups(wait: float) -> QuotaExceeded:
    return QuotaExceeded(
        "Too many package lookups. Try again in a few minutes.",
        limits.LOOKUPS_PER_WINDOW, utcnow() + timedelta(seconds=wait), wait,
    )


def reset_lookups() -> None:
    with _lookup_lock:
        _lookups.clear()


def throttle_lookup(who: visitors.Principal) -> None:
    """Limits free PyPI existence checks made before any quota is charged."""
    if shared():
        key = f"radar:lookup:{visitors.keyed_hash('lookup', who.ip)}"
        count, ttl = shared_store.command("EVAL", THROTTLE_SCRIPT, 1, key, limits.LOOKUP_WINDOW_SECONDS)
        if int(count) > limits.LOOKUPS_PER_WINDOW:
            raise _too_many_lookups(max(1, int(ttl)))
        return
    now = time.monotonic()
    with _lookup_lock:
        for key in [k for k, times in _lookups.items() if times[-1] <= now - limits.LOOKUP_WINDOW_SECONDS]:
            del _lookups[key]
        times = _lookups.setdefault(visitors.keyed_hash("lookup", who.ip), deque())
        while times and times[0] <= now - limits.LOOKUP_WINDOW_SECONDS:
            times.popleft()
        if len(times) >= limits.LOOKUPS_PER_WINDOW:
            wait = times[0] + limits.LOOKUP_WINDOW_SECONDS - now
            raise _too_many_lookups(wait)
        times.append(now)
