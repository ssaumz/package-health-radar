import io
import json
import threading
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException

from app import external, github

CORE = "https://api.github.com/repos/a/b"
SEARCH = "https://api.github.com/search/issues?q=x"
NOW = 1_800_000_000.0


class Clock:
    def __init__(self):
        self.now = NOW
        self.sleeps = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(github, "coordinator", github.Coordinator(clock=lambda: fake.now, sleep=fake.sleep))
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    return fake


class Response(io.BytesIO):
    def __init__(self, body=None, headers=None):
        super().__init__(json.dumps({"ok": True} if body is None else body).encode())
        self.headers = headers or {}


def status(code, headers=None, message="nope"):
    return urllib.error.HTTPError("u", code, "err", headers or {}, io.BytesIO(message.encode()))


def budget(remaining, reset_in, limit=30, resource="search"):
    return {"x-ratelimit-remaining": str(remaining), "x-ratelimit-reset": str(NOW + reset_in),
            "x-ratelimit-limit": str(limit), "x-ratelimit-resource": resource}


def serve(monkeypatch, *outcomes):
    queue, sent = list(outcomes), []

    def urlopen(request, **_):
        sent.append(request)
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item() if callable(item) else item

    monkeypatch.setattr(external.urllib.request, "urlopen", urlopen)
    return sent


def test_no_delay_while_budget_remains(clock, monkeypatch):
    serve(monkeypatch, lambda: Response(headers=budget(20, 60)))
    for _ in range(5):
        external.fetch_json(SEARCH)
    assert clock.sleeps == []


def test_waits_for_reset_when_budget_is_spent(clock, monkeypatch):
    sent = serve(monkeypatch, Response(headers=budget(0, 5)), Response())
    external.fetch_json(SEARCH)
    external.fetch_json(SEARCH)
    assert clock.sleeps == [6.0] and len(sent) == 2


def test_long_reset_fails_fast_without_sending(clock, monkeypatch):
    sent = serve(monkeypatch, Response(headers=budget(0, 1800, resource="core")), Response())
    external.fetch_json(CORE)
    with pytest.raises(github.GitHubRateLimited) as error:
        external.fetch_json(CORE)
    assert error.value.status_code == 503 and error.value.headers["Retry-After"] == "1801"
    assert "31 minutes" in error.value.detail and len(sent) == 1 and clock.sleeps == []


def test_search_and_core_budgets_are_separate(clock, monkeypatch):
    serve(monkeypatch, Response(headers=budget(0, 900)), Response())
    external.fetch_json(SEARCH)
    external.fetch_json(CORE)
    assert clock.sleeps == []


@pytest.mark.parametrize("code", [403, 429])
def test_retry_after_is_honored(clock, monkeypatch, code):
    sent = serve(monkeypatch, status(code, {"retry-after": "4"}), Response())
    assert external.fetch_json(CORE) == {"ok": True}
    assert clock.sleeps == [4.0] and len(sent) == 2


def test_long_retry_after_is_not_retried_and_blocks_later_calls(clock, monkeypatch):
    sent = serve(monkeypatch, status(403, {"retry-after": "600"}), Response())
    with pytest.raises(github.GitHubRateLimited):
        external.fetch_json(CORE)
    with pytest.raises(github.GitHubRateLimited):
        external.fetch_json(SEARCH)  # a secondary limit applies to everything
    assert len(sent) == 1


def test_secondary_limit_without_headers_waits_a_minute_and_grows(clock, monkeypatch):
    refusal = lambda: status(403, message="You have exceeded a secondary rate limit")
    for expected in ("60 seconds", "2 minutes"):
        serve(monkeypatch, refusal())
        with pytest.raises(github.GitHubRateLimited) as error:
            external.fetch_json(CORE)
        assert expected in error.value.detail
        clock.now += 1000


def test_retries_are_exhausted_after_two(clock, monkeypatch):
    sent = serve(monkeypatch, *[status(429, {"retry-after": "1"}) for _ in range(5)])
    with pytest.raises(github.GitHubRateLimited):
        external.fetch_json(CORE)
    assert len(sent) == 3 and len(clock.sleeps) == 2


@pytest.mark.parametrize("failure", [status(502), status(503), urllib.error.URLError("down"), TimeoutError(),
                                     ConnectionResetError()])
def test_transient_failures_back_off_with_jitter_then_give_up(clock, monkeypatch, failure):
    sent = serve(monkeypatch, failure)
    with pytest.raises(HTTPException) as error:
        external.fetch_json(CORE)
    assert error.value.status_code == 502 and len(sent) == 3
    assert 0.5 <= clock.sleeps[0] <= 1.5 and 1.0 <= clock.sleeps[1] <= 3.0


def test_transient_failure_then_success(clock, monkeypatch):
    serve(monkeypatch, status(502), Response())
    assert external.fetch_json(CORE) == {"ok": True}


@pytest.mark.parametrize(("code", "expected"), [(403, 502), (404, 404), (401, 503), (422, 502), (409, 502)])
def test_other_errors_are_not_retried(clock, monkeypatch, code, expected):
    sent = serve(monkeypatch, status(code, budget(20, 60)))
    with pytest.raises(HTTPException) as error:
        external.fetch_json(CORE)
    assert error.value.status_code == expected and len(sent) == 1 and clock.sleeps == []
    assert not isinstance(error.value, github.GitHubRateLimited)


def test_token_goes_only_to_github_and_pypi_is_not_paced(clock, monkeypatch):
    sent = serve(monkeypatch, lambda: Response())
    external.fetch_json(CORE)
    external.fetch_json("https://pypi.org/pypi/api.github.com/json")
    assert sent[0].get_header("Authorization") == "Bearer test-token"
    assert sent[1].get_header("Authorization") is None
    serve(monkeypatch, status(429))
    with pytest.raises(HTTPException) as error:
        external.fetch_json("https://pypi.org/pypi/x/json")
    assert error.value.status_code == 502 and clock.sleeps == []


def test_identical_requests_are_reused_only_within_one_operation(clock, monkeypatch):
    sent = serve(monkeypatch, lambda: Response())
    with github.response_cache():
        external.fetch_json(CORE)
        external.fetch_json(CORE)
    external.fetch_json(CORE)
    assert len(sent) == 2


def test_admission_refuses_without_calling(clock, monkeypatch):
    sent = serve(monkeypatch, Response(headers=budget(2, 1800)))
    external.fetch_json(SEARCH)
    with pytest.raises(github.GitHubRateLimited):
        with github.coordinator.admission({"core": 3, "search": 3}):
            pass
    with github.coordinator.admission({"search": 2}):
        pass
    assert len(sent) == 1 and github.coordinator.reserved("core") == github.coordinator.reserved("search") == 0


def test_background_work_leaves_a_reserve_and_can_be_stopped(clock, monkeypatch):
    sent = serve(monkeypatch, Response(headers=budget(9, 40)), Response())
    external.fetch_json(SEARCH)
    stop = threading.Event()
    assert github.coordinator.delay_for("search") == 0  # people may use the last nine
    with github.background(stop):
        assert github.coordinator.delay_for("search") == 41
        stop.set()
        with pytest.raises(github.Cancelled):
            external.fetch_json(SEARCH)
    assert len(sent) == 1


def test_concurrent_callers_send_one_request_at_a_time(monkeypatch):
    active, peak, lock = [0], [0], threading.Lock()

    def slow():
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.01)
        with lock:
            active[0] -= 1
        return Response()

    serve(monkeypatch, slow)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(external.fetch_json, [CORE] * 16))
    assert peak[0] == 1


def test_concurrent_callers_cannot_overspend_the_budget(clock, monkeypatch):
    reply = lambda: Response(headers=budget(3, 1800))
    sent = serve(monkeypatch, reply)
    external.fetch_json(SEARCH)  # GitHub says three are left

    def attempt(_):
        try:
            external.fetch_json(SEARCH)
            return 1
        except github.GitHubRateLimited:
            return 0

    with ThreadPoolExecutor(10) as pool:
        succeeded = sum(pool.map(attempt, range(10)))
    assert succeeded == 3 and len(sent) == 4
