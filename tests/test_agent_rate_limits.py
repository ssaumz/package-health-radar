import io
import json
import threading
import urllib.error

import pytest
from fastapi import HTTPException

from app import agent, rate_limit

FINAL = {"content": json.dumps({"summary": "s", "recommendation": "no_clear_concern", "findings": []})}


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class Response(io.BytesIO):
    def __init__(self, headers=None):
        super().__init__(json.dumps({"choices": [{"message": FINAL}], "usage": {"prompt_tokens": 10}}).encode())
        self.headers = headers or {}


def too_many(headers):
    return urllib.error.HTTPError("u", 429, "Too Many Requests", headers, io.BytesIO(b"{}"))


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    limiter = rate_limit.RateLimiter(clock=fake.time, sleep=fake.sleep)
    monkeypatch.setattr(agent, "limiter", limiter)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    return fake


def serve(monkeypatch, *outcomes):
    """Queue urlopen outcomes and return the list of request bodies actually sent."""
    queue, sent = list(outcomes), []

    def urlopen(request, **_):
        sent.append(json.loads(request.data))
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(agent.urllib.request, "urlopen", urlopen)
    return sent


def call():
    return agent.chat_completion([{"role": "user", "content": "hi"}], agent.TOOLS)


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("12", 12), ("7.66s", 7.66), ("2m59.56s", 179.56), ("1h12m0s", 4320), ("120ms", 0.12), ("soon", None), ("", None), (None, None), ("-1", None), ("inf", None)],
)
def test_parse_duration(text, seconds):
    assert rate_limit.parse_duration(text) == pytest.approx(seconds)


def test_429_honors_retry_after_then_succeeds(clock, monkeypatch):
    sent = serve(monkeypatch, too_many({"retry-after": "4"}), Response())
    assert call() == FINAL
    assert len(sent) == 2
    assert clock.sleeps == [4.5]


def test_429_is_retried_at_most_twice(clock, monkeypatch):
    sent = serve(monkeypatch, *[too_many({"retry-after": "3"}) for _ in range(5)])
    with pytest.raises(HTTPException) as error:
        call()
    assert error.value.status_code == 503
    assert "about 3 seconds" in error.value.detail
    assert len(sent) == 3
    assert len(clock.sleeps) == 2


def test_long_retry_after_fails_at_once_with_the_wait(clock, monkeypatch):
    sent = serve(monkeypatch, too_many({"retry-after": "840", "x-ratelimit-remaining-requests": "0"}))
    with pytest.raises(HTTPException) as error:
        call()
    assert "daily request limit" in error.value.detail
    assert "14 minutes" in error.value.detail
    assert len(sent) == 1
    assert clock.sleeps == []


def test_429_without_retry_after_uses_token_reset(clock, monkeypatch):
    serve(monkeypatch, too_many({"x-ratelimit-reset-tokens": "7.5s"}), Response())
    call()
    assert clock.sleeps == [8.0]


def test_total_wait_per_investigation_is_capped(clock, monkeypatch):
    serve(monkeypatch, *[too_many({"retry-after": "55"}) for _ in range(6)])
    with agent.limiter.investigation():
        with pytest.raises(HTTPException):
            call()
    assert sum(clock.sleeps) <= rate_limit.MAX_TOTAL_WAIT


def test_waits_for_reset_before_a_request_that_will_not_fit(clock, monkeypatch):
    low = {"x-ratelimit-remaining-tokens": "100", "x-ratelimit-reset-tokens": "30s"}
    serve(monkeypatch, Response(low), Response())
    call()
    assert clock.sleeps == []
    call()
    assert clock.sleeps == [30.5]


def test_no_wait_when_the_budget_fits_or_has_reset(clock, monkeypatch):
    plenty = {"x-ratelimit-remaining-tokens": "7000", "x-ratelimit-reset-tokens": "30s"}
    low = {"x-ratelimit-remaining-tokens": "100", "x-ratelimit-reset-tokens": "30s"}
    serve(monkeypatch, Response(plenty), Response(low), Response())
    call()
    call()
    clock.now += 31
    call()
    assert clock.sleeps == []


def test_second_investigation_is_refused_without_calling_the_model(clock, monkeypatch):
    started, release, calls = threading.Event(), threading.Event(), []

    def slow(messages, tools):
        calls.append(1)
        started.set()
        release.wait(5)
        return FINAL

    monkeypatch.setattr(agent, "chat_completion", slow)
    first = threading.Thread(target=agent.run_discussion_agent, args=("a/b", [], lambda url: []))
    first.start()
    assert started.wait(5)
    try:
        with pytest.raises(HTTPException) as error:
            agent.run_discussion_agent("a/b", [], lambda url: [])
    finally:
        release.set()
        first.join(5)
    assert error.value.status_code == 503
    assert "already running" in error.value.detail
    assert len(calls) == 1
    assert agent.run_discussion_agent("a/b", [], lambda url: [])["recommendation"] == "no_clear_concern"


def test_lock_is_released_after_a_failed_investigation(clock, monkeypatch):
    serve(monkeypatch, too_many({"retry-after": "999"}), Response())
    with pytest.raises(HTTPException):
        agent.run_discussion_agent("a/b", [], lambda url: [])
    assert agent.run_discussion_agent("a/b", [], lambda url: [])["summary"] == "s"


def test_tool_calls_use_auto_and_the_toolless_call_requires_json(clock, monkeypatch):
    sent = serve(monkeypatch, Response(), Response())
    call()
    agent.chat_completion([{"role": "user", "content": "Return JSON"}], [])
    assert sent[0]["tool_choice"] == "auto" and "response_format" not in sent[0]
    assert "tools" not in sent[1] and "tool_choice" not in sent[1]
    assert sent[1]["response_format"] == {"type": "json_object"}
    assert "reasoning_effort" not in sent[0] | sent[1]
