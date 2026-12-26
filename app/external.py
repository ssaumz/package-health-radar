"""Public PyPI and GitHub API helpers."""

from __future__ import annotations

import json
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from typing import Any

import certifi
from fastapi import HTTPException

from app.config import CURATED_REPOSITORIES

RESERVED_GITHUB_OWNERS = {
    "sponsors", "orgs", "topics", "settings", "login", "features",
    "marketplace", "pricing", "about", "explore", "collections",
    "trending", "codespaces", "new",
}


def fetch_json(url: str) -> Any:
    headers = {
        "User-Agent": "PackageHealthRadar/0.1",
        "Accept": "application/vnd.github+json",
    }
    token = os.getenv("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(
            request,
            timeout=12,
            context=ssl.create_default_context(cafile=certifi.where()),
        ) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise HTTPException(
                status_code=404, detail="Package or repository was not found."
            ) from exc
        if exc.code == 401 and "api.github.com" in url:
            raise HTTPException(
                status_code=503,
                detail="GitHub rejected GITHUB_TOKEN. Check that it is a complete, active GitHub token and that it was entered in this terminal.",
            ) from exc
        if exc.code == 403:
            raise HTTPException(
                status_code=503,
                detail="The data source rate limit was reached. Try again later or configure GITHUB_TOKEN.",
            ) from exc
        raise HTTPException(
            status_code=502, detail=f"A data source returned HTTP {exc.code}."
        ) from exc
    except urllib.error.URLError as exc:
        host = urllib.parse.urlparse(url).hostname or "data source"
        reason = str(exc.reason).strip() or "connection failed"
        raise HTTPException(
            status_code=502, detail=f"Could not reach {host}: {reason}"
        ) from exc
    except TimeoutError as exc:
        host = urllib.parse.urlparse(url).hostname or "data source"
        raise HTTPException(
            status_code=502,
            detail=f"Timed out connecting to {host} after 12 seconds.",
        ) from exc


def github_repo_from_pypi(info: dict[str, Any], package_name: str | None = None) -> str | None:
    normalized_name = (info.get("name") or package_name or "").lower().replace("_", "-")
    if normalized_name in CURATED_REPOSITORIES:
        return CURATED_REPOSITORIES[normalized_name]
    candidates = [info.get("home_page") or ""]
    candidates.extend((info.get("project_urls") or {}).values())
    for candidate in candidates:
        match = re.search(r"github\.com/([^/\s]+)/([^/#?\s]+)", candidate, re.I)
        if match:
            if match.group(1).lower() in RESERVED_GITHUB_OWNERS:
                continue
            return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    return None


def fetch_github_discussions(repo: str) -> list[dict[str, str]]:
    issues = fetch_json(
        f"https://api.github.com/repos/{repo}/issues?state=all&sort=updated&per_page=12"
    )
    discussions: list[dict[str, str]] = []
    for issue in issues:
        if "pull_request" in issue:
            continue
        source_id = f"issue-{issue['number']}"
        body = (issue.get("body") or "").strip()
        text = f"{issue.get('title', '')}\n{body}".strip()
        comments = (
            fetch_json(
                f"https://api.github.com/repos/{repo}/issues/{issue['number']}/comments?per_page=5"
            )
            if issue.get("comments", 0)
            else []
        )
        for comment in comments:
            text += (
                f"\n\nComment by {comment.get('user', {}).get('login', 'unknown')}:\n"
                f"{(comment.get('body') or '').strip()}"
            )
        text = text[:1600]
        if text:
            discussions.append({
                "id": source_id,
                "url": issue.get("html_url", ""),
                "title": issue.get("title", ""),
                "text": text,
            })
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
            referenced_issue = fetch_json(
                f"https://api.github.com/repos/{repo}/issues/{referenced_number}"
            )
            if "pull_request" not in referenced_issue:
                body = (referenced_issue.get("body") or "").strip()
                text = f"{referenced_issue.get('title', '')}\n{body}".strip()
                comments = (
                    fetch_json(
                        f"https://api.github.com/repos/{repo}/issues/{referenced_number}/comments?per_page=5"
                    )
                    if referenced_issue.get("comments", 0)
                    else []
                )
                for comment in comments:
                    text += (
                        f"\n\nComment by {comment.get('user', {}).get('login', 'unknown')}:\n"
                        f"{(comment.get('body') or '').strip()}"
                    )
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
