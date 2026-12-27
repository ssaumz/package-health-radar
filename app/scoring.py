"""Transparent heuristic maintenance risk scoring and evidence link builders."""

from __future__ import annotations

import urllib.parse
from datetime import datetime, timezone
from typing import Any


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
    """Build the transparent heuristic score and its evidence signals.

    Each signal carries the points it added. The score is their sum, capped at 100.
    """
    points = 0
    signals: list[dict[str, Any]] = []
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
            "points": 60,
            "detail": "The project has an explicit inactive status. Review the linked repository and package page.",
        })
    else:
        signals.append({
            "label": "Published maintenance status",
            "value": "No inactive status found",
            "effect": "context",
            "points": 0,
            "detail": "No GitHub archive flag or inactive PyPI classifier was found; this does not prove the project is maintained.",
        })

    if release_age is None:
        signals.append({
            "label": "Latest release",
            "value": "No GitHub release found",
            "effect": "unknown",
            "points": 0,
            "detail": "Some projects publish releases only to PyPI.",
        })
    elif release_age > 730:
        points += 40
        signals.append({
            "label": "Latest release",
            "value": f"{release_age} days ago",
            "effect": "raises",
            "points": 40,
            "detail": "No GitHub release in over two years.",
        })
    elif release_age > 365:
        points += 25
        signals.append({
            "label": "Latest release",
            "value": f"{release_age} days ago",
            "effect": "raises",
            "points": 25,
            "detail": "No GitHub release in over a year.",
        })
    else:
        signals.append({
            "label": "Latest release",
            "value": f"{release_age} days ago",
            "effect": "lowers",
            "points": 0,
            "detail": "A release appeared within the last year.",
        })

    commit_points = 0
    if recent_commits == 0:
        commit_points = 35
        effect = "raises"
        detail = "No commits found in the latest 100 commits within the last year."
    elif recent_commits < 5:
        commit_points = 20
        effect = "raises"
        detail = "Fewer than five commits found in the latest 100 commits within the last year."
    elif recent_commits < 20:
        commit_points = 8
        effect = "raises"
        detail = "Commit activity is present but relatively low."
    else:
        effect = "lowers"
        detail = "Regular commit activity was found."
    points += commit_points
    signals.append({
        "label": "Commits in last year",
        "value": recent_commits,
        "effect": effect,
        "points": commit_points,
        "detail": detail,
    })

    stale_pull_rate = stale_pull_requests / open_pull_requests if open_pull_requests else 0
    if stale_pull_requests >= 3 and stale_pull_rate >= 0.25:
        pr_points = 12
        pr_effect = "raises"
        pr_detail = "At least 25% of open pull requests have not been updated in 90 days. This can indicate a review backlog, but it is a weak clue by itself."
    else:
        pr_points = 0
        pr_effect = "context"
        pr_detail = "Open pull requests without an update for 90 days can suggest review backlog. The count is shown relative to all open pull requests."
    points += pr_points
    signals.append({
        "label": "Stale open pull requests",
        "value": f"{stale_pull_requests} ({stale_pull_rate:.0%} of open PRs)",
        "effect": pr_effect,
        "points": pr_points,
        "detail": pr_detail,
    })

    unanswered_issue_rate = unanswered_stale_issues / open_issues if open_issues else 0
    if unanswered_stale_issues >= 3 and unanswered_issue_rate >= 0.20:
        issue_points = 8
        issue_effect = "raises"
        issue_detail = "At least 20% of open issues have no comments and no update in 90 days. This may indicate a response backlog, but issue priority and context matter."
    else:
        issue_points = 0
        issue_effect = "context"
        issue_detail = "Open issues with no comments and no update for 90 days can suggest a response backlog. The count is shown relative to all open issues."
    points += issue_points
    signals.append({
        "label": "Unanswered stale issues",
        "value": f"{unanswered_stale_issues} ({unanswered_issue_rate:.0%} of open issues)",
        "effect": issue_effect,
        "points": issue_points,
        "detail": issue_detail,
    })
    signals.append({
        "label": "Open issues",
        "value": open_issues,
        "effect": "context",
        "points": 0,
        "detail": "Issue count alone is not treated as evidence of abandonment.",
    })

    score = min(100, points)
    level = "High signals" if score >= 60 else "Some signals" if score >= 30 else "Few signals"
    return score, level, signals


def build_evidence_links(repo: str, encoded: str, stale_cutoff: str) -> list[dict[str, str]]:
    stale_pr_filter = urllib.parse.quote(f"is:pr is:open updated:<{stale_cutoff}", safe="")
    unanswered_issue_filter = urllib.parse.quote(
        f"is:issue is:open comments:0 updated:<{stale_cutoff}", safe=""
    )
    return [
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
    ]


def package_alert(score: int | None, previous_score: int | None) -> str | None:
    if score is not None and score >= 60:
        return "High maintenance risk signals. Review the evidence."
    if score is not None and previous_score is not None:
        increase = score - previous_score
        if increase >= 20:
            return f"Risk score rose by {increase} points since the previous check. Review the evidence."
    return None
