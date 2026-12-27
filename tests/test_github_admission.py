"""Reservations: concurrency, release, the investigation budget, and how refusals surface."""

import io
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException

from app import agent, db, external, github, limits, main, scheduler
from tests.auth_helpers import sign_in
from tests.test_public_demo import AI, CHECK, another, exhausted, usage, visitor, world  # noqa: F401

SEARCH = "https://api.github.com/search/issues?q="
CORE = "https://api.github.com/repos/a/b"
NEEDS = {"core": 3, "search": 3}


def set_budget(resource, remaining, reset_in=1800, limit=30):
    import time

    github.coordinator.observe(resource, {
        "x-ratelimit-remaining": str(remaining), "x-ratelimit-reset": str(time.time() + reset_in),
        "x-ratelimit-limit": str(limit),
    })


class Response(io.BytesIO):
    def __init__(self, body=b"{}", headers=None):
        super().__init__(body)
        self.headers = headers or {}


@pytest.fixture
def network(monkeypatch):
    sent = []

    def urlopen(request, **_):
        sent.append(request.full_url)
        return Response()

    monkeypatch.setattr(external.urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    return sent


def race(count, operation):
    barrier = threading.Barrier(count)

    def attempt(n):
        barrier.wait()
        return operation(n)

    with ThreadPoolExecutor(count) as pool:
        return list(pool.map(attempt, range(count)))


def test_concurrent_admissions_cannot_claim_the_same_capacity(network):
    set_budget("search", 7)
    hold = threading.Event()
    admitted, refused = [], []

    def operation(n):
        try:
            with github.coordinator.admission(NEEDS):
                admitted.append(n)
                hold.wait(5)
        except github.GitHubRateLimited as exc:
            refused.append(exc.detail)
        if len(admitted) + len(refused) >= 10:
            hold.set()

    threads = [threading.Thread(target=operation, args=(n,)) for n in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert len(admitted) == 2 and len(refused) == 8  # 7 searches hold two operations of 3
    assert all("taken by other checks" in detail for detail in refused)
    assert github.coordinator.reserved("search") == 0 and network == []


def test_admission_works_before_any_headers_have_been_seen(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)  # 10 searches a minute

    release, outcomes = threading.Event(), []

    def operation():
        try:
            with github.coordinator.admission(NEEDS):
                outcomes.append(1)
                release.wait(5)
        except github.GitHubRateLimited:
            outcomes.append(0)

    threads = [threading.Thread(target=operation) for _ in range(12)]
    for thread in threads:
        thread.start()
    for _ in range(500):
        if len(outcomes) == 12:
            break
        release.wait(0.01)
    assert len(outcomes) == 12 and sum(outcomes) == 3
    assert github.coordinator.reserved("search") == 9
    release.set()
    for thread in threads:
        thread.join(5)
    assert github.coordinator.reserved("search") == 0


def test_requests_spend_the_reservation_and_the_rest_is_released(network):
    set_budget("search", 10)
    with github.coordinator.admission(NEEDS) as ticket:
        external.fetch_json(SEARCH + "1")
        assert ticket["search"] == 2 and github.coordinator.reserved("search") == 2
        assert github.coordinator.delay_for("search", 10) > 0
    assert github.coordinator.reserved("search") == github.coordinator.reserved("core") == 0
    assert github.coordinator.delay_for("search", 9) == 0  # only the one sent was used up


@pytest.mark.parametrize("error", [RuntimeError, HTTPException, KeyboardInterrupt])
def test_reservation_is_released_however_the_operation_ends(network, error):
    with pytest.raises(error):
        with github.coordinator.admission(NEEDS):
            raise error(500) if error is HTTPException else error()
    assert github.coordinator.reserved("search") == github.coordinator.reserved("core") == 0


def test_others_cannot_use_reserved_requests_but_the_holder_can(network, monkeypatch):
    set_budget("search", 3)
    monkeypatch.setattr(github.coordinator, "sleep", lambda s: None)
    admitted, release = threading.Event(), threading.Event()
    used = []

    def holder():
        with github.coordinator.admission(NEEDS):
            admitted.set()
            release.wait(5)
            for n in range(3):
                external.fetch_json(SEARCH + str(n))
                used.append(n)

    thread = threading.Thread(target=holder)
    thread.start()
    assert admitted.wait(5)
    with pytest.raises(github.GitHubRateLimited):
        external.fetch_json(SEARCH + "intruder")
    release.set()
    thread.join(5)
    assert used == [0, 1, 2] and len(network) == 3


def test_response_headers_stay_authoritative(network):
    set_budget("search", 30)
    with github.coordinator.admission(NEEDS):
        set_budget("search", 0)  # GitHub says someone else used it all
        with pytest.raises(github.GitHubRateLimited):
            external.fetch_json(SEARCH + "1")
    assert network == []


@pytest.mark.parametrize(("path", "resource", "room"), [(CHECK, "search", 3), (AI, "core", 20)])
def test_two_requests_for_the_last_capacity_charge_only_one(world, monkeypatch, path, resource, room):
    first = visitor(monkeypatch)
    second = another("203.0.113.2")
    set_budget(resource, room, limit=5000 if resource == "core" else 30)
    inside, release = threading.Event(), threading.Event()
    real = world.fetch

    def fetch(url):
        if "pypi.org" not in url:
            inside.set()
            release.wait(5)
        return real(url)

    monkeypatch.setattr(main, "fetch_json", fetch)
    monkeypatch.setattr(main, "fetch_github_discussions", lambda repo: (inside.set(), release.wait(5), [])[-1])
    if path == AI:  # the investigation lock already serializes these; a check competes instead
        path_b = CHECK
        set_budget("search", 30)
        set_budget("core", 22, limit=5000)
    else:
        path_b = path
    result = {}
    thread = threading.Thread(target=lambda: result.update(first=first.post(path).status_code))
    thread.start()
    assert inside.wait(5)
    try:
        reply = second.post(path_b)
    finally:
        release.set()
        thread.join(10)
    assert reply.status_code == 503 and reply.json()["code"] == "github_rate_limited"
    assert result["first"] == 200
    assert usage("check", "public") + usage("ai", "public") == 1
    assert github.coordinator.reserved(resource) == 0


def test_quota_refusal_releases_the_reservation(world, monkeypatch):
    client = sign_in(visitor(monkeypatch))
    monkeypatch.setitem(limits.OWNER_DAILY, "check", 0)
    assert client.post(CHECK).status_code == 429
    assert github.coordinator.reserved("search") == 0


def test_refusal_body_is_machine_readable(world, monkeypatch):
    client = visitor(monkeypatch)
    exhausted()
    body = client.post(CHECK).json()
    assert body["code"] == "github_rate_limited" and body["retry_after"] > 1700


# --- the investigation budget --------------------------------------------------


def greedy_model(tool_call):
    """Asks for four of the most expensive tool on every round, then answers."""
    calls = {"n": 0}

    def chat(messages, tools):
        if not tools:
            return {"content": json.dumps({"findings": []})}
        requests = []
        for _ in range(4):
            calls["n"] += 1
            name, arguments = tool_call(calls["n"])
            requests.append({"id": f"c{calls['n']}", "type": "function",
                             "function": {"name": name, "arguments": json.dumps(arguments)}})
        # Every earlier request must have been answered, or the provider rejects the history.
        asked = [c["id"] for m in messages for c in m.get("tool_calls", [])]
        answered = [m["tool_call_id"] for m in messages if m["role"] == "tool"]
        assert asked == answered
        return {"tool_calls": requests}

    return chat


def fake_github(url):
    """The largest responses the code paths can ask for."""
    if "/search/issues" in url:
        return {"items": [], "total_count": 0}
    if "?state=all" in url:
        return [{"number": n, "title": f"t{n}", "body": "see #999", "comments": 5, "html_url": "u"} for n in range(1, 13)]
    if "/comments" in url or "/releases" in url or "/commits" in url:
        return []
    if "/issues/" in url:
        return {"title": "t", "body": "b", "comments": 5, "html_url": "u"}
    return {"archived": False}


@pytest.mark.parametrize("tool_call", [
    lambda n: ("read_issue_thread", {"issue_number": (n % 4) + 1}),
    lambda n: ("read_issue_thread", {"issue_number": n % 4 + 1}) if n > 1 else ("inspect_repository", {}),
    lambda n: ("search_issues", {"query": f"q{n}"}),
    lambda n: ("inspect_repository", {}),
])
def test_an_investigation_never_exceeds_its_reserved_budget(monkeypatch, tool_call):
    sent = []

    def fetch(url):
        sent.append(url)
        return fake_github(url)

    monkeypatch.setattr(external, "_fetch_github", fetch)
    monkeypatch.setattr(agent, "chat_completion", greedy_model(tool_call))
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    budget = main.GITHUB_NEEDS["ai"]
    with github.response_cache():
        seeds = external.fetch_github_discussions("a/b")
        assert len(sent) <= external.MAX_DISCUSSION_REQUESTS
        result = agent.run_discussion_agent("a/b", seeds, external.fetch_json)
        external.fetch_json(CORE)  # the archive confirmation
    searches = sum("/search/" in url for url in sent)
    assert searches <= budget["search"] and len(sent) - searches <= budget["core"]
    assert sum(t["ok"] for t in result["tool_trace"]) == agent.MAX_TOOL_CALLS
    assert len(result["tool_trace"]) == 12


def test_worst_case_discussion_fetch_is_exactly_the_documented_maximum(monkeypatch):
    sent = []
    monkeypatch.setattr(external, "_fetch_github", lambda url: sent.append(url) or fake_github(url))
    external.fetch_github_discussions("a/b")
    assert len(sent) == external.MAX_DISCUSSION_REQUESTS == 7


# --- errors stop the investigation ----------------------------------------------


@pytest.mark.parametrize("tool_name", ["inspect_repository", "search_issues"])
def test_rate_limit_in_a_tool_stops_before_another_model_call(monkeypatch, tool_name):
    model_calls = []

    def chat(messages, tools):
        model_calls.append(1)
        arguments = {"query": "x"} if tool_name == "search_issues" else {}
        return {"tool_calls": [{"id": "c", "function": {"name": tool_name, "arguments": json.dumps(arguments)}}]}

    def fetch(url):
        raise github.GitHubRateLimited(120)

    monkeypatch.setattr(agent, "chat_completion", chat)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    with pytest.raises(github.GitHubRateLimited):
        agent.run_discussion_agent("a/b", [], fetch)
    assert len(model_calls) == 1


def test_other_tool_errors_are_still_reported_to_the_model(monkeypatch):
    replies = iter([
        {"tool_calls": [{"id": "c", "function": {"name": "inspect_repository", "arguments": "{}"}}]},
        {"content": '{"findings": []}'},
    ])
    monkeypatch.setattr(agent, "chat_completion", lambda m, t: next(replies))
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    def fetch(url):
        raise HTTPException(status_code=502, detail="boom")

    assert agent.run_discussion_agent("a/b", [], fetch)["tool_trace"][0]["ok"] is False


def test_rate_limit_on_a_referenced_issue_is_not_swallowed(monkeypatch):
    def fetch(url):
        if url.endswith("/issues/999"):
            raise github.GitHubRateLimited(120)
        return fake_github(url)

    monkeypatch.setattr(external, "fetch_json", fetch)
    with pytest.raises(github.GitHubRateLimited):
        external.fetch_github_discussions("a/b")


# --- daily run reporting -------------------------------------------------------


def test_status_reports_failures_without_calling_the_run_successful(world, monkeypatch):
    def report(name):
        if name == "django":
            raise HTTPException(status_code=422, detail="private detail")

    scheduler.run_pass(report, threading.Event())
    client = visitor(monkeypatch)
    body = client.get("/api/status").json()
    assert body["daily_run"]["state"] == "completed_with_failures"
    assert body["daily_run"]["failed"] == 1 and body["daily_run"]["pending"] == 0
    assert body["last_daily_run"] is None and "private detail" not in json.dumps(body)


def test_a_later_manual_check_settles_a_failed_package(world):
    def report(name):
        if name == "django":
            raise HTTPException(status_code=422, detail="no repo")

    scheduler.run_pass(report, threading.Event())
    with db.database() as connection:
        connection.execute(
            "INSERT INTO snapshots(package_name, repository, score, level, signals_json, checked_at) "
            "VALUES ('Django', 'a/b', 1, 'x', '[]', '2999-01-01T00:00:00+00:00')")
        first = connection.execute("SELECT value FROM app_meta WHERE key='daily_run_summary'").fetchone()[0]
    assert json.loads(first)["state"] == "completed_with_failures"
    scheduler.run_pass(report, threading.Event())
    with db.database() as connection:
        rows = dict(connection.execute("SELECT key, value FROM app_meta").fetchall())
    assert json.loads(rows["daily_run_summary"])["state"] == "completed" and rows["last_daily_run"]
