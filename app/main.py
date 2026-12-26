import os
import json
import csv
import io
import re
import sqlite3
import ssl
import threading
import time
import urllib.error
from collections import Counter
from contextlib import asynccontextmanager, contextmanager
import certifi
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from dotenv import load_dotenv
from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from app.agent import run_discussion_agent

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"), override=True)
DB_PATH = os.getenv("PACKAGE_RADAR_DB", os.path.join(ROOT, "package_health.db"))
STARTER_PACKAGES = ("requests", "httpx", "fastapi", "django", "flask", "pydantic", "numpy", "pandas", "pytest", "rich")
SCHEDULE_STOP = threading.Event()
DB_INIT_LOCK = threading.Lock()


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_db()
    SCHEDULE_STOP.clear()
    threading.Thread(target=daily_snapshot_loop, name="package-radar-daily-checks", daemon=True).start()
    try:
        yield
    finally:
        SCHEDULE_STOP.set()


app = FastAPI(title="Package Health Radar", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=os.path.join(ROOT, "static")), name="static")


def connect_db() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def initialize_db() -> None:
    with DB_INIT_LOCK:
        connection = connect_db()
        try:
            connection.execute("CREATE TABLE IF NOT EXISTS snapshots (id INTEGER PRIMARY KEY AUTOINCREMENT, package_name TEXT NOT NULL, repository TEXT NOT NULL, score INTEGER NOT NULL, level TEXT NOT NULL, signals_json TEXT NOT NULL, checked_at TEXT NOT NULL)")
            connection.execute("CREATE INDEX IF NOT EXISTS snapshots_package_time ON snapshots(package_name, checked_at)")
            connection.execute("CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            connection.execute("CREATE TABLE IF NOT EXISTS tracked_packages (package_name TEXT PRIMARY KEY COLLATE NOCASE, added_at TEXT NOT NULL)")
            connection.execute("CREATE TABLE IF NOT EXISTS dependency_projects (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE, source_filename TEXT NOT NULL, imported_at TEXT NOT NULL)")
            connection.execute("CREATE TABLE IF NOT EXISTS project_dependencies (project_id INTEGER NOT NULL, package_name TEXT NOT NULL COLLATE NOCASE, PRIMARY KEY(project_id, package_name), FOREIGN KEY(project_id) REFERENCES dependency_projects(id) ON DELETE CASCADE)")
            connection.execute("CREATE TABLE IF NOT EXISTS discussion_analyses (id INTEGER PRIMARY KEY AUTOINCREMENT, package_name TEXT NOT NULL, repository TEXT NOT NULL, discussions_reviewed INTEGER NOT NULL, findings_json TEXT NOT NULL, checked_at TEXT NOT NULL)")
            connection.execute("CREATE INDEX IF NOT EXISTS discussion_analyses_package_time ON discussion_analyses(package_name, checked_at)")
            connection.execute("CREATE TABLE IF NOT EXISTS discussion_agent_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, package_name TEXT NOT NULL, repository TEXT NOT NULL, summary TEXT NOT NULL, recommendation TEXT NOT NULL, tools_json TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, latency_ms INTEGER NOT NULL, checked_at TEXT NOT NULL)")
            connection.execute("CREATE INDEX IF NOT EXISTS discussion_agent_runs_package_time ON discussion_agent_runs(package_name, checked_at)")
            connection.executemany(
                "INSERT OR IGNORE INTO tracked_packages(package_name, added_at) VALUES (?, ?)",
                [(name, datetime.now(timezone.utc).isoformat()) for name in STARTER_PACKAGES],
            )
            connection.commit()
        finally:
            connection.close()


@contextmanager
def database():
    connection = connect_db()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def daily_snapshot_loop() -> None:
    # Check at most once per 24 hours, even when the development server reloads.
    while not SCHEDULE_STOP.is_set():
        try:
            now = datetime.now(timezone.utc)
            with database() as connection:
                last_run = connection.execute("SELECT value FROM app_meta WHERE key = 'last_daily_run'").fetchone()
                if last_run:
                    previous = datetime.fromisoformat(last_run[0])
                    seconds_left = 24 * 60 * 60 - (now - previous).total_seconds()
                    if seconds_left > 0:
                        if SCHEDULE_STOP.wait(seconds_left):
                            break
                        continue
                connection.execute(
                    "INSERT OR REPLACE INTO app_meta(key, value) VALUES ('last_daily_run', ?)",
                    (now.isoformat(),),
                )
                packages = [row[0] for row in connection.execute("SELECT package_name FROM tracked_packages").fetchall()]
            for package in packages:
                if SCHEDULE_STOP.is_set():
                    break
                try:
                    package_report(package)
                except Exception as exc:
                    reason = exc.detail if isinstance(exc, HTTPException) else str(exc)
                    print(f"Scheduled check failed for {package}: {reason}")
                time.sleep(1)
        except Exception as exc:
            print(f"Scheduled package check failed: {exc}")
        if SCHEDULE_STOP.wait(24 * 60 * 60):
            break


def fetch_json(url: str) -> Any:
    headers = {"User-Agent": "PackageHealthRadar/0.1", "Accept": "application/vnd.github+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=12, context=ssl.create_default_context(cafile=certifi.where())) as response:
            return __import__("json").load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise HTTPException(status_code=404, detail="Package or repository was not found.") from exc
        if exc.code == 401 and "api.github.com" in url:
            raise HTTPException(status_code=503, detail="GitHub rejected GITHUB_TOKEN. Check that it is a complete, active GitHub token and that it was entered in this terminal.") from exc
        if exc.code == 403:
            raise HTTPException(status_code=503, detail="The data source rate limit was reached. Try again later or configure GITHUB_TOKEN.") from exc
        raise HTTPException(status_code=502, detail=f"A data source returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        host = urllib.parse.urlparse(url).hostname or "data source"
        reason = str(exc.reason).strip() or "connection failed"
        raise HTTPException(status_code=502, detail=f"Could not reach {host}: {reason}") from exc
    except TimeoutError as exc:
        host = urllib.parse.urlparse(url).hostname or "data source"
        raise HTTPException(status_code=502, detail=f"Timed out connecting to {host} after 12 seconds.") from exc


def fetch_github_discussions(repo: str) -> list[dict[str, str]]:
    issues = fetch_json(f"https://api.github.com/repos/{repo}/issues?state=all&sort=updated&per_page=12")
    discussions = []
    for issue in issues:
        if "pull_request" in issue:
            continue
        source_id = f"issue-{issue['number']}"
        body = (issue.get("body") or "").strip()
        text = f"{issue.get('title', '')}\n{body}".strip()
        comments = fetch_json(f"https://api.github.com/repos/{repo}/issues/{issue['number']}/comments?per_page=5") if issue.get("comments", 0) else []
        for comment in comments:
            text += f"\n\nComment by {comment.get('user', {}).get('login', 'unknown')}:\n{(comment.get('body') or '').strip()}"
        text = text[:1600]
        if text:
            discussions.append({"id": source_id, "url": issue.get("html_url", ""), "title": issue.get("title", ""), "text": text})
        if len(discussions) >= 4:
            break

    seen_numbers = {int(item["id"].removeprefix("issue-")) for item in discussions}
    reference_counts = Counter(
        number
        for discussion in discussions
        for number in re.findall(r"(?<![\w/])#(\d{1,7})\b", discussion["text"])
        if int(number) not in seen_numbers
    )
    if reference_counts:
        referenced_number = reference_counts.most_common(1)[0][0]
        try:
            referenced_issue = fetch_json(f"https://api.github.com/repos/{repo}/issues/{referenced_number}")
            if "pull_request" not in referenced_issue:
                body = (referenced_issue.get("body") or "").strip()
                text = f"{referenced_issue.get('title', '')}\n{body}".strip()
                comments = (
                    fetch_json(f"https://api.github.com/repos/{repo}/issues/{referenced_number}/comments?per_page=5")
                    if referenced_issue.get("comments", 0)
                    else []
                )
                for comment in comments:
                    text += f"\n\nComment by {comment.get('user', {}).get('login', 'unknown')}:\n{(comment.get('body') or '').strip()}"
                text = text[:2200]
                if text:
                    discussions.append({
                        "id": f"issue-{referenced_number}",
                        "url": referenced_issue.get("html_url", ""),
                        "title": referenced_issue.get("title", ""),
                        "text": text,
                    })
        except HTTPException:
            pass
    return discussions


def request_llm_findings(discussions: list[dict[str, str]]) -> list[dict[str, str]]:
    provider = os.getenv("LLM_PROVIDER", "groq").lower()
    if provider == "groq":
        api_key = os.getenv("GROQ_API_KEY")
        model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        host = "api.groq.com"
        key_name = "GROQ_API_KEY"
    elif provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
        model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        endpoint = "https://api.openai.com/v1/responses"
        host = "api.openai.com"
        key_name = "OPENAI_API_KEY"
    else:
        raise HTTPException(status_code=500, detail="LLM_PROVIDER must be 'groq' or 'openai'.")
    if not api_key:
        raise HTTPException(status_code=503, detail=f"LLM analysis is not configured. Set {key_name} in the terminal before starting the app.")
    if not discussions:
        return []
    prompt = """Review these public GitHub issue discussions for explicit signs that maintainers may stop maintaining the project, reduce support, deprecate the project, or be unable to respond. Do not infer abandonment from ordinary bug reports, a quiet period, or issue counts. Do not treat deprecation of Python 2, another runtime, or an individual API or feature as deprecation of the project itself. Return only clear evidence found in the text. For every finding, give a short neutral summary, an exact quote copied from the supplied text, its source_id, and confidence (low, medium, high). If there is no explicit evidence, return an empty findings array. Return valid JSON with shape {\"findings\":[{\"summary\":string,\"quote\":string,\"source_id\":string,\"confidence\":string}]} and no other text.\n\nDISCUSSIONS:\n""" + json.dumps(discussions, ensure_ascii=False)
    if provider == "groq":
        payload = json.dumps({
            "model": model,
            "messages": [
                {"role": "user", "content": prompt},
            ],
        }).encode()
    else:
        payload = json.dumps({"model": model, "input": prompt, "store": False}).encode()
    request = urllib.request.Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "PackageHealthRadar/0.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45, context=ssl.create_default_context(cafile=certifi.where())) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        raw_error = exc.read().decode("utf-8", errors="replace").strip()
        try:
            error_body = json.loads(raw_error)
            error = error_body.get("error", {})
            if isinstance(error, dict):
                provider_message = error.get("message", "")
            elif isinstance(error, str):
                provider_message = error
            else:
                provider_message = error_body.get("message", "")
        except (ValueError, AttributeError):
            provider_message = ""
        if exc.code == 401:
            detail = f"{provider.title()} rejected the API key (HTTP 401). Check {key_name}."
            if provider_message:
                detail += f" Provider message: {provider_message}"
            raise HTTPException(status_code=503, detail=detail) from exc
        if exc.code == 403:
            detail = f"{provider.title()} denied access to this model or endpoint (HTTP 403). Check that the key and account can use this API."
            if provider_message:
                detail += f" Provider message: {provider_message}"
            elif raw_error:
                detail += f" Provider response: {raw_error[:500]}"
            raise HTTPException(status_code=503, detail=detail) from exc
        if exc.code == 429:
            raise HTTPException(status_code=503, detail=f"{provider.title()} rate limit reached. Try again later or check your plan limits.") from exc
        raise HTTPException(status_code=502, detail=f"{provider.title()} returned HTTP {exc.code} during discussion analysis.") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach {host}: {getattr(exc, 'reason', 'connection timed out')}") from exc

    if provider == "groq":
        output_text = result.get("choices", [{}])[0].get("message", {}).get("content", "") or ""
    else:
        output_text = "".join(
            part.get("text", "")
            for output in result.get("output", [])
            for part in output.get("content", [])
            if part.get("type") == "output_text"
        )
    try:
        response_body = json.loads(output_text)
        findings = response_body.get("findings", [])
    except (ValueError, AttributeError):
        raise HTTPException(status_code=502, detail="The LLM response could not be read as structured findings.")
    if not isinstance(findings, list) or any(not isinstance(item, dict) for item in findings):
        raise HTTPException(status_code=502, detail="The LLM response findings must be a JSON list of objects.")
    return findings


def validate_findings(
    discussions: list[dict[str, str]], findings: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Keep only findings tied to a supplied source and exact source quote."""
    by_id = {item["id"]: item for item in discussions}
    verified_by_quote = {}
    audit = {
        "raw_findings": len(findings),
        "verified_raw_findings": 0,
        "unsupported_source": 0,
        "unsupported_quote": 0,
        "duplicate_quotes_collapsed": 0,
    }
    for finding in findings:
        if not isinstance(finding, dict):
            audit["unsupported_source"] += 1
            continue
        source = by_id.get(str(finding.get("source_id", "")))
        if not source:
            audit["unsupported_source"] += 1
            continue
        quote_value = finding.get("quote", "")
        quote = quote_value.strip() if isinstance(quote_value, str) else ""
        if not quote or quote not in source["text"]:
            audit["unsupported_quote"] += 1
            continue
        audit["verified_raw_findings"] += 1
        key = re.sub(r"\s+", " ", quote).casefold()
        if key in verified_by_quote:
            audit["duplicate_quotes_collapsed"] += 1
        confidence = finding.get("confidence")
        item = verified_by_quote.setdefault(key, {
            "summary": str(finding.get("summary") or "Maintenance concern mentioned."),
            "quote": quote,
            "confidence": confidence if isinstance(confidence, str) and confidence in {"low", "medium", "high"} else "low",
            "source_url": source["url"],
            "source_title": source["title"],
            "sources": [],
        })
        if not any(existing["url"] == source["url"] for existing in item["sources"]):
            item["sources"].append({"url": source["url"], "title": source["title"]})
    return list(verified_by_quote.values()), audit


def analyze_with_llm(discussions: list[dict[str, str]]) -> list[dict[str, Any]]:
    raw_findings = request_llm_findings(discussions)
    verified_findings, _ = validate_findings(discussions, raw_findings)
    return verified_findings


CURATED_REPOSITORIES = {
    "pycrypto": "pycrypto/pycrypto",
    "nose": "nose-devs/nose",
    "pep8": "PyCQA/pep8",
    "flask-script": "smurfix/flask-script",
    "onedrivesdk": "OneDrive/onedrive-sdk-python",
    "google-generativeai": "google-gemini/deprecated-generative-ai-python",
    "boto": "boto/boto",
    "pyrogram": "pyrogram/pyrogram",
    "gurobipy-stubs": "Gurobi/gurobipy-stubs",
    "typed-ast": "python/typed_ast",
}


def github_repo_from_pypi(info: dict[str, Any], package_name: str | None = None) -> str | None:
    normalized_name = (info.get("name") or package_name or "").lower().replace("_", "-")
    if normalized_name in CURATED_REPOSITORIES:
        return CURATED_REPOSITORIES[normalized_name]
    reserved = {"sponsors", "orgs", "topics", "settings", "login", "features", "marketplace", "pricing", "about", "explore", "collections", "trending", "codespaces", "new"}
    candidates = [info.get("home_page") or ""]
    candidates.extend((info.get("project_urls") or {}).values())
    for candidate in candidates:
        match = re.search(r"github\.com/([^/\s]+)/([^/#?\s]+)", candidate, re.I)
        if match:
            if match.group(1).lower() in reserved:
                continue
            return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    return None


def age_days(value: str | None) -> int | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return max(0, (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).days)
    except (ValueError, TypeError):
        return None


def calculate_risk_score(
    *,
    github_archived: bool,
    pypi_inactive: bool,
    release_age: int | None,
    recent_commits: int,
    stale_pull_requests: int,
    open_pull_requests: int,
    unanswered_stale_issues: int,
    open_issues: int,
) -> tuple[int, str, list[dict[str, Any]]]:
    """Build the transparent heuristic score and its evidence signals."""
    points = 0
    signals = []
    if github_archived or pypi_inactive:
        status_parts = []
        if github_archived:
            status_parts.append("GitHub repository is archived")
        if pypi_inactive:
            status_parts.append("PyPI classifier marks the project inactive")
        points += 60
        signals.append({
            "label": "Published maintenance status",
            "value": " · ".join(status_parts),
            "effect": "raises",
            "detail": "The project has an explicit inactive status. Review the linked repository and package page.",
        })
    else:
        signals.append({
            "label": "Published maintenance status",
            "value": "No inactive status found",
            "effect": "context",
            "detail": "No GitHub archive flag or inactive PyPI classifier was found; this does not prove the project is maintained.",
        })

    if release_age is None:
        signals.append({"label": "Latest release", "value": "No GitHub release found", "effect": "unknown", "detail": "Some projects publish releases only to PyPI."})
    elif release_age > 730:
        points += 40
        signals.append({"label": "Latest release", "value": f"{release_age} days ago", "effect": "raises", "detail": "No GitHub release in over two years."})
    elif release_age > 365:
        points += 25
        signals.append({"label": "Latest release", "value": f"{release_age} days ago", "effect": "raises", "detail": "No GitHub release in over a year."})
    else:
        signals.append({"label": "Latest release", "value": f"{release_age} days ago", "effect": "lowers", "detail": "A release appeared within the last year."})

    if recent_commits == 0:
        points += 35
        effect = "raises"
        detail = "No commits found in the latest 100 commits within the last year."
    elif recent_commits < 5:
        points += 20
        effect = "raises"
        detail = "Fewer than five commits found in the latest 100 commits within the last year."
    elif recent_commits < 20:
        points += 8
        effect = "raises"
        detail = "Commit activity is present but relatively low."
    else:
        effect = "lowers"
        detail = "Regular commit activity was found."
    signals.append({"label": "Commits in last year", "value": recent_commits, "effect": effect, "detail": detail})

    stale_pull_rate = stale_pull_requests / open_pull_requests if open_pull_requests else 0
    if stale_pull_requests >= 3 and stale_pull_rate >= 0.25:
        points += 12
        pr_effect = "raises"
        pr_detail = "At least 25% of open pull requests have not been updated in 90 days. This can indicate a review backlog, but it is a weak clue by itself."
    else:
        pr_effect = "context"
        pr_detail = "Open pull requests without an update for 90 days can suggest review backlog. The count is shown relative to all open pull requests."
    signals.append({
        "label": "Stale open pull requests",
        "value": f"{stale_pull_requests} ({stale_pull_rate:.0%} of open PRs)",
        "effect": pr_effect,
        "detail": pr_detail,
    })

    unanswered_issue_rate = unanswered_stale_issues / open_issues if open_issues else 0
    if unanswered_stale_issues >= 3 and unanswered_issue_rate >= 0.20:
        points += 8
        issue_effect = "raises"
        issue_detail = "At least 20% of open issues have no comments and no update in 90 days. This may indicate a response backlog, but issue priority and context matter."
    else:
        issue_effect = "context"
        issue_detail = "Open issues with no comments and no update for 90 days can suggest a response backlog. The count is shown relative to all open issues."
    signals.append({
        "label": "Unanswered stale issues",
        "value": f"{unanswered_stale_issues} ({unanswered_issue_rate:.0%} of open issues)",
        "effect": issue_effect,
        "detail": issue_detail,
    })
    signals.append({"label": "Open issues", "value": open_issues, "effect": "context", "detail": "Issue count alone is not treated as evidence of abandonment."})

    score = min(100, points)
    level = "High signals" if score >= 60 else "Some signals" if score >= 30 else "Few signals"
    return score, level, signals


@app.get("/")
def home() -> FileResponse:
    return FileResponse(os.path.join(ROOT, "static", "index.html"))


@app.get("/dashboard")
def dashboard() -> FileResponse:
    return FileResponse(os.path.join(ROOT, "static", "dashboard-dist", "index.html"))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/package/{package_name}")
def package_report(package_name: str, _: str = Query(default="", alias="_")) -> dict[str, Any]:
    package_name = package_name.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}", package_name):
        raise HTTPException(status_code=400, detail="Enter a valid package name.")

    encoded = urllib.parse.quote(package_name, safe="")
    pypi = fetch_json(f"https://pypi.org/pypi/{encoded}/json")
    info = pypi.get("info", {})
    repo = github_repo_from_pypi(info, package_name)
    if not repo:
        raise HTTPException(status_code=422, detail="PyPI has no GitHub repository link for this package yet.")

    api_base = f"https://api.github.com/repos/{repo}"
    repository = fetch_json(api_base)
    releases = fetch_json(api_base + "/releases?per_page=1")
    commits = fetch_json(api_base + "/commits?per_page=100")
    stale_cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).date().isoformat()
    stale_query = urllib.parse.urlencode({
        "q": f"repo:{repo} is:pr is:open updated:<{stale_cutoff}",
        "per_page": 1,
    })
    stale_pull_requests = fetch_json("https://api.github.com/search/issues?" + stale_query).get("total_count", 0)
    open_pr_query = urllib.parse.urlencode({
        "q": f"repo:{repo} is:pr is:open",
        "per_page": 1,
    })
    open_pull_requests = fetch_json("https://api.github.com/search/issues?" + open_pr_query).get("total_count", 0)
    unanswered_query = urllib.parse.urlencode({
        "q": f"repo:{repo} is:issue is:open comments:0 updated:<{stale_cutoff}",
        "per_page": 1,
    })
    unanswered_stale_issues = fetch_json("https://api.github.com/search/issues?" + unanswered_query).get("total_count", 0)
    open_issues = max(0, repository.get("open_issues_count", 0) - open_pull_requests)
    github_archived = bool(repository.get("archived"))
    pypi_inactive = "Development Status :: 7 - Inactive" in (info.get("classifiers") or [])
    release_date = releases[0].get("published_at") if releases else None
    release_age = age_days(release_date)
    recent_commits = sum(
        1 for item in commits
        if item.get("commit", {}).get("author", {}).get("date")
        and age_days(item["commit"]["author"]["date"]) is not None
        and age_days(item["commit"]["author"]["date"]) <= 365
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
    with database() as connection:
        connection.execute(
            "INSERT INTO snapshots(package_name, repository, score, level, signals_json, checked_at) VALUES (?, ?, ?, ?, ?, ?)",
            (info.get("name", package_name), repo, score, level, json.dumps(signals), now),
        )
    stale_pr_filter = urllib.parse.quote(f"is:pr is:open updated:<{stale_cutoff}", safe="")
    unanswered_issue_filter = urllib.parse.quote(
        f"is:issue is:open comments:0 updated:<{stale_cutoff}", safe=""
    )
    return {
        "name": info.get("name", package_name),
        "summary": (info.get("summary") or "No package summary available."),
        "version": info.get("version"),
        "score": score,
        "level": level,
        "score_note": "Heuristic indicator; not a validated probability of abandonment.",
        "repository": f"https://github.com/{repo}",
        "pypi_url": f"https://pypi.org/project/{encoded}/",
        "evidence": [
            {"label": "GitHub repository", "url": f"https://github.com/{repo}"},
            {"label": "GitHub releases", "url": f"https://github.com/{repo}/releases"},
            {"label": "GitHub commits", "url": f"https://github.com/{repo}/commits"},
            {"label": "GitHub open pull requests", "url": f"https://github.com/{repo}/pulls"},
            {
                "label": "Pull requests unchanged for 90+ days",
                "url": f"https://github.com/{repo}/pulls?q={stale_pr_filter}",
            },
            {"label": "GitHub issues", "url": f"https://github.com/{repo}/issues"},
            {
                "label": "Unanswered issues unchanged for 90+ days",
                "url": f"https://github.com/{repo}/issues?q={unanswered_issue_filter}",
            },
        ],
        "signals": signals,
        "checked_at": now,
    }


@app.get("/api/history/{package_name}")
def package_history(package_name: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}", package_name):
        raise HTTPException(status_code=400, detail="Enter a valid package name.")
    with database() as connection:
        rows = connection.execute(
            "SELECT score, level, checked_at FROM snapshots WHERE lower(package_name) = lower(?) ORDER BY checked_at DESC LIMIT 30",
            (package_name,),
        ).fetchall()
    return {"package": package_name, "snapshots": [dict(row) for row in reversed(rows)]}


INACTIVITY_PROXY = "At the 12-month outcome check: no GitHub release in the prior 12 months and zero commits in the prior 12 months."


def snapshot_features(signals_json: str) -> dict[str, int | None]:
    signals = json.loads(signals_json)
    by_label = {item.get("label"): item.get("value") for item in signals}
    release_value = by_label.get("Latest release")
    release_match = re.search(r"(\d+)\s+days ago", str(release_value or ""))
    release_days = int(release_match.group(1)) if release_match else None
    commits = by_label.get("Commits in last year")
    open_issues = by_label.get("Open issues")
    return {
        "days_since_release": release_days,
        "commits_last_year": commits if isinstance(commits, int) else None,
        "open_issues": open_issues if isinstance(open_issues, int) else None,
    }


def build_training_rows() -> tuple[list[dict[str, Any]], int, str | None, str | None]:
    with database() as connection:
        rows = connection.execute(
            "SELECT package_name, repository, signals_json, checked_at FROM snapshots ORDER BY lower(package_name), checked_at"
        ).fetchall()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        item = dict(row)
        item["time"] = datetime.fromisoformat(item["checked_at"])
        item["features"] = snapshot_features(item["signals_json"])
        grouped.setdefault(item["package_name"].lower(), []).append(item)

    examples = []
    for package_rows in grouped.values():
        by_month = {}
        for item in package_rows:
            by_month.setdefault(item["time"].strftime("%Y-%m"), item)
        monthly_rows = list(by_month.values())
        for sample in monthly_rows:
            start = sample["time"] + timedelta(days=365)
            end = start + timedelta(days=30)
            outcomes = [item for item in package_rows if start <= item["time"] <= end]
            if not outcomes:
                continue
            outcome = min(outcomes, key=lambda item: item["time"])
            future = outcome["features"]
            if future["days_since_release"] is None or future["commits_last_year"] is None:
                continue
            features = sample["features"]
            examples.append({
                "package_name": sample["package_name"],
                "repository": sample["repository"],
                "observed_at": sample["checked_at"],
                "days_since_release": features["days_since_release"],
                "commits_last_year": features["commits_last_year"],
                "open_issues": features["open_issues"],
                "inactive_proxy_at_12_months": int(future["days_since_release"] >= 365 and future["commits_last_year"] == 0),
                "outcome_checked_at": outcome["checked_at"],
            })
    all_times = [row["checked_at"] for row in rows]
    return examples, len(rows), min(all_times) if all_times else None, max(all_times) if all_times else None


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
    fields = ["package_name", "repository", "observed_at", "days_since_release", "commits_last_year", "open_issues", "inactive_proxy_at_12_months", "outcome_checked_at"]
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(examples)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=package-health-training-data.csv"},
    )


@app.get("/api/tracked")
def tracked_packages() -> dict[str, Any]:
    with database() as connection:
        rows = connection.execute("""
            SELECT t.package_name, t.added_at,
                   (SELECT s.score FROM snapshots s WHERE lower(s.package_name) = lower(t.package_name) ORDER BY s.checked_at DESC LIMIT 1) AS score,
                   (SELECT s.checked_at FROM snapshots s WHERE lower(s.package_name) = lower(t.package_name) ORDER BY s.checked_at DESC LIMIT 1) AS checked_at
            FROM tracked_packages t ORDER BY t.package_name COLLATE NOCASE
        """).fetchall()
        packages = []
        for row in rows:
            item = dict(row)
            recent = connection.execute(
                "SELECT score FROM snapshots WHERE lower(package_name) = lower(?) ORDER BY checked_at DESC LIMIT 2",
                (item["package_name"],),
            ).fetchall()
            item["alert"] = None
            if item["score"] is not None and item["score"] >= 60:
                item["alert"] = "High maintenance risk signals. Review the evidence."
            elif len(recent) > 1:
                increase = recent[0]["score"] - recent[1]["score"]
                if increase >= 20:
                    item["alert"] = f"Risk score rose by {increase} points since the previous check. Review the evidence."
            packages.append(item)
    return {"packages": packages, "checks_run_while_server_is_on": True}


def normalize_distribution_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_name(line: str) -> str | None:
    raw = line.strip()
    if not raw or raw.startswith("#"):
        return None
    egg = re.search(r"(?:#|&)egg=([A-Za-z0-9][A-Za-z0-9._-]*)", raw)
    if egg:
        return normalize_distribution_name(egg.group(1))
    if raw.startswith("-"):
        return None
    # PEP 508 entries start with the distribution name, including direct refs.
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", raw)
    return normalize_distribution_name(match.group(1)) if match else None


def package_names_from_manifest(filename: str, content: str) -> tuple[list[str], int]:
    names = []
    ignored = 0

    def add_requirement(value: Any) -> None:
        nonlocal ignored
        if not isinstance(value, str):
            ignored += 1
            return
        name = requirement_name(value)
        if name:
            names.append(name)
        elif value.strip() and not value.strip().startswith("#"):
            ignored += 1

    if filename.lower().endswith(".toml"):
        try:
            document = tomllib.loads(content)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not read the TOML file: {exc}") from exc

        project = document.get("project", {})
        for requirement in project.get("dependencies", []):
            add_requirement(requirement)
        for group in project.get("optional-dependencies", {}).values():
            for requirement in group:
                add_requirement(requirement)

        poetry = document.get("tool", {}).get("poetry", {})
        poetry_dependencies = [poetry.get("dependencies", {})]
        poetry_dependencies.extend(
            group.get("dependencies", {}) for group in poetry.get("group", {}).values()
        )
        for dependencies in poetry_dependencies:
            for name in dependencies:
                if name.lower() != "python":
                    add_requirement(name)

        dependency_groups = document.get("dependency-groups", {})
        def add_group(group_name: str, visited: set[str]) -> None:
            nonlocal ignored
            if group_name in visited:
                return
            visited.add(group_name)
            for entry in dependency_groups.get(group_name, []):
                if isinstance(entry, str):
                    add_requirement(entry)
                elif isinstance(entry, dict) and isinstance(entry.get("include-group"), str):
                    add_group(entry["include-group"], visited)
                else:
                    ignored += 1
        for group_name in dependency_groups:
            add_group(group_name, set())
    else:
        for line in content.splitlines():
            add_requirement(line.split(" #", 1)[0])

    unique_names = list(dict.fromkeys(names))
    if len(unique_names) > 500:
        raise HTTPException(status_code=400, detail="This manifest contains more than 500 distinct packages.")
    return unique_names, ignored


@app.post("/api/import-manifest")
def import_manifest(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    filename = str(payload.get("filename", "requirements.txt"))
    source_filename = os.path.basename(filename.replace("\\", "/")) or "requirements.txt"
    default_project_name = os.path.splitext(source_filename)[0].replace("_", " ").replace("-", " ").strip()
    project_name = str(payload.get("project_name") or default_project_name).strip()
    content = payload.get("content")
    if not project_name or len(project_name) > 100:
        raise HTTPException(status_code=400, detail="Enter a project name between 1 and 100 characters.")
    if not isinstance(content, str):
        raise HTTPException(status_code=400, detail="The manifest file was empty or could not be read.")
    if len(content) > 1_000_000:
        raise HTTPException(status_code=413, detail="The manifest file is larger than 1 MB.")
    package_names, ignored = package_names_from_manifest(filename, content)
    if not package_names:
        raise HTTPException(status_code=422, detail="No package dependencies were found in that file.")

    added = []
    existing = []
    with database() as connection:
        now = datetime.now(timezone.utc).isoformat()
        connection.execute(
            "INSERT OR IGNORE INTO dependency_projects(name, source_filename, imported_at) VALUES (?, ?, ?)",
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
            dependencies = connection.execute(
                """SELECT d.package_name,
                          (SELECT s.score FROM snapshots s WHERE lower(s.package_name) = lower(d.package_name) ORDER BY s.checked_at DESC LIMIT 1) AS score,
                          (SELECT s.checked_at FROM snapshots s WHERE lower(s.package_name) = lower(d.package_name) ORDER BY s.checked_at DESC LIMIT 1) AS checked_at
                   FROM project_dependencies d WHERE d.project_id = ? ORDER BY lower(d.package_name)""",
                (project["id"],),
            ).fetchall()
            projects.append({
                "name": project["name"],
                "source_filename": project["source_filename"],
                "imported_at": project["imported_at"],
                "dependencies": [dict(item) for item in dependencies],
            })
        unassigned = connection.execute(
            """SELECT t.package_name,
                      (SELECT s.score FROM snapshots s WHERE lower(s.package_name) = lower(t.package_name) ORDER BY s.checked_at DESC LIMIT 1) AS score,
                      (SELECT s.checked_at FROM snapshots s WHERE lower(s.package_name) = lower(t.package_name) ORDER BY s.checked_at DESC LIMIT 1) AS checked_at
               FROM tracked_packages t
               WHERE NOT EXISTS (SELECT 1 FROM project_dependencies d WHERE lower(d.package_name) = lower(t.package_name))
               ORDER BY lower(t.package_name)"""
        ).fetchall()
    return {"projects": projects, "unassigned_packages": [dict(item) for item in unassigned]}


@app.post("/api/package/{package_name}/discussions")
def package_discussion_analysis(package_name: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}", package_name):
        raise HTTPException(status_code=400, detail="Enter a valid package name.")
    encoded = urllib.parse.quote(package_name, safe="")
    pypi = fetch_json(f"https://pypi.org/pypi/{encoded}/json")
    repo = github_repo_from_pypi(pypi.get("info", {}), package_name)
    if not repo:
        raise HTTPException(status_code=422, detail="PyPI has no GitHub repository link for this package yet.")
    discussions = fetch_github_discussions(repo)
    started = time.monotonic()
    agent = run_discussion_agent(repo, discussions, fetch_json)
    findings, audit = validate_findings(agent["discussions"], agent["findings"])
    latency_ms = int((time.monotonic() - started) * 1000)
    provider, model = agent["provider_model"]
    checked_at = datetime.now(timezone.utc).isoformat()
    with database() as connection:
        connection.execute(
            "INSERT INTO discussion_analyses(package_name, repository, discussions_reviewed, findings_json, checked_at) VALUES (?, ?, ?, ?, ?)",
            (pypi.get("info", {}).get("name", package_name), repo, len(agent["discussions"]), json.dumps(findings), checked_at),
        )
        connection.execute(
            "INSERT INTO discussion_agent_runs(package_name, repository, summary, recommendation, tools_json, provider, model, latency_ms, checked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (pypi.get("info", {}).get("name", package_name), repo, agent["summary"], agent["recommendation"], json.dumps(agent["tool_trace"]), provider, model, latency_ms, checked_at),
        )
    return {
        "repository": f"https://github.com/{repo}",
        "discussions_reviewed": len(agent["discussions"]),
        "findings": findings,
        "assessment": agent["summary"],
        "recommendation": agent["recommendation"],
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
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}", package_name):
        raise HTTPException(status_code=400, detail="Enter a valid package name.")
    with database() as connection:
        rows = connection.execute(
            "SELECT a.id, a.discussions_reviewed, a.findings_json, a.checked_at, r.summary, r.recommendation, r.tools_json, r.provider, r.model, r.latency_ms FROM discussion_analyses a LEFT JOIN discussion_agent_runs r ON lower(a.package_name) = lower(r.package_name) AND a.checked_at = r.checked_at WHERE lower(a.package_name) = lower(?) ORDER BY a.checked_at DESC LIMIT 10",
            (package_name,),
        ).fetchall()
    analyses = [
        {"id": row["id"], "discussions_reviewed": row["discussions_reviewed"], "findings": json.loads(row["findings_json"]), "checked_at": row["checked_at"], "assessment": row["summary"], "recommendation": row["recommendation"], "tool_trace": json.loads(row["tools_json"]) if row["tools_json"] else [], "provider": row["provider"], "model": row["model"], "latency_ms": row["latency_ms"]}
        for row in rows
    ]
    return {"package": package_name, "analyses": analyses}


@app.post("/api/tracked/{package_name}")
def add_tracked_package(package_name: str) -> dict[str, str]:
    package_name = package_name.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}", package_name):
        raise HTTPException(status_code=400, detail="Enter a valid package name.")
    with database() as connection:
        connection.execute(
            "INSERT OR IGNORE INTO tracked_packages(package_name, added_at) VALUES (?, ?)",
            (package_name, datetime.now(timezone.utc).isoformat()),
        )
    return {"package_name": package_name, "status": "tracked"}


@app.delete("/api/tracked/{package_name}")
def remove_tracked_package(package_name: str) -> dict[str, str]:
    with database() as connection:
        connection.execute("DELETE FROM project_dependencies WHERE lower(package_name) = lower(?)", (package_name,))
        connection.execute("DELETE FROM tracked_packages WHERE lower(package_name) = lower(?)", (package_name,))
    return {"package_name": package_name, "status": "removed"}
