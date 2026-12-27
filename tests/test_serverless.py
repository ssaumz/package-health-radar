"""Public access as it runs on Vercel: shared limits, no owner, and errors that can be told apart."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import db, limits, main, quota, shared_store, visitors
from app.errors import CodedError
from app.rate_limit import rate_limit_error
from tests.auth_helpers import ORIGIN, anonymous_client
from tests.test_public_demo import AI, CHECK, World, another, codes, visitor


class FakeStore:
    """The Redis commands the app sends. The Lua itself runs on the Redis server."""

    def __init__(self):
        self.data, self.commands, self.down = {}, [], False
        self.lock = threading.Lock()

    def command(self, *args):
        if self.down:
            raise shared_store.unavailable()
        with self.lock:
            self.commands.append(args[0])
            if args[0] == "MGET":
                return [self.data.get(key) for key in args[1:]]
            if args[0] == "SET":
                if args[1] in self.data:
                    return None
                self.data[args[1]] = args[2]
                return "OK"
            script, count = args[1], int(args[2])
            keys, argv = list(args[3:3 + count]), list(args[3 + count:])
            if script == quota.RESERVE_SCRIPT:
                for position, key in enumerate(keys):
                    if int(self.data.get(key, 0)) >= int(argv[position]):
                        return position + 1
                for key in keys:
                    self.data[key] = int(self.data.get(key, 0)) + 1
                return 0
            if script == quota.THROTTLE_SCRIPT:
                self.data[keys[0]] = int(self.data.get(keys[0], 0)) + 1
                return [self.data[keys[0]], int(argv[0])]
            assert script == quota.RELEASE_SCRIPT
            if self.data.get(keys[0]) == argv[0]:
                del self.data[keys[0]]
            return 1


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "instance.db"))
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    db.initialize_db()
    world = World()
    monkeypatch.setattr(main, "fetch_json", world.fetch)
    monkeypatch.setattr(main, "fetch_github_discussions", world.discussions)
    monkeypatch.setattr(main, "run_discussion_agent", world.agent)
    return world


@pytest.fixture
def store(monkeypatch):
    fake = FakeStore()
    monkeypatch.setattr(shared_store, "configured", lambda: True)
    monkeypatch.setattr(shared_store, "command", fake.command)
    return fake


def new_instance(tmp_path, monkeypatch, name):
    """A second function instance: its own empty disk, the same shared store."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / f"{name}.db"))
    db.initialize_db()


def test_a_visitor_checks_and_investigates_without_an_owner(world, store, monkeypatch):
    client = visitor(monkeypatch)
    session = client.get("/api/auth/session").json()
    assert session["demo"] is True and session["configured"] is False
    assert client.post(CHECK).status_code == 200
    result = client.post(AI).json()
    assert result["repository"] == "https://github.com/a/b"
    assert "model" in world.calls


def test_limits_hold_across_instances(world, store, tmp_path, monkeypatch):
    client = visitor(monkeypatch)
    assert codes(client, AI, 2) == [200, 200]
    new_instance(tmp_path, monkeypatch, "second")
    reply = client.post(AI)
    body = reply.json()
    assert reply.status_code == 429 and body["code"] == "app_quota"
    assert body["reset_at"].endswith("00:00:00+00:00") and int(reply.headers["retry-after"]) > 0


def test_clearing_the_cookie_does_not_reset_the_network_limit(world, store, monkeypatch):
    visitor(monkeypatch).post(AI)
    statuses = [another().post(AI).status_code for _ in range(4)]
    assert statuses.count(200) == limits.IP_DAILY["ai"] - 1 and statuses[-1] == 429


def test_simultaneous_requests_cannot_overspend(world, store, monkeypatch):
    client = visitor(monkeypatch)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: client.post(CHECK).status_code, range(8)))
    assert results.count(200) <= limits.VISITOR_DAILY["check"]


def test_one_investigation_at_a_time_across_instances(world, store, monkeypatch):
    client = visitor(monkeypatch)
    store.data["radar:lock:ai"] = "another-instance"
    reply = client.post(AI)
    assert reply.status_code == 503 and reply.json()["code"] == "investigation_busy"
    assert not world.calls  # nothing external, and nothing charged
    del store.data["radar:lock:ai"]
    assert client.post(AI).status_code == 200
    assert "radar:lock:ai" not in store.data  # released for the next one


def test_the_lock_is_released_when_an_investigation_fails(world, store, monkeypatch):
    client = visitor(monkeypatch)
    world.fail_after_pypi = True
    assert client.post(AI).status_code == 502
    assert "radar:lock:ai" not in store.data


def test_without_a_shared_store_nothing_public_runs(world, monkeypatch):
    anonymous_client(monkeypatch)
    monkeypatch.setenv("VISITOR_SECRET", "s" * 40)
    client = TestClient(main.app, base_url=ORIGIN)
    session = client.get("/api/auth/session").json()
    assert session["demo"] is False and session["quota"] is None and session["csrf_token"] is None
    for path in (CHECK, AI):
        assert client.post(path, headers={"Origin": ORIGIN}).status_code >= 400
    assert not world.calls


def test_a_store_outage_pauses_public_requests(world, store, monkeypatch):
    client = visitor(monkeypatch)
    store.down = True
    reply = client.post(AI)
    assert reply.status_code == 503 and reply.json()["code"] == "quota_store_unavailable"
    assert not world.calls


def test_owner_access_is_off_and_owner_routes_stay_closed(world, store, monkeypatch):
    client = visitor(monkeypatch)
    assert client.post("/api/auth/login", json={"password": "test-owner-password"}).status_code != 200
    for method, path in (("post", "/api/tracked/x"), ("delete", "/api/tracked/x"),
                         ("post", "/api/import-manifest"), ("delete", "/api/projects/x")):
        assert getattr(client, method)(path).status_code in (401, 403, 503)


def test_a_serverless_instance_starts_with_no_watchlist(world, store, monkeypatch):
    assert visitor(monkeypatch).get("/api/tracked").json()["packages"] == []


def test_csrf_is_still_required(world, store, monkeypatch):
    client = visitor(monkeypatch)
    del client.headers["X-CSRF-Token"]
    assert client.post(AI).status_code == 403
    assert not world.calls


@pytest.mark.parametrize(("error", "status", "code"), [
    (rate_limit_error("groq", 3600, daily=True), 503, "provider_rate_limited"),
    (CodedError(502, "provider_unavailable", "detail with SECRET-ORG-ID", "The AI provider is unavailable."), 502, "provider_unavailable"),
    (CodedError(504, "investigation_timeout", "The investigation took too long."), 504, "investigation_timeout"),
])
def test_provider_failures_are_told_apart_and_stay_private(world, store, monkeypatch, error, status, code):
    def fail(*_):
        raise error

    monkeypatch.setattr(main, "run_discussion_agent", fail)
    reply = visitor(monkeypatch).post(AI)
    assert reply.status_code == status and reply.json()["code"] == code
    assert "SECRET-ORG-ID" not in reply.text and "test-key" not in reply.text


def test_no_reset_time_is_made_up():
    assert "Try again later" in rate_limit_error("groq", None).detail
    assert rate_limit_error("groq", None).retry_after is None


def test_an_unknown_package_is_reported_and_not_charged(world, store, monkeypatch):
    world.missing = True
    client = visitor(monkeypatch)
    reply = client.post(AI)
    assert reply.status_code == 404 and reply.json()["code"] == "invalid_package"
    assert client.get("/api/auth/session").json()["quota"]["ai"]["remaining"] == 2


def test_vercel_supplies_the_client_address(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    assert visitors.client_ip("198.51.100.7", "10.0.0.1") == "198.51.100.7"


def test_an_investigation_stops_before_the_host_would_cut_it_off(monkeypatch):
    from app import agent

    monkeypatch.setenv("INVESTIGATION_TIMEOUT_SECONDS", "-1")
    monkeypatch.setattr(agent, "chat_completion", lambda *a: pytest.fail("no model call after the deadline"))
    with pytest.raises(CodedError) as caught:
        agent.run_discussion_agent("a/b", [], lambda url: {})
    assert caught.value.code == "investigation_timeout"
