"""Caps on stored data and on paid or rate-limited work."""

from __future__ import annotations

import os

from app import config  # noqa: F401  (loads .env before the limits are read)


def _limit(name: str, default: int) -> int:
    try:
        return max(0, int(os.getenv(name, "").strip() or default))
    except ValueError:
        return default

MAX_WATCHLIST = 200
MAX_MANIFEST_PACKAGES = 200
MAX_PROJECTS = 25

# Daily quotas, reset at 00:00 UTC, for live package checks and AI investigations.
VISITOR_DAILY = {"check": _limit("VISITOR_DAILY_CHECK_LIMIT", 3), "ai": _limit("VISITOR_DAILY_AI_LIMIT", 2)}
IP_DAILY = {"check": _limit("IP_DAILY_CHECK_LIMIT", 6), "ai": _limit("IP_DAILY_AI_LIMIT", 3)}
PUBLIC_DAILY = {"check": _limit("PUBLIC_DAILY_CHECK_LIMIT", 30), "ai": _limit("PUBLIC_DAILY_AI_LIMIT", 8)}
OWNER_DAILY = {"check": 20, "ai": 2}
# Owner and visitors together. One investigation is up to 4 model calls of Groq's daily free allowance.
TOTAL_AI_DAILY = _limit("TOTAL_DAILY_AI_LIMIT", 10)

MAX_PUBLIC_CHECKS_AT_ONCE = 2  # GitHub allows 30 searches a minute and each check uses 3
LOOKUPS_PER_WINDOW = 20  # free PyPI existence checks per visitor IP
LOOKUP_WINDOW_SECONDS = 600
