import json
import threading
import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import db, github, limits, main, scheduler

NOW = 1_800_000_000.0
DAY = scheduler.CYCLE_SECONDS


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def watchlist(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "radar.db"))
    db.initialize_db()
    with db.database() as connection:
        connection.execute("DELETE FROM tracked_packages")
        connection.executemany(
            "INSERT INTO tracked_packages VALUES (?, 'x')", [(name,) for name in ("alpha", "beta", "gamma")]
        )


def meta(key):
    with db.database() as connection:
        row = connection.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def statuses():
    with db.database() as connection:
        return {r["package_name"]: (r["status"], r["attempts"])
                for r in connection.execute("SELECT * FROM scheduled_checks")}


class Reports:
    def __init__(self, **failures):
        self.calls, self.failures = [], failures

    def __call__(self, name):
        self.calls.append(name)
        queue = self.failures.get(name)
        if queue:
            raise queue.pop(0)


def down():
    return HTTPException(status_code=502, detail="upstream down")


def run(report, clock, stop=None):
    return scheduler.run_pass(report, stop or threading.Event(), clock)


def test_successful_run_is_marked_complete_once_per_day(watchlist):
    clock, report = Clock(), Reports()
    assert run(report, clock) == scheduler.MAX_IDLE
    first = meta("last_daily_run")
    assert first and report.calls == ["alpha", "beta", "gamma"]
    clock.now += 3600
    run(report, clock)
    assert len(report.calls) == 3 and meta("last_daily_run") == first
    clock.now += DAY
    run(report, clock)
    assert len(report.calls) == 6 and meta("last_daily_run") > first


def test_partial_failure_is_not_complete_and_only_the_failure_is_retried(watchlist):
    clock, report = Clock(), Reports(beta=[down()])
    wait = run(report, clock)
    assert meta("last_daily_run") is None
    assert statuses() == {"alpha": ("ok", 1), "beta": ("pending", 1), "gamma": ("ok", 1)}
    assert scheduler.RETRY_DELAYS[0] <= wait <= scheduler.RETRY_DELAYS[0] * 1.25
    assert json.loads(meta("daily_run_summary"))["state"] == "in_progress"
    run(report, clock)
    assert report.calls.count("beta") == 1  # not due yet
    clock.now += wait + 1
    run(report, clock)
    assert report.calls == ["alpha", "beta", "gamma", "beta"] and meta("last_daily_run")


def test_exhausted_and_permanent_failures_never_mark_the_run_complete(watchlist):
    clock = Clock()
    report = Reports(beta=[down() for _ in range(9)], gamma=[HTTPException(status_code=422, detail="no repo")])
    for _ in range(6):
        run(report, clock)
        clock.now += 2 * 3600
    assert statuses()["beta"] == ("failed", scheduler.MAX_ATTEMPTS)
    assert statuses()["gamma"] == ("failed", 1)
    assert report.calls.count("beta") == 3 and report.calls.count("gamma") == 1
    assert meta("last_daily_run") is None
    summary = json.loads(meta("daily_run_summary"))
    assert summary["state"] == "completed_with_failures" and summary["failed"] == 2 and summary["ok"] == 1
    assert summary["finished_at"]


def test_progress_survives_a_restart_and_unrun_packages_are_not_lost(watchlist):
    clock, stop = Clock(), threading.Event()

    def stop_after_first(name):
        stop.set()

    run(stop_after_first, clock, stop)
    assert statuses()["alpha"][0] == "ok" and statuses()["beta"][0] == "pending"
    assert meta("last_daily_run") is None
    db.initialize_db()
    report = Reports()
    run(report, clock)
    assert report.calls == ["beta", "gamma"] and meta("last_daily_run")


def test_rate_limit_pauses_the_run_without_using_attempts(watchlist):
    clock, report = Clock(), Reports(beta=[github.GitHubRateLimited(1200)])
    assert run(report, clock) == 1200
    assert report.calls == ["alpha", "beta"]  # nothing else is attempted
    assert statuses()["beta"] == ("pending", 0) and meta("last_daily_run") is None
    clock.now += 1200
    run(report, clock)
    assert report.calls[2:] == ["beta", "gamma"] and meta("last_daily_run")


def test_an_outage_stops_the_pass_early(watchlist, monkeypatch):
    monkeypatch.setattr(scheduler, "FAILURES_BEFORE_PAUSE", 2)
    report = Reports(alpha=[down()], beta=[down()])
    assert run(report, Clock()) == scheduler.OUTAGE_PAUSE
    assert report.calls == ["alpha", "beta"] and statuses()["gamma"] == ("pending", 0)


def test_already_saved_packages_are_not_checked_again(watchlist):
    clock = Clock()
    run(Reports(alpha=[down()]), clock)
    with db.database() as connection:  # the owner checks it by hand before the retry
        connection.execute(
            "INSERT INTO snapshots(package_name, repository, score, level, signals_json, checked_at) "
            "VALUES ('Alpha', 'a/b', 1, 'x', '[]', ?)", (scheduler._iso(NOW + 60),))
    clock.now += 3600
    report = Reports()
    run(report, clock)
    assert report.calls == [] and meta("last_daily_run")


def test_removed_packages_do_not_block_completion(watchlist):
    clock = Clock()
    run(Reports(beta=[down()]), clock)
    with db.database() as connection:
        connection.execute("DELETE FROM tracked_packages WHERE package_name = 'beta'")
    clock.now += 3600
    run(Reports(), clock)
    assert meta("last_daily_run")


def test_passes_never_overlap(watchlist):
    inside, release, report = threading.Event(), threading.Event(), Reports()

    def slow(name):
        report(name)
        inside.set()
        release.wait(5)

    thread = threading.Thread(target=run, args=(slow, Clock()))
    thread.start()
    assert inside.wait(5)
    try:
        assert run(report, Clock()) == scheduler.MAX_IDLE
        assert report.calls == ["alpha"]
    finally:
        release.set()
        thread.join(5)


def test_only_one_scheduler_thread_and_clean_stop(watchlist, monkeypatch):
    passes = []
    monkeypatch.setattr(scheduler, "run_pass", lambda *a: passes.append(1) or 3600)
    instance = scheduler.Scheduler()
    try:
        assert instance.start(Reports()) is True
        assert instance.start(Reports()) is False
        assert sum(t.name == "package-radar-daily-checks" for t in threading.enumerate()) == 1
        time.sleep(0.05)
        began = time.monotonic()
        instance.stop()
        assert not instance.running and time.monotonic() - began < 2  # a long wait is interrupted
        assert instance.start(Reports()) is True  # can start again after stopping
    finally:
        instance.stop()
    assert not instance.running


def test_stop_interrupts_a_rate_limit_wait(watchlist, monkeypatch):
    monkeypatch.setattr(github, "coordinator", github.Coordinator())
    github.coordinator.observe("core", {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(time.time() + 50),
                                        "x-ratelimit-limit": "5000"})
    waiting = threading.Event()

    def report(name):
        waiting.set()
        with github.coordinator.turn("core"):
            pytest.fail("sent while the budget was spent")

    instance = scheduler.Scheduler()
    instance.start(report)
    assert waiting.wait(5)
    began = time.monotonic()
    instance.stop()
    assert not instance.running and time.monotonic() - began < 2
    assert meta("last_daily_run") is None


def test_app_lifespan_starts_and_stops_one_scheduler(watchlist, monkeypatch):
    monkeypatch.setattr(main, "package_report", Reports())
    with TestClient(main.app):
        assert scheduler.scheduler.running
        with TestClient(main.app):
            assert sum(t.name == "package-radar-daily-checks" for t in threading.enumerate()) == 1
    assert not scheduler.scheduler.running


def test_scheduled_checks_use_no_visitor_or_owner_quota(watchlist, monkeypatch):
    def fetch(url):
        if "pypi.org" in url:
            return {"info": {"name": url.split("/")[-2], "home_page": "https://github.com/a/b"}}
        if "search/issues" in url:
            return {"total_count": 0}
        return [] if "?per_page" in url else {"open_issues_count": 0}

    monkeypatch.setattr(main, "fetch_json", fetch)
    run(main.package_report, Clock())
    with db.database() as connection:
        assert connection.execute("SELECT count(*) FROM snapshots").fetchone()[0] == 3
        assert connection.execute("SELECT count(*) FROM quota_usage").fetchone()[0] == 0
    assert limits.OWNER_DAILY == {"check": 20, "ai": 2} and limits.VISITOR_DAILY == {"check": 3, "ai": 2}


def test_a_large_watchlist_is_paced_by_headers_without_a_single_refusal(watchlist, monkeypatch):
    """A simulated GitHub with 30 searches a minute; time passes only when the scheduler waits."""
    import io
    import urllib.error

    from app import external

    clock = Clock()
    window = {"reset": NOW + 60, "used": 0}
    refusals, lowest, waits = [], [30], []

    def urlopen(request, **_):
        if clock.now >= window["reset"]:
            window.update(reset=clock.now + 60, used=0)
        search = "/search/" in request.full_url
        if search:
            window["used"] += 1
            if window["used"] > 30:
                refusals.append(request.full_url)
                raise urllib.error.HTTPError(request.full_url, 403, "limit", {}, io.BytesIO(b"rate limit"))
            lowest[0] = min(lowest[0], 30 - window["used"])
        reply = io.BytesIO(b"{}")
        reply.headers = {
            "x-ratelimit-resource": "search" if search else "core",
            "x-ratelimit-limit": "30" if search else "5000",
            "x-ratelimit-remaining": str(30 - window["used"]) if search else "4000",
            "x-ratelimit-reset": str(window["reset"]),
        }
        return reply

    class SimulatedStop(threading.Event):
        def wait(self, seconds=None):
            waits.append(seconds)
            clock.now += seconds
            return False

    monkeypatch.setattr(external.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(github, "coordinator", github.Coordinator(clock=clock))
    with db.database() as connection:
        connection.executemany("INSERT INTO tracked_packages VALUES (?, 'x')", [(f"p{i:02}",) for i in range(37)])

    def check(name):
        for n in range(3):
            external.fetch_json(f"https://api.github.com/search/issues?q={name}-{n}")

    run(check, clock, SimulatedStop())
    assert all(status == "ok" for status, _ in statuses().values()) and len(statuses()) == 40
    assert refusals == [] and meta("last_daily_run")
    assert lowest[0] >= github.BACKGROUND_RESERVE["search"]  # always left something for people
    assert waits and all(w <= github.MAX_BACKGROUND_WAIT for w in waits)
