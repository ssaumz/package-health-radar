import json
import re
import threading

import pytest
from fastapi import HTTPException

from app import auth, db, limits, main
from app.rate_limit import limiter
from tests.auth_helpers import ORIGIN, PASSWORD, anonymous_client, owner_client, sign_in

WRITES = [
    ("POST", "/api/package/requests/check"),
    ("POST", "/api/package/requests/discussions"),
    ("POST", "/api/tracked/demo"),
    ("DELETE", "/api/tracked/requests"),
    ("POST", "/api/import-manifest"),
    ("DELETE", "/api/projects/demo"),
    ("POST", "/api/auth/logout"),
]
READS = [
    "/", "/classic", "/api/health", "/api/status", "/api/tracked", "/api/projects", "/api/history/requests",
    "/api/discussion-history/requests", "/api/dataset/summary", "/api/dataset/training.csv",
    "/api/research/summary", "/api/auth/session",
]


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "radar.db"))
    db.initialize_db()

    def no_external_calls(*args, **kwargs):
        raise AssertionError("an external call was made")

    monkeypatch.setattr(main, "fetch_json", no_external_calls)
    monkeypatch.setattr(main, "fetch_github_discussions", no_external_calls)


def tracked():
    with db.database() as connection:
        return {row[0] for row in connection.execute("SELECT package_name FROM tracked_packages")}


def manifest(count, prefix="pkg", project="Demo"):
    content = "\n".join(f"{prefix}-{i}" for i in range(count))
    return {"filename": "requirements.txt", "project_name": project, "content": content}


def test_every_write_route_is_covered_here():
    routes = {
        (method, route.path)
        for route in [*main.app.routes, *auth.router.routes]
        for method in getattr(route, "methods", None) or ()
        if method not in auth.SAFE_METHODS and route.path != auth.LOGIN_PATH
    }
    assert len(routes) >= len(WRITES)
    for method, template in routes:
        pattern = re.sub(r"\{[^}]+\}", "[^/]+", template)
        assert any(m == method and re.fullmatch(pattern, path) for m, path in WRITES), (method, template)


@pytest.mark.parametrize(("method", "path"), WRITES)
def test_anonymous_write_is_rejected_without_side_effects(monkeypatch, method, path):
    client = anonymous_client(monkeypatch)
    before = tracked()
    reply = client.request(method, path, headers={"Origin": ORIGIN}, json=manifest(2))
    assert reply.status_code == 401
    assert tracked() == before


@pytest.mark.parametrize("path", READS)
def test_reads_are_public(monkeypatch, path):
    assert anonymous_client(monkeypatch).get(path).status_code == 200


def test_cached_report_is_public_and_the_old_writing_get_is_gone(monkeypatch):
    client = anonymous_client(monkeypatch)
    assert client.get("/api/package/requests/latest").status_code == 404  # no saved check, no live call
    assert client.get("/api/package/requests").status_code == 404
    assert client.get("/api/package/requests/check").status_code == 405


def test_owner_operations_work_and_logout_revokes(monkeypatch):
    client = owner_client(monkeypatch)
    assert client.post("/api/tracked/demo").status_code == 200
    assert client.post("/api/import-manifest", json=manifest(2)).status_code == 200
    assert client.delete("/api/projects/Demo").status_code == 200
    assert client.delete("/api/tracked/demo").status_code == 200
    token = client.cookies.get(auth.COOKIE_NAME)
    assert client.post("/api/auth/logout").status_code == 200
    client.cookies.set(auth.COOKIE_NAME, token)  # replaying the old cookie must not work
    assert client.post("/api/tracked/demo").status_code == 401


def test_owner_live_check_saves_a_snapshot(monkeypatch):
    def fetch(url):
        if "pypi.org" in url:
            return {"info": {"name": "demo", "home_page": "https://github.com/a/b"}}
        if "search/issues" in url:
            return {"total_count": 0}
        return [] if "?per_page" in url else {"open_issues_count": 0}

    monkeypatch.setattr(main, "fetch_json", fetch)
    client = owner_client(monkeypatch)
    assert client.post("/api/package/demo/check").status_code == 200
    assert client.get("/api/package/demo/latest").status_code == 200


def test_session_cookie_flags_and_no_password_echo(monkeypatch):
    client = anonymous_client(monkeypatch)
    reply = client.post("/api/auth/login", json={"password": PASSWORD}, headers={"Origin": ORIGIN})
    cookie = reply.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" not in cookie
    assert PASSWORD not in reply.text + cookie
    remote = client.post(
        "/api/auth/login", json={"password": PASSWORD},
        headers={"Origin": "https://radar.example", "Host": "radar.example"},
    )
    assert "secure" in remote.headers["set-cookie"].lower()


def test_wrong_password_and_lockout(monkeypatch):
    client = anonymous_client(monkeypatch)
    for attempt in ["nope", "", None, 5] + ["nope"] * (auth.MAX_LOGIN_FAILURES - 4):
        assert client.post("/api/auth/login", json={"password": attempt}, headers={"Origin": ORIGIN}).status_code == 401
    assert client.post("/api/auth/login", json={"password": PASSWORD}, headers={"Origin": ORIGIN}).status_code == 429


@pytest.mark.parametrize("password", ["", "short"])
def test_unconfigured_or_weak_password_disables_all_writes(monkeypatch, password):
    client = anonymous_client(monkeypatch, password=password)
    assert client.post("/api/auth/login", json={"password": password}, headers={"Origin": ORIGIN}).status_code == 503
    assert client.post("/api/tracked/demo", headers={"Origin": ORIGIN}).status_code == 503
    assert client.get("/api/tracked").status_code == 200


def test_expired_session_is_rejected(monkeypatch):
    client = owner_client(monkeypatch)
    later = auth.time.time() + auth.SESSION_SECONDS + 1
    monkeypatch.setattr(auth.time, "time", lambda: later)
    assert client.post("/api/tracked/demo").status_code == 401


@pytest.mark.parametrize("origin", [None, "null", "https://evil.example", "http://127.0.0.1:9999"])
def test_foreign_or_missing_origin_is_rejected_even_when_signed_in(monkeypatch, origin):
    client = owner_client(monkeypatch)
    del client.headers["Origin"]
    reply = client.post("/api/tracked/demo", headers={"Origin": origin} if origin else {})
    assert reply.status_code == 403
    assert "demo" not in tracked()


def test_foreign_origin_cannot_sign_in(monkeypatch):
    client = anonymous_client(monkeypatch)
    reply = client.post("/api/auth/login", json={"password": PASSWORD}, headers={"Origin": "https://evil.example"})
    assert reply.status_code == 403


@pytest.mark.parametrize("token", ["", "wrong"])
def test_missing_or_wrong_csrf_token_is_rejected(monkeypatch, token):
    client = owner_client(monkeypatch)
    assert client.post("/api/tracked/demo", headers={"X-CSRF-Token": token}).status_code == 403
    assert "demo" not in tracked()


def test_allowed_origins_setting_and_dev_server(monkeypatch):
    client = owner_client(monkeypatch)
    assert client.post("/api/tracked/a", headers={"Origin": "http://localhost:5173"}).status_code == 200
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://front.example/")
    assert client.post("/api/tracked/b", headers={"Origin": "https://front.example"}).status_code == 200
    assert client.post("/api/tracked/c").status_code == 403  # the list is now exclusive


def test_oversized_bodies_are_rejected_before_parsing(monkeypatch):
    client = owner_client(monkeypatch)
    big = "x" * (auth.MAX_IMPORT_BODY_BYTES + 1)
    headers = {"Content-Type": "application/json"}
    assert client.post("/api/import-manifest", content=big, headers=headers).status_code == 413  # not even JSON
    chunked = (b"x" * 65536 for _ in range(40))  # no Content-Length
    assert client.post("/api/import-manifest", content=chunked, headers=headers).status_code == 413
    small_limit = json.dumps({"password": "x" * auth.MAX_BODY_BYTES})
    assert client.post("/api/auth/login", content=small_limit, headers=headers).status_code == 413


def test_manifest_and_watchlist_caps_leave_nothing_behind(monkeypatch):
    client = owner_client(monkeypatch)
    before = tracked()
    assert client.post("/api/import-manifest", json=manifest(limits.MAX_MANIFEST_PACKAGES + 1)).status_code == 413
    monkeypatch.setattr(limits, "MAX_WATCHLIST", len(before) + 2)
    assert client.post("/api/import-manifest", json=manifest(3)).status_code == 409
    assert tracked() == before and client.get("/api/projects").json()["projects"] == []
    assert client.post("/api/import-manifest", json=manifest(2)).status_code == 200
    assert client.post("/api/tracked/one-more").status_code == 409
    assert client.post("/api/tracked/pkg-0").status_code == 200  # already tracked
    assert client.post("/api/import-manifest", json=manifest(2, project="Again")).status_code == 200


def test_project_cap(monkeypatch):
    client = owner_client(monkeypatch)
    monkeypatch.setattr(limits, "MAX_PROJECTS", 1)
    assert client.post("/api/import-manifest", json=manifest(1, project="One")).status_code == 200
    assert client.post("/api/import-manifest", json=manifest(1, project="Two")).status_code == 409
    assert client.post("/api/import-manifest", json=manifest(1, project="one")).status_code == 200


def test_daily_investigation_cap_stops_before_external_calls(monkeypatch):
    calls = []

    def fetch(url):
        calls.append(url)
        raise HTTPException(status_code=502, detail="stop here")

    monkeypatch.setattr(main, "fetch_json", fetch)
    monkeypatch.setattr(limits, "MAX_INVESTIGATIONS_PER_DAY", 2)
    client = owner_client(monkeypatch)
    codes = [client.post("/api/package/demo/discussions").status_code for _ in range(3)]
    assert codes == [502, 502, 429]
    assert len(calls) == 2


def test_busy_investigation_makes_no_external_calls(monkeypatch):
    client = owner_client(monkeypatch)  # fetch functions raise AssertionError if reached
    held, release = threading.Event(), threading.Event()

    def hold():
        with limiter.investigation():
            held.set()
            release.wait(5)

    thread = threading.Thread(target=hold)
    thread.start()
    assert held.wait(5)
    try:
        reply = client.post("/api/package/demo/discussions")
    finally:
        release.set()
        thread.join(5)
    assert reply.status_code == 503 and "already running" in reply.json()["detail"]
    with db.database() as connection:
        assert not connection.execute("SELECT 1 FROM app_meta WHERE key LIKE 'investigations:%'").fetchone()
