"""Write the dashboard's bundled SAMPLE data.

Every package is fictional, so nothing here can be mistaken for a claim about a real
project. Scores, signals, summaries, headlines and recommendations are produced by
the application's own code, so the demo behaves like the real thing.

    python scripts/build_demo_data.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.discussions import validate_findings  # noqa: E402
from app.report import build_report  # noqa: E402
from app.safeguards import decide_recommendation, neutral_headlines  # noqa: E402
from app.scoring import calculate_risk_score, package_alert  # noqa: E402
from app.summary import build_summary  # noqa: E402

OUTPUT = ROOT / "frontend" / "src" / "demo" / "data.json"
AS_OF = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)  # fixed: samples are not "fresh"
STABLE = "Development Status :: 5 - Production/Stable"

# (archived, days since release, commits last year, stale PRs, open PRs, unanswered, open issues)
HEALTHY = (False, 30, 90, 1, 20, 2, 60)
PACKAGES = {
    "demo-legacy-sdk": ("A retired vendor SDK", [
        (False, 420, 14, 3, 14, 4, 60), (False, 560, 9, 6, 14, 9, 62), (False, 700, 4, 9, 15, 14, 66),
        (False, 800, 1, 11, 15, 22, 68), (True, 940, 0, 14, 16, 30, 70)]),
    "demo-old-orm": ("An ageing object-relational mapper", [
        (False, 700, 3, 5, 18, 6, 80), (False, 790, 1, 8, 18, 9, 84), (False, 900, 0, 12, 20, 12, 88)]),
    "demo-flask-plugin": ("A web framework extension", [
        (False, 300, 22, 1, 9, 2, 30), (False, 420, 9, 2, 9, 3, 31), (False, 800, 3, 2, 10, 2, 33)]),
    "demo-cli-kit": ("A command-line toolkit", [
        (False, 200, 25, 1, 12, 1, 40), (False, 400, 11, 2, 12, 3, 42), (False, 500, 3, 2, 12, 4, 45)]),
    "demo-image-utils": ("Image helpers", [
        (False, 390, 45, 2, 12, 3, 50), (False, 420, 34, 8, 20, 4, 55)]),
    "demo-yaml-tools": ("YAML parsing tools", [(False, 380, 30, 1, 8, 1, 25), (False, 400, 12, 1, 8, 1, 26)]),
    "demo-auth-helper": ("Authentication helpers", [(False, 90, 15, 0, 6, 1, 18), (False, 150, 4, 1, 6, 1, 20)]),
    "demo-web-framework": ("A popular web framework", [HEALTHY, (False, 20, 100, 18, 60, 8, 150)]),
    "demo-test-runner": ("A test runner", [(False, 380, 14, 2, 18, 3, 66), (False, 20, 19, 2, 20, 3, 70)]),
    "demo-http-client": ("An HTTP client", [HEALTHY, HEALTHY, HEALTHY, (False, 14, 100, 2, 25, 3, 90)]),
    "demo-data-frame": ("A data analysis library", [HEALTHY, (False, 45, 100, 6, 80, 10, 400)]),
}
UNCHECKED = "demo-new-dependency"
PROJECTS = {
    "Sample: Billing API": ("requirements.txt", [
        "demo-legacy-sdk", "demo-flask-plugin", "demo-http-client", "demo-web-framework", "demo-auth-helper",
        UNCHECKED]),
    "Sample: Data pipeline": ("pyproject.toml", [
        "demo-old-orm", "demo-data-frame", "demo-yaml-tools", "demo-http-client"]),
}

# Fictional discussions: (package, issue number, title, author role, text, quoted passage or None)
DISCUSSIONS = [
    ("demo-legacy-sdk", 41, "Is this SDK still supported?", "OWNER",
     "This project is no longer maintained. Please move to the replacement client.",
     "This project is no longer maintained."),
    ("demo-cli-kit", 12, "Release plans for next year?", "NONE",
     "Is this project still maintained? The last release was a while ago.",
     "Is this project still maintained?"),
    ("demo-http-client", 88, "Timeout handling on slow networks", "MEMBER",
     "Thanks for the report. A fix is merged and will ship in the next release.", None),
]

EXPLANATIONS = {
    "demo-legacy-sdk": "A user asks whether the software development kit (SDK) is still supported, and the reply points to a replacement.",
    "demo-cli-kit": "A user asks about plans for future releases because none has appeared for a while.",
}


def repository(name: str) -> str:
    return f"https://example.com/sample/{name}"


def iso(days_ago: int) -> str:
    return (AS_OF - timedelta(days=days_ago)).isoformat()


# Each sample link names an invented page that the demo shows itself; nothing opens on the web.
SOURCES = {
    "GitHub repository": "repository", "GitHub releases": "releases", "GitHub commits": "commits",
    "Pull requests unchanged for 90+ days": "stale-pulls",
    "Unanswered issues unchanged for 90+ days": "unanswered-issues", "GitHub issues": "issues",
}
COMMITS = ["Fix a typo in the changelog", "Update the CI image", "Handle empty responses"]
PULLS = ["Support Python 3.14", "Fix a race in the retry logic", "Add type hints to the public API"]
ISSUES = ["Install fails on Windows", "Docs example raises TypeError", "How do I configure a proxy?"]


def evidence(name: str) -> list[dict[str, str]]:
    return [{"label": label, "url": f"{repository(name)}#{key}"} for label, key in SOURCES.items()]


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def sources(name: str, summary: str, inputs: tuple) -> dict[str, dict]:
    """The invented pages behind a report's links. Their figures are the scoring inputs."""
    archived, release, commits, stale, open_prs, unanswered, issues = inputs

    def backlog(titles: list[str], count: int) -> list[dict]:
        return [{"title": title, "date": iso(95 + 60 * i), "note": "Last updated"}
                for i, title in enumerate(titles[:count])]

    gap = 330 // max(commits, 3)
    return {
        "repository": {
            "title": name, "summary": f"{summary}. " + (
                "The owner has archived this repository. It is read-only." if archived else "Not archived."),
            "items": []},
        "releases": {
            "title": "Releases", "summary": f"The latest release was {plural(release, 'day')} before this check.",
            "items": [{"title": version, "date": iso(release + 130 * i), "note": "Released"}
                      for i, version in enumerate(["1.0.0", "0.9.0", "0.8.0"])]},
        "commits": {
            "title": "Commits", "summary": (
                "No commits in the last year." if not commits else
                "At least 100 commits in the last year." if commits >= 100 else
                f"{plural(commits, 'commit')} in the last year."),
            "items": [{"title": title, "date": iso(12 + gap * i), "note": "Committed"}
                      for i, title in enumerate(COMMITS[:commits])]},
        "stale-pulls": {
            "title": "Pull requests unchanged for 90+ days",
            "summary": f"{stale} of {plural(open_prs, 'open pull request')}.", "items": backlog(PULLS, stale)},
        "unanswered-issues": {
            "title": "Unanswered issues unchanged for 90+ days",
            "summary": f"{unanswered} of {plural(issues, 'open issue')}, with no comments.",
            "items": backlog(ISSUES, unanswered)},
        "issues": {"title": "Open issues", "summary": f"{plural(issues, 'open issue')}.", "items": []},
    }


def build() -> dict:
    reports, history, rows, pages = {}, {}, {}, {}
    for name, (summary, checks) in PACKAGES.items():
        points = []
        for index, inputs in enumerate(checks):
            archived, release, commits, stale, open_prs, unanswered, issues = inputs
            score, level, signals = calculate_risk_score(
                github_archived=archived, pypi_inactive=False, release_age=release, recent_commits=commits,
                stale_pull_requests=stale, open_pull_requests=open_prs,
                unanswered_stale_issues=unanswered, open_issues=issues)
            points.append({"score": score, "level": level, "checked_at": iso((len(checks) - 1 - index) * 30)})
        latest, previous = points[-1], points[-2]
        history[name] = points
        pages[name] = sources(name, summary, checks[-1])
        rows[name] = {
            "package_name": name, "repository": f"sample/{name}", "score": latest["score"],
            "previous_score": previous["score"], "score_delta": latest["score"] - previous["score"],
            "level": latest["level"], "checked_at": latest["checked_at"],
            "alert": package_alert(latest["score"], previous["score"]), "added_at": iso(200),
        }
        reports[name] = {
            "name": name, "summary": f"SAMPLE DATA. {summary}, invented for this demo.", "version": "1.0.0",
            "score": latest["score"], "level": latest["level"],
            "score_note": "Sample score, calculated by the real scoring rules from invented inputs.",
            "repository": repository(name), "evidence": evidence(name), "signals": signals,
            "checked_at": latest["checked_at"], "cached": False,
        }
    rows[UNCHECKED] = {
        "package_name": UNCHECKED, "repository": None, "score": None, "previous_score": None,
        "score_delta": None, "level": None, "checked_at": None, "alert": None, "added_at": iso(1),
    }

    investigations = {}
    for name, number, title, role, text, quote in DISCUSSIONS:
        repo = f"sample/{name}"
        url = f"{repository(name)}/issues/{number}"
        discussion = {
            "id": f"issue-{number}", "url": url, "title": title, "text": text,
            "thread": {"title": title, "body": "", "author_association": "NONE",
                       "comments": [("sample-user", role, text)]},
        }
        raw = [{"summary": "", "quote": quote, "source_id": discussion["id"], "confidence": "high",
                "explanation": EXPLANATIONS[name]}] if quote else []
        findings, audit = validate_findings([discussion], raw)
        pages[name][f"issue-{number}"] = {
            "title": title, "summary": f"Issue #{number}", "items": [],
            "thread": {"role": role, "text": text, "quote": quote},
        }
        assessment = build_summary("", findings, audit, [discussion])
        findings = neutral_headlines(findings, [discussion], repo)
        archived = PACKAGES[name][1][-1][0]
        proposed = "review_alternatives" if archived else "keep_watching" if quote else "no_clear_concern"
        recommendation = decide_recommendation(
            proposed, archived=archived, classifiers=[STABLE], findings=findings,
            discussions=[discussion], repo=repo)
        investigations[name] = [{
            "id": number, "repository": repository(name), "discussions_reviewed": 1, "findings": findings,
            "assessment": f"SAMPLE investigation. {assessment}",
            "recommendation": recommendation,
            "report": build_report(findings, 1, recommendation),
            "tool_trace": [], "provider": None, "model": None, "latency_ms": None, "checked_at": iso(0),
        }]

    projects, assigned = [], set()
    for title, (filename, names) in PROJECTS.items():
        assigned.update(names)
        projects.append({"name": title, "source_filename": filename, "imported_at": iso(200),
                         "dependencies": [rows[n] for n in sorted(names)]})
    return {
        "notice": "SAMPLE DATA: fictional packages. Generated by scripts/build_demo_data.py.",
        "tracked": [rows[n] for n in sorted(rows)],
        "projects": projects,
        "unassigned": [rows[n] for n in sorted(rows) if n not in assigned],
        "reports": reports,
        "history": history,
        "investigations": investigations,
        "sources": pages,
        "status": {
            "status": "demo", "llm_provider": "none", "llm_configured": False, "llm_model": "",
            "github_token_configured": False, "last_daily_run": None, "tracked_count": len(rows),
            "checked_count": len(rows) - 1, "project_count": len(projects),
            "snapshot_count": sum(len(h) for h in history.values()),
            "discussion_review_count": len(investigations),
        },
        "dataset": {
            "labeled_examples": 0, "snapshots": sum(len(h) for h in history.values()),
            "first_snapshot": min(h[0]["checked_at"] for h in history.values()), "last_snapshot": iso(0),
            "inactivity_proxy": "SAMPLE: no release and no commits in the 12 months before the outcome check.",
            "note": "Sample figures. Real datasets are built by running the app and the research scripts.",
        },
        "research": {
            "historical_backfill": {"available": False, "rows": 0, "packages": 0, "documented_events": 0},
            "top_pypi_cohort": {"available": False, "packages": 0, "monthly_rows": 0, "cohort_size": 250},
            "discussion_benchmark": {"available": False},
            "lightgbm_predictions_rows": 0,
        },
    }


def render() -> str:
    return json.dumps(build(), indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(render(), encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
