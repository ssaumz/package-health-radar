"""LLM rate-limit pacing: bounded waits, bounded retries, one investigation at a time.

State is per process. Several server processes (or the evaluation script running
beside the server) do not see each other's budget.
"""

from __future__ import annotations

import math
import re
import threading
import time
from contextlib import contextmanager
from typing import Any

from fastapi import HTTPException

from app.errors import CodedError

MAX_SINGLE_WAIT = 65.0  # a per-minute token window resets within 60 seconds
MAX_TOTAL_WAIT = 120.0  # most one investigation may spend sleeping
MAX_RETRIES = 2
OUTPUT_HEADROOM = 1300  # tokens kept free for the reply; live replies reached 1,296
CHARS_PER_TOKEN = 2.8  # measured near 2.9 for these requests; rounded down

_DURATION_PART = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)")
_UNIT_SECONDS = {"h": 3600.0, "m": 60.0, "s": 1.0, "ms": 0.001}


def parse_duration(value: str | None) -> float | None:
    """Read "12", "7.66s", "2m59.56s" or "1h12m0s" as seconds."""
    if not value:
        return None
    text = value.strip()
    try:
        seconds = float(text)
    except ValueError:
        parts = _DURATION_PART.findall(text)
        if not parts or "".join(number + unit for number, unit in parts) != text:
            return None
        return sum(float(number) * _UNIT_SECONDS[unit] for number, unit in parts)
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


def estimate_tokens(request_chars: int) -> int:
    return math.ceil(request_chars / CHARS_PER_TOKEN) + OUTPUT_HEADROOM


def _describe(seconds: float) -> str:
    if seconds < 90:
        return f"{math.ceil(seconds)} seconds"
    if seconds < 5400:
        return f"{math.ceil(seconds / 60)} minutes"
    return f"{math.ceil(seconds / 3600)} hours"


def rate_limit_error(provider: str, seconds: float | None, daily: bool = False) -> CodedError:
    """`seconds` is None when the provider gave no reset time; none is made up."""
    cause = "daily request limit is used up" if daily else "rate limit reached"
    when = f"Try again in about {_describe(seconds)}." if seconds is not None else "Try again later."
    return CodedError(
        503, "provider_rate_limited", f"{provider.title()} {cause}. {when}",
        public_detail=f"The shared {provider.title()} free-tier {cause}. {when}",
        retry_after=math.ceil(seconds) if seconds else None,
    )


class RateLimiter:
    def __init__(self, clock=time.monotonic, sleep=time.sleep) -> None:
        self.clock = clock
        self.sleep = sleep
        self._lock = threading.RLock()  # the API route and the agent both take it
        self._token_budgets: dict[str, tuple[int, float]] = {}  # key -> (remaining, reset_at)
        self._waited = 0.0

    @contextmanager
    def investigation(self):
        """Refuse a second investigation instead of letting it drain the same budget."""
        if not self._lock.acquire(blocking=False):
            raise CodedError(503, "investigation_busy", "Another AI investigation is already running. Wait for it to finish, then try again.")
        try:
            self._waited = 0.0
            yield
        finally:
            self._lock.release()

    def _wait(self, provider: str, seconds: float, daily: bool = False) -> None:
        padded = seconds + 0.5  # do not wake a moment before the window resets
        if padded > MAX_SINGLE_WAIT or self._waited + padded > MAX_TOTAL_WAIT:
            raise rate_limit_error(provider, seconds, daily)
        self._waited += padded
        self.sleep(padded)

    def before_request(self, provider: str, key: str, tokens: int) -> None:
        """Wait for the token window if the last response says this request will not fit."""
        budget = self._token_budgets.get(key)
        if not budget:
            return
        remaining, reset_at = budget
        delay = reset_at - self.clock()
        if delay > 0 and tokens > remaining:
            self._wait(provider, delay)
            self._token_budgets.pop(key, None)

    def observe(self, key: str, headers: Any) -> None:
        if headers is None:
            return
        reset = parse_duration(headers.get("x-ratelimit-reset-tokens"))
        try:
            remaining = int(headers.get("x-ratelimit-remaining-tokens"))
        except (TypeError, ValueError):
            return
        if reset is not None:
            self._token_budgets[key] = (remaining, self.clock() + reset)

    def backoff(self, provider: str, key: str, headers: Any, attempt: int) -> None:
        """Handle a 429: sleep before retry number `attempt + 1`, or raise."""
        headers = headers if headers is not None else {}
        daily = headers.get("x-ratelimit-remaining-requests") == "0"
        delay = parse_duration(headers.get("retry-after"))
        if delay is None:
            reset_header = "x-ratelimit-reset-requests" if daily else "x-ratelimit-reset-tokens"
            delay = parse_duration(headers.get(reset_header))
        known = delay
        if delay is None:
            delay = 10.0 * (attempt + 1)
        if attempt >= MAX_RETRIES:
            raise rate_limit_error(provider, None if known is None else max(known, 1.0), daily)
        self._wait(provider, delay, daily)
        self._token_budgets.pop(key, None)


limiter = RateLimiter()
