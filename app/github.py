"""One coordinator for every GitHub API request made by this process.

Requests go out one at a time, as GitHub recommends. Nothing is delayed unless a
response says to: waits come from the rate-limit headers or from a failed request.
"""

from __future__ import annotations

import logging
import math
import os
import random
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable

from fastapi import HTTPException

logger = logging.getLogger("uvicorn.error")

MAX_RETRIES = 2
TRANSIENT_STATUSES = {500, 502, 503, 504}
BACKOFF_SECONDS = 1.0
MAX_INTERACTIVE_WAIT = 10.0  # longest a person's request may sleep
MAX_BACKGROUND_WAIT = 65.0  # the search window resets every minute
QUEUE_TIMEOUT = 30.0
SECONDARY_WAIT = 60.0  # GitHub: at least a minute when it gives no Retry-After
MAX_SECONDARY_WAIT = 900.0
# Requests background work leaves for people. Capped at half of a small (anonymous) limit.
BACKGROUND_RESERVE = {"search": 9, "core": 100}
# Assumed until GitHub's headers say otherwise: (anonymous, with token) and the window length.
DEFAULT_LIMITS = {"search": (10, 30, 60), "core": (60, 5000, 3600)}
BUSY_WAIT = 5.0  # capacity is held by operations in flight, not spent

_background: ContextVar[threading.Event | None] = ContextVar("github_background", default=None)
_cache: ContextVar[dict[str, Any] | None] = ContextVar("github_cache", default=None)
_ticket: ContextVar[dict[str, int] | None] = ContextVar("github_ticket", default=None)  # unused reserved requests


class GitHubRateLimited(HTTPException):
    def __init__(self, seconds: float, reason: str = "GitHub's rate limit is used up.") -> None:
        self.retry_after = max(1, math.ceil(seconds))
        wait = f"{self.retry_after} seconds" if self.retry_after < 90 else f"{math.ceil(seconds / 60)} minutes"
        super().__init__(
            status_code=503,
            detail=f"{reason} Try again in about {wait}.",
            headers={"Retry-After": str(self.retry_after)},
        )


BUSY = "GitHub capacity is taken by other checks."


class Cancelled(Exception):
    """The scheduler is stopping; abandon its wait."""


@contextmanager
def background(stop: threading.Event):
    """Mark the current thread's requests as scheduled work that may wait and can be stopped."""
    token = _background.set(stop)
    try:
        yield
    finally:
        _background.reset(token)


@contextmanager
def response_cache():
    """Reuse identical GETs within one operation only, so nothing goes stale."""
    token = _cache.set({})
    try:
        yield
    finally:
        _cache.reset(token)


def cache() -> dict[str, Any] | None:
    return _cache.get()


def resource_for(url: str) -> str:
    return "search" if "/search/" in url else "core"


def _number(headers: Any, name: str) -> float | None:
    try:
        value = float(headers.get(name))
    except (TypeError, ValueError, AttributeError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


class Coordinator:
    def __init__(self, clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> None:
        self.clock = clock
        self.sleep = sleep
        self._state = threading.Lock()
        self._turn = threading.Lock()  # held while a request is on the wire
        self.reset()

    def reset(self) -> None:
        with self._state:
            # resource -> [remaining, reset_at, limit, is_estimate]
            self._budgets: dict[str, list[float]] = {}
            self._reserved: dict[str, int] = {}  # promised to admitted operations, not yet sent
            self._blocked_until = 0.0
            self._secondary_hits = 0

    # -- budget --------------------------------------------------------------

    def _floor(self, resource: str, limit: float) -> float:
        if _background.get() is None:
            return 0
        return min(BACKGROUND_RESERVE.get(resource, 0), limit // 2)

    def _window(self, resource: str) -> tuple[float, float | None, float]:
        """(remaining, reset_at, limit). With no live window, a full one is assumed."""
        budget = self._budgets.get(resource)
        if budget and budget[1] > self.clock():
            return budget[0], budget[1], budget[2]
        anonymous, authenticated, _ = DEFAULT_LIMITS.get(resource, DEFAULT_LIMITS["core"])
        limit = budget[2] if budget else (authenticated if os.getenv("GITHUB_TOKEN") else anonymous)
        return limit, None, limit

    def _delay(self, resource: str, requests: int) -> float:
        """Call with the state lock held."""
        now = self.clock()
        delay = max(0.0, self._blocked_until - now)
        remaining, reset_at, limit = self._window(resource)
        # A ticket holder may use its own reservation; everyone else must leave it alone.
        ticket = _ticket.get() or {}
        others = self._reserved.get(resource, 0) - ticket.get(resource, 0)
        floor = self._floor(resource, limit)
        if remaining - others - requests < floor:
            if reset_at is not None and remaining - requests < floor:
                delay = max(delay, reset_at - now + 1)  # really spent
            else:
                delay = max(delay, BUSY_WAIT)  # only reserved
        return delay

    def delay_for(self, resource: str, requests: int = 1) -> float:
        """Seconds until `requests` calls can be made without using anyone else's reservation."""
        with self._state:
            return self._delay(resource, requests)

    def reserved(self, resource: str) -> int:
        with self._state:
            return self._reserved.get(resource, 0)

    @contextmanager
    def admission(self, needs: dict[str, int]):
        """Reserve an operation's request budget, or refuse it before it costs anything.

        Checking and reserving happen under one lock, so two operations cannot claim the
        same capacity. Each request sent inside the block spends one reserved unit; units
        left over are released on exit, however the block ends.
        """
        for attempt in range(2):
            with self._state:
                delays = {resource: self._delay(resource, count) for resource, count in needs.items()}
                delay = max(delays.values())
                if not delay:
                    for resource, count in needs.items():
                        self._reserved[resource] = self._reserved.get(resource, 0) + count
                    break
                spent = self._blocked_until > self.clock() or any(
                    self._window(resource)[0] < count for resource, count in needs.items()
                )
            if not spent:
                raise GitHubRateLimited(10, BUSY)
            if attempt or delay > MAX_INTERACTIVE_WAIT:
                raise GitHubRateLimited(delay)
            self.sleep(delay)  # the window resets within seconds; look again

        ticket = dict(needs)
        token = _ticket.set(ticket)
        try:
            yield ticket
        finally:
            _ticket.reset(token)
            with self._state:
                for resource, unused in ticket.items():
                    self._reserved[resource] = max(0, self._reserved.get(resource, 0) - unused)

    def observe(self, resource: str, headers: Any) -> None:
        remaining = _number(headers, "x-ratelimit-remaining")
        reset_at = _number(headers, "x-ratelimit-reset")
        if remaining is None or reset_at is None:
            return
        limit = _number(headers, "x-ratelimit-limit") or remaining
        resource = headers.get("x-ratelimit-resource") or resource
        with self._state:
            current = self._budgets.get(resource)
            if current and not current[3]:  # headers replace any estimate of ours outright
                if current[1] == reset_at:
                    remaining = min(remaining, current[0])
                elif current[1] > reset_at:
                    return  # an older response arriving late
            self._budgets[resource] = [remaining, reset_at, limit, False]

    def rate_limit_delay(self, status: int, headers: Any, message: str) -> float | None:
        """Seconds to wait if this response is a rate limit, otherwise None."""
        if status not in {403, 429}:
            return None
        retry_after = _number(headers, "retry-after")
        reset_at = _number(headers, "x-ratelimit-reset")
        exhausted = _number(headers, "x-ratelimit-remaining") == 0
        if retry_after is None and not exhausted and status == 403 and "rate limit" not in message.lower():
            return None  # an ordinary permission refusal
        if retry_after is not None:
            delay = retry_after
        elif exhausted and reset_at is not None:
            return max(1.0, reset_at - self.clock() + 1)  # observe() records this budget
        else:
            with self._state:
                delay = min(MAX_SECONDARY_WAIT, SECONDARY_WAIT * 2 ** self._secondary_hits)
                self._secondary_hits += 1
        with self._state:  # a secondary limit applies to every request
            self._blocked_until = max(self._blocked_until, self.clock() + delay)
        return delay

    # -- sending ---------------------------------------------------------------

    def _wait(self, seconds: float) -> None:
        stop = _background.get()
        if stop is None:
            if seconds > MAX_INTERACTIVE_WAIT:
                raise GitHubRateLimited(seconds)
            self.sleep(seconds)
        else:
            if seconds > MAX_BACKGROUND_WAIT:
                raise GitHubRateLimited(seconds)
            if stop.wait(seconds):
                raise Cancelled

    def backoff(self, attempt: int) -> None:
        self._wait(BACKOFF_SECONDS * 2 ** attempt * random.uniform(0.5, 1.5))

    @contextmanager
    def turn(self, resource: str):
        """Take the single request slot once the budget allows, and count the request against it.

        The check happens while holding the slot, so two callers cannot spend the same request.
        Waiting happens without it, so a paused scheduler does not hold up anyone else.
        """
        for _ in range(MAX_RETRIES + 1):
            if not self._turn.acquire(timeout=QUEUE_TIMEOUT):
                raise GitHubRateLimited(10, BUSY)
            with self._state:  # check and spend together
                delay = self._delay(resource, 1)
                if not delay:
                    self._spend(resource)
                    break
            self._turn.release()
            self._wait(delay)
        else:
            raise GitHubRateLimited(delay)
        try:
            yield
        finally:
            self._turn.release()

    def _spend(self, resource: str) -> None:
        """Count one request about to be sent. Call with the state lock held."""
        remaining, reset_at, limit = self._window(resource)
        if reset_at is None:  # keep count until the response headers arrive
            length = DEFAULT_LIMITS.get(resource, DEFAULT_LIMITS["core"])[2]
            self._budgets[resource] = [limit - 1, self.clock() + length, limit, True]
        else:
            self._budgets[resource][0] = max(0, remaining - 1)
        ticket = _ticket.get()
        if ticket and ticket.get(resource, 0) > 0:
            ticket[resource] -= 1
            self._reserved[resource] -= 1

    def succeeded(self) -> None:
        with self._state:
            self._secondary_hits = 0


coordinator = Coordinator()
