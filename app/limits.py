"""Caps on stored data and on paid or rate-limited work."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException

from app.db import database

MAX_WATCHLIST = 200
MAX_MANIFEST_PACKAGES = 200
MAX_PROJECTS = 25
MAX_INVESTIGATIONS_PER_DAY = 20  # Groq's free tier allows 100 requests a day, up to 5 per investigation


def reserve_investigation() -> None:
    """Count an attempt before any external call. Persisted, so a restart does not reset it."""
    key = f"investigations:{datetime.now(timezone.utc).date().isoformat()}"
    with database() as connection:
        connection.execute("INSERT OR IGNORE INTO app_meta(key, value) VALUES (?, '0')", (key,))
        cursor = connection.execute(
            "UPDATE app_meta SET value = CAST(value AS INTEGER) + 1 WHERE key = ? AND CAST(value AS INTEGER) < ?",
            (key, MAX_INVESTIGATIONS_PER_DAY),
        )
        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=429,
                detail=f"Daily limit of {MAX_INVESTIGATIONS_PER_DAY} investigations reached. It resets at 00:00 UTC.",
            )
