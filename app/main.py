"""FastAPI entrypoint and HTTP routes for Package Health Radar."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import threading
import time
import urllib.parse
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app import config, github, limits, quota
from app.agent import MAX_TOOL_CALLS, run_discussion_agent
from app.auth import BodyLimit, OwnerGuard
from app.auth import router as auth_router
from app.config import (
    CLASSIC_INDEX,
    DASHBOARD_INDEX,
    STATIC_DIR,
    llm_status,
)
from app.dataset import INACTIVITY_PROXY, build_training_rows, get_research_summary
from app.db import database, enrich_package_row, initialize_db
from app.discussions import request_llm_findings, validate_findings
from app.errors import CodedError
from app.external import MAX_DISCUSSION_REQUESTS, fetch_github_discussions, fetch_json, github_repo_from_pypi
from app.manifests import normalize_distribution_name, package_names_from_manifest
from app.rate_limit import limiter
from app.report import build_report
from app.scheduler import scheduler
from app.scoring import age_days, build_evidence_links, calculate_risk_score
from app.safeguards import decide_recommendation, neutral_headlines
from app.summary import build_summary

# GitHub requests reserved for each operation before any quota is charged. A check makes
# exactly 3 + 3. An investigation makes at most: the discussions, 2 per tool run plus 1
# for the single repository inspection, and as many searches as tool runs.
GITHUB_NEEDS = {
    quota.CHECK: {"core": 3, "search": 3},
    quota.AI: {"core": MAX_DISCUSSION_REQUESTS + 2 * MAX_TOOL_CALLS + 1, "search": MAX_TOOL_CALLS},
}
PACKAGE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}")
REPOSITORY_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_public_checks = threading.BoundedSemaphore(limits.MAX_PUBLIC_CHECKS_AT_ONCE)


def _validate_package_name(package_name: str) -> str:
    cleaned = package_name.strip()
    if not PACKAGE_NAME_RE.fullmatch(cleaned):
        raise HTTPException(status_code=400, detail="Enter a valid package name.")
    return cleaned


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_db()
    # A serverless instance is frozen between requests, so it cannot keep a schedule.
    if not config.serverless() and os.getenv("SCHEDULER_ENABLED", "true").strip().lower() != "false":
        scheduler.start(package_report)
    try:
        yield
    finally:
        scheduler.stop()


if config.serverless():
    initialize_db()  # do not depend on the host running startup hooks

app = FastAPI(title="Package Health Radar", version="0.1.0", lifespan=lifespan)
app.add_middleware(BodyLimit)
app.add_middleware(OwnerGuard)  # added last so it runs first
app.include_router(auth_router)


@app.exception_handler(quota.QuotaExceeded)
def quota_exceeded(_: Request, exc: quota.QuotaExceeded) -> JSONResponse:
    return JSONResponse(
        {"detail": exc.detail, "code": exc.code, "limit": exc.limit, "reset_at": exc.reset_at},
        status_code=429,
        headers=exc.headers,
    )
@app.exception_handler(CodedError)
def coded_error(_: Request, exc: CodedError) -> JSONResponse:
    body = {"detail": exc.detail, "code": exc.code}
    if exc.retry_after:
        body["retry_after"] = exc.retry_after
    return JSONResponse(body, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(github.GitHubRateLimited)
def github_rate_limited(_: Request, exc: github.GitHubRateLimited) -> JSONResponse:
    return JSONResponse(
        {"detail": exc.detail, "code": "github_rate_limited", "retry_after": exc.retry_after},
        status_code=exc.status_code,
        headers=exc.headers,
    )


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------------------------------------------------------------------------
# Pages & health/status
# ---------------------------------------------------------------------------


@app.get("/")
def home() -> FileResponse:
    if os.path.exists(DASHBOARD_INDEX):
        return FileResponse(DASHBOARD_INDEX)
    return FileResponse(CLASSIC_INDEX)


@app.get("/classic")
def classic_home() -> FileResponse:
    return FileResponse(CLASSIC_INDEX)


@app.get("/dashboard")
def dashboard() -> FileResponse:
    return FileResponse(DASHBOARD_INDEX)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/status")
def app_status() -> dict[str, Any]:
    llm = llm_status()
    with database() as connection:
        last_run = connection.execute(
            "SELECT value FROM app_meta WHERE key = 'last_daily_run'"
        ).fetchone()
        tracked_count = connection.execute("SELECT count(*) FROM tracked_packages").fetchone()[0]
        project_count = connection.execute("SELECT count(*) FROM dependency_projects").fetchone()[0]
        run_summary = connection.execute(
            "SELECT value FROM app_meta WHERE key = 'daily_run_summary'"
        ).fetchone()
        snapshot_count = connection.execute("SELECT count(*) FROM snapshots").fetchone()[0]
        discussion_count = connection.execute("SELECT count(*) FROM discussion_analyses").fetchone()[0]
        checked_count = connection.execute(
            "SELECT count(*) FROM tracked_packages t "
            "WHERE EXISTS (SELECT 1 FROM snapshots s WHERE lower(s.package_name) = lower(t.package_name))"
        ).fetchone()[0]
    return {
        "status": "ok",
        "llm_provider": llm["provider"],
        "llm_configured": llm["configured"],
        "llm_model": llm["model"],
        "github_token_configured": bool(os.getenv("GITHUB_TOKEN")),
        "last_daily_run": last_run[0] if last_run else None,  # last run in which every check succeeded
        "daily_run": json.loads(run_summary[0]) if run_summary else None,
        "tracked_count": tracked_count,
        "checked_count": checked_count,
        "project_count": project_count,
        "snapshot_count": snapshot_count,
        "discussion_review_count": discussion_count,
    }


# ---------------------------------------------------------------------------
# Package reports & history
# ---------------------------------------------------------------------------


@app.get("/api/package/{package_name}/latest")
def package_latest_report(package_name: str) -> dict[str, Any]:
    package_name = _validate_package_name(package_name)
    with database() as connection:
        row = connection.execute(
            "SELECT package_name, repository, score, level, signals_json, checked_at "
            "FROM snapshots WHERE lower(package_name) = lower(?) "
            "ORDER BY checked_at DESC LIMIT 1",
            (package_name,),
        ).fetchone()
    if not row:
        raise HTTPException(
            status_code=404, detail="No saved check found for this package yet."
        )
    encoded = urllib.parse.quote(row["package_name"], safe="")
    checked_dt = datetime.fromisoformat(row["checked_at"])
    stale_cutoff = (checked_dt - timedelta(days=90)).date().isoformat()
    repo = row["repository"]
    return {
        "name": row["package_name"],
        "summary": "Loaded from the latest saved local check. Re-check live to refresh PyPI and GitHub signals.",
        "version": None,
        "score": row["score"],
        "level": row["level"],
        "score_note": "Heuristic indicator; not a validated probability of abandonment.",
        "repository": f"https://github.com/{repo}",
        "pypi_url": f"https://pypi.org/project/{encoded}/",
        "evidence": build_evidence_links(repo, encoded, stale_cutoff),
        "signals": json.loads(row["signals_json"]),
        "checked_at": row["checked_at"],
        "cached": True,
    }


def _resolve_package(package_name: str) -> tuple[dict[str, Any], str]:
    """PyPI metadata and its GitHub repository. The caller never supplies a repository."""
    encoded = urllib.parse.quote(package_name, safe="")
    try:
        pypi = fetch_json(f"https://pypi.org/pypi/{encoded}/json")
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        raise CodedError(404, "invalid_package", f"PyPI has no package called {package_name}.") from exc
    repo = github_repo_from_pypi(pypi.get("info", {}), package_name)
    # The link is publisher-written text, so it must look like exactly owner/name.
    if not repo or not REPOSITORY_RE.fullmatch(repo) or {".", ".."} & set(repo.split("/")):
        raise CodedError(422, "invalid_package", "PyPI has no GitHub repository link for this package yet.")
    return pypi, repo


@contextmanager
def _admitted(request: Request, action: str, package_name: str):
    """Everything before the first GitHub or model call; the quota is charged last.

    The GitHub reservation lasts as long as the block, and what is unused is released.
    """
    principal = request.state.principal
    quota.ensure_available(principal, action)
    if not principal.is_owner:
        quota.throttle_lookup(principal)
    resolved = _resolve_package(package_name)
    with github.coordinator.admission(GITHUB_NEEDS[action]):
        quota.reserve(principal, action)
        yield resolved


@contextmanager
def _visitor_errors(principal: Any):
    """Provider errors can carry account details, so visitors get a plain message."""
    try:
        yield
    except github.GitHubRateLimited:
        raise  # says only when to retry, so it is safe to show
    except CodedError as exc:
        if principal.is_owner:
            raise
        raise CodedError(exc.status_code, exc.code, f"{exc.public_detail} It still counted toward today's limit.", retry_after=exc.retry_after) from exc
    except HTTPException as exc:
        if principal.is_owner or exc.status_code < 500:
            raise
        raise HTTPException(
            status_code=exc.status_code,
            detail="The request could not be completed. It still counted toward today's limit.",
        ) from exc


@app.post("/api/package/{package_name}/check")
def check_package(package_name: str, request: Request) -> dict[str, Any]:
    package_name = _validate_package_name(package_name)
    principal = request.state.principal
    if principal.is_owner:
        with _admitted(request, quota.CHECK, package_name) as (pypi, repo):
            return _run_check(package_name, pypi, repo, save=True)

    if not os.getenv("GITHUB_TOKEN"):  # would fail on GitHub's anonymous limit, and be charged
        raise HTTPException(status_code=503, detail="Live checks are not available right now.")
    if not _public_checks.acquire(blocking=False):
        raise HTTPException(status_code=503, detail="The demo is busy. Try again in a few seconds.")
    try:
        with _admitted(request, quota.CHECK, package_name) as (pypi, repo), _visitor_errors(principal):
            return _run_check(package_name, pypi, repo, save=False)
    finally:
        _public_checks.release()


def package_report(package_name: str) -> dict[str, Any]:
    """The scheduler's check: internal, so no quota, and always saved."""
    package_name = _validate_package_name(package_name)
    pypi, repo = _resolve_package(package_name)
    return _run_check(package_name, pypi, repo, save=True)


def _run_check(package_name: str, pypi: dict[str, Any], repo: str, *, save: bool) -> dict[str, Any]:
    encoded = urllib.parse.quote(package_name, safe="")
    info = pypi.get("info", {})
    api_base = f"https://api.github.com/repos/{repo}"
    repository = fetch_json(api_base)
    releases = fetch_json(api_base + "/releases?per_page=1")
    commits = fetch_json(api_base + "/commits?per_page=100")
    stale_cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).date().isoformat()

    stale_query = urllib.parse.urlencode({
        "q": f"repo:{repo} is:pr is:open updated:<{stale_cutoff}",
        "per_page": 1,
    })
    stale_pull_requests = fetch_json(
        "https://api.github.com/search/issues?" + stale_query
    ).get("total_count", 0)
    open_pr_query = urllib.parse.urlencode({
        "q": f"repo:{repo} is:pr is:open",
        "per_page": 1,
    })
    open_pull_requests = fetch_json(
        "https://api.github.com/search/issues?" + open_pr_query
    ).get("total_count", 0)
    unanswered_query = urllib.parse.urlencode({
        "q": f"repo:{repo} is:issue is:open comments:0 updated:<{stale_cutoff}",
        "per_page": 1,
    })
    unanswered_stale_issues = fetch_json(
        "https://api.github.com/search/issues?" + unanswered_query
    ).get("total_count", 0)

    open_issues = max(0, repository.get("open_issues_count", 0) - open_pull_requests)
    github_archived = bool(repository.get("archived"))
    pypi_inactive = "Development Status :: 7 - Inactive" in (info.get("classifiers") or [])
    release_date = releases[0].get("published_at") if releases else None
    release_age = age_days(release_date)
    recent_commits = sum(
        1
        for item in commits
        if item.get("commit", {}).get("author", {}).get("date")
        and (age := age_days(item["commit"]["author"]["date"])) is not None
        and age <= 365
    )

    score, level, signals = calculate_risk_score(
        github_archived=github_archived,
        pypi_inactive=pypi_inactive,
        release_age=release_age,
        recent_commits=recent_commits,
        stale_pull_requests=stale_pull_requests,
        open_pull_requests=open_pull_requests,
        unanswered_stale_issues=unanswered_stale_issues,
        open_issues=open_issues,
    )
    now = datetime.now(timezone.utc).isoformat()
    if save:
        with database() as connection:
            connection.execute(
                "INSERT INTO snapshots(package_name, repository, score, level, signals_json, checked_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (info.get("name", package_name), repo, score, level, json.dumps(signals), now),
            )
    return {
        "name": info.get("name", package_name),
        "summary": info.get("summary") or "No package summary available.",
        "version": info.get("version"),
        "score": score,
        "level": level,
        "score_note": "Heuristic indicator; not a validated probability of abandonment.",
        "repository": f"https://github.com/{repo}",
        "pypi_url": f"https://pypi.org/project/{encoded}/",
        "evidence": build_evidence_links(repo, encoded, stale_cutoff),
        "signals": signals,
        "checked_at": now,
        "cached": False,
    }


@app.get("/api/history/{package_name}")
def package_history(package_name: str) -> dict[str, Any]:
    package_name = _validate_package_name(package_name)
    with database() as connection:
        rows = connection.execute(
            "SELECT score, level, checked_at FROM snapshots "
            "WHERE lower(package_name) = lower(?) ORDER BY checked_at DESC LIMIT 30",
            (package_name,),
        ).fetchall()
    return {"package": package_name, "snapshots": [dict(row) for row in reversed(rows)]}


# ---------------------------------------------------------------------------
# AI discussion agent
# ---------------------------------------------------------------------------


@app.post("/api/package/{package_name}/discussions")
def package_discussion_analysis(package_name: str, request: Request) -> dict[str, Any]:
    package_name = _validate_package_name(package_name)
    principal = request.state.principal
    if not llm_status()["configured"]:
        raise HTTPException(
            status_code=503,
            detail="LLM analysis is not configured. Set GROQ_API_KEY in the project .env file."
            if principal.is_owner else "AI investigations are not available right now.",
        )
    # The lock comes first, so a refused request costs no quota and makes no external call.
    if config.serverless() and not os.getenv("GITHUB_TOKEN"):
        raise HTTPException(status_code=503, detail="AI investigations are not available right now.")
    with limiter.investigation(), quota.investigation_slot():
        with _admitted(request, quota.AI, package_name) as (pypi, repo):
            with _visitor_errors(principal), github.response_cache():
                return _investigate(package_name, pypi, repo, save=principal.is_owner)


def _investigate(package_name: str, pypi: dict[str, Any], repo: str, *, save: bool) -> dict[str, Any]:
    discussions = fetch_github_discussions(repo)
    started = time.monotonic()
    agent = run_discussion_agent(repo, discussions, fetch_json)
    findings, audit = validate_findings(agent["discussions"], agent["findings"])
    assessment = build_summary(agent["summary"], findings, audit, agent["discussions"])
    try:
        archived = fetch_json(f"https://api.github.com/repos/{repo}").get("archived")
    except HTTPException:
        archived = None  # unconfirmed, which is neither archived nor healthy
    findings = neutral_headlines(findings, agent["discussions"], repo)
    recommendation = decide_recommendation(
        agent["recommendation"],
        archived=archived,
        classifiers=pypi.get("info", {}).get("classifiers") or [],
        findings=findings,
        discussions=agent["discussions"],
        repo=repo,
    )
    latency_ms = int((time.monotonic() - started) * 1000)
    provider, model = agent["provider_model"]
    checked_at = datetime.now(timezone.utc).isoformat()
    pkg_name = pypi.get("info", {}).get("name", package_name)
    if save:
        with database() as connection:
            connection.execute(
                "INSERT INTO discussion_analyses(package_name, repository, discussions_reviewed, findings_json, checked_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (pkg_name, repo, len(agent["discussions"]), json.dumps(findings), checked_at),
            )
            connection.execute(
                "INSERT INTO discussion_agent_runs(package_name, repository, summary, recommendation, tools_json, provider, model, latency_ms, checked_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pkg_name, repo, assessment, recommendation, json.dumps(agent["tool_trace"]), provider, model, latency_ms, checked_at),
            )
    return {
        "repository": f"https://github.com/{repo}",
        "discussions_reviewed": len(agent["discussions"]),
        "findings": findings,
        "report": build_report(findings, len(agent["discussions"]), recommendation),
        "assessment": assessment,
        "recommendation": recommendation,
        "tool_trace": agent["tool_trace"],
        "evidence_validation": audit,
        "provider": provider,
        "model": model,
        "latency_ms": latency_ms,
        "checked_at": checked_at,
        "note": "Agent findings are clues for human review. Quotes are checked against fetched public discussion text.",
    }


@app.get("/api/discussion-history/{package_name}")
def package_discussion_history(package_name: str) -> dict[str, Any]:
    package_name = _validate_package_name(package_name)
    with database() as connection:
        rows = connection.execute(
            "SELECT a.id, a.discussions_reviewed, a.findings_json, a.checked_at, "
            "r.summary, r.recommendation, r.tools_json, r.provider, r.model, r.latency_ms "
            "FROM discussion_analyses a "
            "LEFT JOIN discussion_agent_runs r "
            "ON lower(a.package_name) = lower(r.package_name) AND a.checked_at = r.checked_at "
            "WHERE lower(a.package_name) = lower(?) ORDER BY a.checked_at DESC LIMIT 10",
            (package_name,),
        ).fetchall()
    analyses = [
        {
            "id": row["id"],
            "discussions_reviewed": row["discussions_reviewed"],
            "findings": json.loads(row["findings_json"]),
            "report": build_report(json.loads(row["findings_json"]), row["discussions_reviewed"], row["recommendation"]),
            "checked_at": row["checked_at"],
            "assessment": row["summary"],
            "recommendation": row["recommendation"],
            "tool_trace": json.loads(row["tools_json"]) if row["tools_json"] else [],
            "provider": row["provider"],
            "model": row["model"],
            "latency_ms": row["latency_ms"],
        }
        for row in rows
    ]
    return {"package": package_name, "analyses": analyses}


# ---------------------------------------------------------------------------
# Watchlist & projects
# ---------------------------------------------------------------------------


@app.get("/api/tracked")
def tracked_packages() -> dict[str, Any]:
    with database() as connection:
        rows = connection.execute(
            "SELECT package_name, added_at FROM tracked_packages ORDER BY package_name COLLATE NOCASE"
        ).fetchall()
        packages = [
            enrich_package_row(connection, row["package_name"], row["added_at"])
            for row in rows
        ]
    return {"packages": packages, "checks_run_while_server_is_on": True}


@app.post("/api/tracked/{package_name}")
def add_tracked_package(package_name: str) -> dict[str, str]:
    package_name = _validate_package_name(package_name)
    with database() as connection:
        tracked = connection.execute(
            "SELECT 1 FROM tracked_packages WHERE package_name = ?", (package_name,)
        ).fetchone()
        count = connection.execute("SELECT count(*) FROM tracked_packages").fetchone()[0]
        if not tracked and count >= limits.MAX_WATCHLIST:
            raise HTTPException(
                status_code=409, detail=f"The watchlist is limited to {limits.MAX_WATCHLIST} packages."
            )
        connection.execute(
            "INSERT OR IGNORE INTO tracked_packages(package_name, added_at) VALUES (?, ?)",
            (package_name, datetime.now(timezone.utc).isoformat()),
        )
    return {"package_name": package_name, "status": "tracked"}


@app.delete("/api/tracked/{package_name}")
def remove_tracked_package(package_name: str) -> dict[str, str]:
    with database() as connection:
        connection.execute(
            "DELETE FROM project_dependencies WHERE lower(package_name) = lower(?)",
            (package_name,),
        )
        connection.execute(
            "DELETE FROM tracked_packages WHERE lower(package_name) = lower(?)",
            (package_name,),
        )
    return {"package_name": package_name, "status": "removed"}


@app.post("/api/import-manifest")
def import_manifest(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    filename = str(payload.get("filename", "requirements.txt"))
    source_filename = os.path.basename(filename.replace("\\", "/")) or "requirements.txt"
    default_project_name = os.path.splitext(source_filename)[0].replace("_", " ").replace("-", " ").strip()
    project_name = str(payload.get("project_name") or default_project_name).strip()
    content = payload.get("content")
    if not project_name or len(project_name) > 100:
        raise HTTPException(
            status_code=400, detail="Enter a project name between 1 and 100 characters."
        )
    if not isinstance(content, str):
        raise HTTPException(
            status_code=400, detail="The manifest file was empty or could not be read."
        )
    if len(content) > 1_000_000:
        raise HTTPException(status_code=413, detail="The manifest file is larger than 1 MB.")
    package_names, ignored = package_names_from_manifest(filename, content)
    if not package_names:
        raise HTTPException(
            status_code=422, detail="No package dependencies were found in that file."
        )

    if len(package_names) > limits.MAX_MANIFEST_PACKAGES:
        raise HTTPException(
            status_code=413,
            detail=f"One import is limited to {limits.MAX_MANIFEST_PACKAGES} packages; this file has {len(package_names)}.",
        )

    added: list[str] = []
    existing: list[str] = []
    with database() as connection:
        now = datetime.now(timezone.utc).isoformat()
        known = connection.execute(
            "SELECT 1 FROM dependency_projects WHERE lower(name) = lower(?)", (project_name,)
        ).fetchone()
        project_total = connection.execute("SELECT count(*) FROM dependency_projects").fetchone()[0]
        if not known and project_total >= limits.MAX_PROJECTS:
            raise HTTPException(status_code=409, detail=f"Projects are limited to {limits.MAX_PROJECTS}.")
        current = [normalize_distribution_name(r[0]) for r in connection.execute("SELECT package_name FROM tracked_packages")]
        new_names = set(package_names) - set(current)
        if new_names and len(current) + len(new_names) > limits.MAX_WATCHLIST:
            raise HTTPException(
                status_code=409,
                detail=f"This import would exceed the {limits.MAX_WATCHLIST}-package watchlist limit.",
            )
        connection.execute(
            "INSERT OR IGNORE INTO dependency_projects(name, source_filename, imported_at) "
            "VALUES (?, ?, ?)",
            (project_name, source_filename, now),
        )
        project_id = connection.execute(
            "SELECT id FROM dependency_projects WHERE lower(name) = lower(?)",
            (project_name,),
        ).fetchone()[0]
        tracked = {
            normalize_distribution_name(row[0])
            for row in connection.execute("SELECT package_name FROM tracked_packages")
        }
        for name in package_names:
            if name in tracked:
                existing.append(name)
            else:
                connection.execute(
                    "INSERT OR IGNORE INTO tracked_packages(package_name, added_at) VALUES (?, ?)",
                    (name, now),
                )
                added.append(name)
                tracked.add(name)
            connection.execute(
                "INSERT OR IGNORE INTO project_dependencies(project_id, package_name) VALUES (?, ?)",
                (project_id, name),
            )
    return {
        "project_name": project_name,
        "source_filename": source_filename,
        "added": added,
        "already_tracked": existing,
        "ignored_entries": ignored,
        "message": f"Project {project_name}: added {len(added)} packages; {len(existing)} were already tracked.",
    }


@app.get("/api/projects")
def dependency_projects() -> dict[str, Any]:
    with database() as connection:
        project_rows = connection.execute(
            "SELECT id, name, source_filename, imported_at FROM dependency_projects ORDER BY lower(name)"
        ).fetchall()
        projects = []
        for project in project_rows:
            dep_rows = connection.execute(
                "SELECT package_name FROM project_dependencies WHERE project_id = ? ORDER BY lower(package_name)",
                (project["id"],),
            ).fetchall()
            projects.append({
                "name": project["name"],
                "source_filename": project["source_filename"],
                "imported_at": project["imported_at"],
                "dependencies": [
                    enrich_package_row(connection, item["package_name"])
                    for item in dep_rows
                ],
            })
        unassigned_rows = connection.execute(
            "SELECT t.package_name FROM tracked_packages t "
            "WHERE NOT EXISTS (SELECT 1 FROM project_dependencies d WHERE lower(d.package_name) = lower(t.package_name)) "
            "ORDER BY lower(t.package_name)"
        ).fetchall()
        unassigned = [
            enrich_package_row(connection, item["package_name"])
            for item in unassigned_rows
        ]
    return {"projects": projects, "unassigned_packages": unassigned}


@app.delete("/api/projects/{project_name}")
def delete_project(project_name: str) -> dict[str, str]:
    with database() as connection:
        cursor = connection.execute(
            "DELETE FROM dependency_projects WHERE lower(name) = lower(?)",
            (project_name,),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Project not found.")
    return {"project_name": project_name, "status": "deleted"}


# ---------------------------------------------------------------------------
# Dataset & research endpoints
# ---------------------------------------------------------------------------


@app.get("/api/dataset/summary")
def dataset_summary() -> dict[str, Any]:
    examples, snapshot_count, first_snapshot, last_snapshot = build_training_rows()
    return {
        "labeled_examples": len(examples),
        "snapshots": snapshot_count,
        "first_snapshot": first_snapshot,
        "last_snapshot": last_snapshot,
        "inactivity_proxy": INACTIVITY_PROXY,
        "note": "This proxy is an initial research label, not verified project abandonment. Monthly examples become eligible after a 12-month outcome window is observed.",
    }


@app.get("/api/dataset/training.csv")
def download_training_dataset() -> Response:
    examples, _, _, _ = build_training_rows()
    buffer = io.StringIO()
    fields = [
        "package_name",
        "repository",
        "observed_at",
        "days_since_release",
        "commits_last_year",
        "open_issues",
        "inactive_proxy_at_12_months",
        "outcome_checked_at",
    ]
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(examples)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=package-health-training-data.csv"},
    )


@app.get("/api/research/summary")
def research_summary() -> dict[str, Any]:
    return get_research_summary()


__all__ = [
    "app",
    "calculate_risk_score",
    "fetch_json",
    "package_names_from_manifest",
    "request_llm_findings",
    "validate_findings",
]
