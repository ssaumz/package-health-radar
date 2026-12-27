"""Caps on stored data and on paid or rate-limited work."""

from __future__ import annotations

MAX_WATCHLIST = 200
MAX_MANIFEST_PACKAGES = 200
MAX_PROJECTS = 25

# Daily quotas, reset at 00:00 UTC, for live package checks and AI investigations.
VISITOR_DAILY = {"check": 3, "ai": 2}
IP_DAILY = {"check": 6, "ai": 3}
PUBLIC_DAILY = {"check": 30, "ai": 8}
OWNER_DAILY = {"check": 20, "ai": 2}
TOTAL_AI_DAILY = 10  # owner and visitors together; Groq's free tier allows 100 requests a day

MAX_PUBLIC_CHECKS_AT_ONCE = 2  # GitHub allows 30 searches a minute and each check uses 3
LOOKUPS_PER_WINDOW = 20  # free PyPI existence checks per visitor IP
LOOKUP_WINDOW_SECONDS = 600
