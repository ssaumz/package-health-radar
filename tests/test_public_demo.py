import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import auth, db, limits, main, quota, visitors
from tests.auth_helpers import ORIGIN, anonymous_client, sign_in

SECRET = "s" * 40
CHECK = "/api/package/demo/check"
AI = "/api/package/demo/discussions"


class World:
    """Records every external call; `fail_after_pypi` makes GitHub and the model fail."""

    def __init__(self):
        self.calls = []
        self.fail_after_pypi = False
        self.missing = False
        self.repository = "https://github.com/a/b"

    def fetch(self, url):
        self.calls.append(url)
        if "pypi.org" in url:
            if self.missing:
                raise HTTPException(status_code=404, detail="Package or repository was not found.")
            return {"info": {"name": "demo", "home_page": self.repository}}
        if self.fail_after_pypi:
            raise HTTPException(status_code=502, detail="upstream SECRET-ORG-ID broke")
        if "search/issues" in url:
            return {"total_count": 0}
        return [] if "?per_page" in url else {"open_issues_count": 0, "archived": False}

    def discussions(self, repo):
        self.calls.append(f"https://api.github.com/repos/{repo}/issues")
        return []

    def agent(self, repo, discussions, fetch_json):
        self.calls.append("model")
        if self.fail_after_pypi:
            raise HTTPException(status_code=502, detail="upstream SECRET-ORG-ID broke")
        return {"summary": "", "recommendation": "keep_watching", "findings": [], "discussions": [],
                "tool_trace": [], "provider_model": ("groq", "test")}

    @property
    def beyond_pypi(self):
        return [c for c in self.calls if "pypi.org" not in c]


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "radar.db"))
    db.initialize_db()
    world = World()
    monkeypatch.setattr(main, "fetch_json", world.fetch)
    monkeypatch.setattr(main, "fetch_github_discussions", world.discussions)
    monkeypatch.setattr(main, "run_discussion_agent", world.agent)
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    return world


def visitor(monkeypatch, ip="203.0.113.1"):
    anonymous_client(monkeypatch)  # common environment
    monkeypatch.setenv("VISITOR_SECRET", SECRET)
    client = TestClient(main.app, base_url=ORIGIN, client=(ip, 5000))
    return start(client)


def start(client):
    session = client.get("/api/auth/session").json()
    client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": session["csrf_token"]})
    return client


def another(client_ip="203.0.113.1"):
    """A new visitor on the same server, without resetting server state."""
    return start(TestClient(main.app, base_url=ORIGIN, client=(client_ip, 5000)))


def codes(client, path, count):
    return [client.post(path).status_code for _ in range(count)]


def shared_data():
    """Every table except the quota counters."""
    with db.database() as connection:
        tables = [r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {
            table: [tuple(row) for row in connection.execute(f"SELECT * FROM {table}")]
            for table in tables if table not in {"quota_usage", "sqlite_sequence"}
        }


def usage(action, scope):
    with db.database() as connection:
        return connection.execute(
            "SELECT coalesce(sum(used), 0) FROM quota_usage WHERE action = ? AND scope = ?", (action, scope)
        ).fetchone()[0]


# --- identity ---------------------------------------------------------------


def test_session_issues_a_signed_cookie_and_reports_quota(world, monkeypatch):
    client = visitor(monkeypatch)
    body = client.get("/api/auth/session").json()
    assert body["demo"] is True and body["authenticated"] is False
    assert body["quota"]["check"] == {"limit": 3, "remaining": 3}
    assert body["quota"]["ai"] == {"limit": 2, "remaining": 2}
    assert body["quota"]["reset_at"].endswith("00:00:00+00:00")
    fresh = TestClient(main.app, base_url=ORIGIN)
    cookie = fresh.get("/api/auth/session").headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert SECRET not in cookie + json.dumps(body) and "test-token" not in json.dumps(body)


@pytest.mark.parametrize("forge", ["abc", "abc.def", "", "a" * 32 + "." + "0" * 64])
def test_forged_or_edited_visitor_cookie_is_rejected(world, monkeypatch, forge):
    client = visitor(monkeypatch)
    client.cookies.clear()
    client.cookies.set(visitors.COOKIE_NAME, forge)
    assert client.post(CHECK).status_code == 403
    assert world.calls == []


def test_another_visitors_csrf_token_and_foreign_origin_are_rejected(world, monkeypatch):
    client, other = visitor(monkeypatch), another()
    assert client.post(CHECK, headers={"X-CSRF-Token": other.headers["X-CSRF-Token"]}).status_code == 403
    assert client.post(CHECK, headers={"X-CSRF-Token": ""}).status_code == 403
    assert client.post(CHECK, headers={"Origin": "https://evil.example"}).status_code == 403
    assert world.calls == [] and usage("check", "public") == 0


def test_visitor_cannot_use_owner_routes(world, monkeypatch):
    client = visitor(monkeypatch)
    before = shared_data()
    assert client.post("/api/tracked/demo").status_code == 401
    assert client.delete("/api/tracked/requests").status_code == 401
    assert client.post("/api/import-manifest", json={}).status_code == 401
    assert client.delete("/api/projects/x").status_code == 401
    for path in ["/api/tracked/demo/check", "/api/package/a/b/check", CHECK + "/"]:
        assert client.post(path).status_code in {401, 404}
    assert shared_data() == before and world.calls == []


def test_stale_owner_cookie_is_an_error_then_cleared(world, monkeypatch):
    client = sign_in(visitor(monkeypatch))
    auth.reset_state()  # restart: the owner session no longer exists
    assert client.post(CHECK).status_code == 401
    assert usage("check", "public") == 0 and world.calls == []
    client.get("/api/auth/session")
    assert auth.COOKIE_NAME not in client.cookies
    assert start(client).post(CHECK).status_code == 200


# --- nothing is saved for visitors -------------------------------------------


def test_visitor_results_are_returned_but_never_saved(world, monkeypatch):
    client = visitor(monkeypatch)
    before = shared_data()
    check, review = client.post(CHECK), client.post(AI)
    assert check.status_code == 200 and check.json()["score"] >= 0
    assert review.status_code == 200 and review.json()["assessment"]
    assert shared_data() == before
    assert client.get("/api/package/demo/latest").status_code == 404
    assert client.get("/api/history/demo").json()["snapshots"] == []
    assert client.get("/api/discussion-history/demo").json()["analyses"] == []


def test_request_body_and_query_cannot_choose_the_repository_or_saving(world, monkeypatch):
    client = visitor(monkeypatch)
    before = shared_data()
    reply = client.post(CHECK + "?save=true&repo=evil/repo", json={"save": True, "repository": "evil/repo"})
    assert reply.status_code == 200 and reply.json()["repository"] == "https://github.com/a/b"
    assert not any("evil" in url for url in world.calls)
    assert shared_data() == before


@pytest.mark.parametrize("url", ["https://example.com/a/b", "https://github.com/../b", "https://github.com/a/%2e%2e", "https://github.com/a/b%2Fc"])
def test_untrusted_looking_repository_links_are_refused_without_charge(world, monkeypatch, url):
    client = visitor(monkeypatch)
    world.repository = url
    assert client.post(CHECK).status_code == 422
    assert usage("check", "public") == 0 and world.beyond_pypi == []


def test_owner_results_are_saved_and_not_charged_to_the_public(world, monkeypatch):
    client = sign_in(visitor(monkeypatch))
    assert client.post(CHECK).status_code == 200 and client.post(AI).status_code == 200
    assert client.get("/api/package/demo/latest").status_code == 200
    assert len(client.get("/api/discussion-history/demo").json()["analyses"]) == 1
    assert usage("check", "owner") == 1 and usage("check", "public") == 0
    assert usage("ai", "owner") == 1 and usage("ai", "public") == 0 and usage("ai", "total") == 1


def test_scheduler_check_is_saved_and_uncharged(world):
    main.package_report("demo")
    with db.database() as connection:
        assert connection.execute("SELECT count(*) FROM snapshots").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM quota_usage").fetchone()[0] == 0


# --- boundaries --------------------------------------------------------------


@pytest.mark.parametrize(("path", "allowed"), [(CHECK, 3), (AI, 2)])
def test_per_visitor_limit_and_response(world, monkeypatch, path, allowed):
    client = visitor(monkeypatch)
    assert codes(client, path, allowed) == [200] * allowed
    made = len(world.calls)
    refused = client.post(path)
    assert refused.status_code == 429 and len(world.calls) == made  # not even PyPI
    body = refused.json()
    assert body["limit"] == allowed and body["reset_at"].endswith("00:00:00+00:00")
    assert 0 < int(refused.headers["Retry-After"]) <= 86400


@pytest.mark.parametrize(("path", "per_visitor", "per_ip"), [(CHECK, 3, 6), (AI, 2, 3)])
def test_clearing_cookies_stops_at_the_ip_limit(world, monkeypatch, path, per_visitor, per_ip):
    client = visitor(monkeypatch)
    results = codes(client, path, per_visitor)
    while len(results) <= per_ip:
        results += codes(another(), path, 1)
    assert results == [200] * per_ip + [429]
    assert another("203.0.113.2").post(path).status_code == 200  # a different network is unaffected


@pytest.mark.parametrize(("path", "action", "total"), [(CHECK, "check", 30), (AI, "ai", 8)])
def test_public_global_limit(world, monkeypatch, path, action, total):
    visitor(monkeypatch)
    results = [another(f"198.51.100.{n}").post(path).status_code for n in range(total + 1)]
    assert results == [200] * total + [429]
    assert usage(action, "public") == total


def test_owner_limits(world, monkeypatch):
    client = sign_in(visitor(monkeypatch))
    assert codes(client, CHECK, 21) == [200] * 20 + [429]
    assert codes(client, AI, 3) == [200, 200, 429]


def test_owner_reserve_survives_public_exhaustion_and_total_is_ten(world, monkeypatch):
    owner = sign_in(visitor(monkeypatch))
    for n in range(8):
        assert another(f"198.51.100.{n}").post(AI).status_code == 200
    assert another("198.51.100.99").post(AI).status_code == 429
    assert codes(owner, AI, 3) == [200, 200, 429]
    assert usage("ai", "total") == 10


def test_total_limit_applies_to_the_owner(world, monkeypatch):
    owner = sign_in(visitor(monkeypatch))
    monkeypatch.setattr(limits, "TOTAL_AI_DAILY", 1)
    assert another("198.51.100.1").post(AI).status_code == 200
    assert owner.post(AI).status_code == 429


def test_day_rollover_and_restart_persistence(world, monkeypatch):
    now = datetime(2026, 12, 27, 23, 59, tzinfo=timezone.utc)
    monkeypatch.setattr(quota, "utcnow", lambda: now)
    client = visitor(monkeypatch)
    assert codes(client, CHECK, 4) == [200, 200, 200, 429]
    db.initialize_db()  # a restart keeps counters
    quota.reset_lookups()
    assert client.post(CHECK).status_code == 429
    now = now + timedelta(minutes=2)
    assert client.post(CHECK).status_code == 200
    now = now + timedelta(days=quota.KEEP_DAYS + 1)
    assert client.post(CHECK).status_code == 200
    with db.database() as connection:
        assert {r[0] for r in connection.execute("SELECT day FROM quota_usage")} == {now.date().isoformat()}


# --- charging rules ----------------------------------------------------------


@pytest.mark.parametrize(("path", "action"), [(CHECK, "check"), (AI, "ai")])
def test_failures_after_reservation_stay_charged_and_hide_details(world, monkeypatch, path, action):
    client = visitor(monkeypatch)
    world.fail_after_pypi = True
    allowed = limits.VISITOR_DAILY[action]
    replies = [client.post(path) for _ in range(allowed)]
    assert [r.status_code for r in replies] == [502] * allowed
    assert "SECRET-ORG-ID" not in "".join(r.text for r in replies)
    assert client.post(path).status_code == 429


def test_unexpected_crash_stays_charged(world, monkeypatch):
    client = visitor(monkeypatch)
    crashing = TestClient(main.app, base_url=ORIGIN, raise_server_exceptions=False, client=("203.0.113.1", 1))
    crashing.cookies, crashing.headers = client.cookies, client.headers
    monkeypatch.setattr(main, "calculate_risk_score", lambda **_: 1 / 0)
    assert crashing.post(CHECK).status_code == 500
    assert usage("check", "visitor") == 1


@pytest.mark.parametrize("path", [CHECK, AI])
def test_invalid_and_missing_packages_are_not_charged(world, monkeypatch, path):
    client = visitor(monkeypatch)
    assert client.post(path.replace("demo", "bad%20name!")).status_code == 400
    assert world.calls == []
    world.missing = True
    assert client.post(path).status_code == 404
    assert usage("check", "public") == usage("ai", "public") == 0 and world.beyond_pypi == []


def test_lookup_throttle_is_per_ip(world, monkeypatch):
    client = visitor(monkeypatch)
    world.missing = True
    assert codes(client, CHECK, limits.LOOKUPS_PER_WINDOW + 1) == [404] * limits.LOOKUPS_PER_WINDOW + [429]
    assert len(world.calls) == limits.LOOKUPS_PER_WINDOW
    assert another().post(AI).status_code == 429  # new cookie, same network
    assert another("203.0.113.2").post(CHECK).status_code == 404


@pytest.mark.parametrize(("path", "setting"), [(CHECK, "GITHUB_TOKEN"), (AI, "GROQ_API_KEY")])
def test_unconfigured_provider_is_refused_without_charge(world, monkeypatch, path, setting):
    client = visitor(monkeypatch)
    monkeypatch.setenv(setting, "")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    reply = client.post(path)
    assert reply.status_code == 503 and setting not in reply.text
    assert world.calls == [] and usage("check", "public") + usage("ai", "public") == 0


# --- client IP ----------------------------------------------------------------


def test_forwarded_header_is_ignored_by_default(world, monkeypatch):
    visitor(monkeypatch)
    results = [
        another().post(CHECK, headers={"X-Forwarded-For": f"10.0.0.{n}"}).status_code for n in range(7)
    ]
    assert results == [200] * 6 + [429]


def test_trusted_hop_is_counted_from_the_right(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert visitors.client_ip("6.6.6.6, 9.9.9.9", "10.0.0.1") == "9.9.9.9"  # left entry is spoofable
    assert visitors.client_ip("", "10.0.0.1") == "10.0.0.1"
    assert visitors.client_ip("not-an-ip", "10.0.0.1") == "unknown"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "2")
    assert visitors.client_ip("6.6.6.6, 9.9.9.9, 10.1.1.1", "10.0.0.1") == "9.9.9.9"
    assert visitors.client_ip("9.9.9.9", "10.0.0.1") == "10.0.0.1"  # shorter than expected
    assert visitors.client_ip("2001:db8:1:2:aaaa::1, x", "p") == visitors.client_ip("2001:db8:1:2:bbbb::9, x", "p")


def test_raw_ip_and_visitor_id_are_not_stored(world, monkeypatch):
    client = visitor(monkeypatch)
    client.post(CHECK)
    with db.database() as connection:
        stored = str([tuple(r) for r in connection.execute("SELECT * FROM quota_usage")])
    assert "203.0.113.1" not in stored
    assert client.cookies[visitors.COOKIE_NAME].split(".")[0] not in stored


# --- concurrency --------------------------------------------------------------


@pytest.mark.parametrize(("action", "allowed"), [("check", 30), ("ai", 8)])
def test_simultaneous_threads_never_exceed_a_limit(world, monkeypatch, action, allowed):
    monkeypatch.setenv("VISITOR_SECRET", SECRET)
    barrier = threading.Barrier(40)

    def attempt(n):
        who = visitors.Principal(False, f"visitor-{n}", f"ip-{n}")
        barrier.wait()
        try:
            quota.reserve(who, action)
            return 1
        except quota.QuotaExceeded:
            return 0

    with ThreadPoolExecutor(40) as pool:
        assert sum(pool.map(attempt, range(40))) == allowed
    assert usage(action, "public") == allowed
    assert usage(action, "visitor") == allowed  # refused requests charged nothing


def test_one_visitor_racing_itself_gets_exactly_its_limit(world, monkeypatch):
    client = visitor(monkeypatch)
    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(lambda _: client.post(CHECK).status_code, range(12)))
    assert results.count(200) <= 3 and usage("check", "visitor") == results.count(200)
    assert set(results) <= {200, 429, 503}  # 503: only two public checks run at once


def test_separate_processes_share_the_limit(world):
    script = (
        "import sys\n"
        "from app import db, quota, visitors\n"
        "db.DB_PATH = sys.argv[1]\n"
        "ok = 0\n"
        "for n in range(10):\n"
        "    try:\n"
        "        quota.reserve(visitors.Principal(True), 'check'); ok += 1\n"
        "    except quota.QuotaExceeded:\n"
        "        pass\n"
        "print(ok)\n"
    )
    processes = [
        subprocess.Popen([sys.executable, "-c", script, db.DB_PATH], stdout=subprocess.PIPE, text=True)
        for _ in range(4)
    ]
    assert sum(int(p.communicate(timeout=60)[0]) for p in processes) == limits.OWNER_DAILY["check"]


# --- GitHub budget -----------------------------------------------------------


def exhausted(resource="search"):
    from app import github

    github.coordinator.observe(resource, {
        "x-ratelimit-remaining": "0", "x-ratelimit-reset": str(time.time() + 1800), "x-ratelimit-limit": "30",
    })


@pytest.mark.parametrize(("path", "resource"), [(CHECK, "search"), (AI, "core")])
def test_spent_github_budget_is_refused_without_charging(world, monkeypatch, path, resource):
    client = visitor(monkeypatch)
    exhausted(resource)
    reply = client.post(path)
    assert reply.status_code == 503 and "rate limit" in reply.json()["detail"]
    assert int(reply.headers["Retry-After"]) > 1700
    assert world.beyond_pypi == [] and usage("check", "public") + usage("ai", "public") == 0


def test_rate_limit_hit_mid_check_stays_charged_and_is_explained(world, monkeypatch):
    from app import github

    client = visitor(monkeypatch)

    def fetch(url):
        if "pypi.org" in url:
            return world.fetch(url)
        raise github.GitHubRateLimited(120)

    monkeypatch.setattr(main, "fetch_json", fetch)
    reply = client.post(CHECK)
    assert reply.status_code == 503 and "2 minutes" in reply.json()["detail"]
    assert usage("check", "visitor") == 1
