"""Public PyPI and GitHub API helpers."""

from __future__ import annotations

import http.client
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

from app import github
from app.config import CURATED_REPOSITORIES

RESERVED_GITHUB_OWNERS = {
    "sponsors", "orgs", "topics", "settings", "login", "features",
    "marketplace", "pricing", "about", "explore", "collections",
    "trending", "codespaces", "new",
}


def fetch_json(url: str) -> Any:
    if urllib.parse.urlparse(url).hostname != "api.github.com":
        return _open(url, {})[0]
    cached = github.cache()
    if cached is not None and url in cached:
        return cached[url]
    result = _fetch_github(url)
    if cached is not None:
        cached[url] = result
    return result


def _open(url: str, extra_headers: dict[str, str]) -> tuple[Any, Any]:
    """One request. HTTPError is passed through for the caller to classify."""
    headers = {
        "User-Agent": "PackageHealthRadar/0.1",
        "Accept": "application/vnd.github+json",
        **extra_headers,
    }
    request = urllib.request.Request(url, headers=headers)
    host = urllib.parse.urlparse(url).hostname or "data source"
    try:
        with urllib.request.urlopen(
            request,
            timeout=12,
            context=ssl.create_default_context(cafile=certifi.where()),
        ) as response:
            return json.load(response), getattr(response, "headers", None)
    except urllib.error.HTTPError as exc:
        if host == "api.github.com":
            raise
        exc.close()
        raise _status_error(exc) from exc
    except urllib.error.URLError as exc:
        reason = str(exc.reason).strip() or "connection failed"
        raise _Transient(f"Could not reach {host}: {reason}") from exc
    except TimeoutError as exc:
        raise _Transient(f"Timed out connecting to {host} after 12 seconds.") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise _Transient(f"The connection to {host} was interrupted.") from exc
    except ValueError as exc:
        raise _Transient(f"{host} returned a response that could not be read.") from exc


class _Transient(HTTPException):
    """A failure that may not happen again."""

    def __init__(self, detail: str) -> None:
        super().__init__(status_code=502, detail=detail)


def _status_error(exc: urllib.error.HTTPError) -> HTTPException:
    if exc.code == 404:
        return HTTPException(status_code=404, detail="Package or repository was not found.")
    return HTTPException(status_code=502, detail=f"A data source returned HTTP {exc.code}.")


def _fetch_github(url: str) -> Any:
    token = os.getenv("GITHUB_TOKEN")
    authorization = {"Authorization": f"Bearer {token}"} if token else {}
    coordinator = github.coordinator
    resource = github.resource_for(url)
    for attempt in range(github.MAX_RETRIES + 1):
        last = attempt == github.MAX_RETRIES
        try:
            with coordinator.turn(resource):
                result, headers = _open(url, authorization)
        except urllib.error.HTTPError as exc:
            headers = exc.headers if exc.headers is not None else {}
            try:
                message = exc.read().decode("utf-8", errors="replace")[:500]
            except (OSError, AttributeError, ValueError):
                message = ""
            exc.close()
            coordinator.observe(resource, headers)
            delay = coordinator.rate_limit_delay(exc.code, headers, message)
            if delay is not None:
                github.logger.warning("GitHub rate limit (HTTP %s), %s budget, wait %.0fs", exc.code, resource, delay)
                if last:
                    raise github.GitHubRateLimited(delay) from exc
                continue  # the next turn waits, or gives up if the wait is too long
            if exc.code == 401:
                raise HTTPException(
                    status_code=503,
                    detail="GitHub rejected GITHUB_TOKEN. Check that it is a complete, active GitHub token.",
                ) from exc
            if exc.code == 403:
                raise HTTPException(status_code=502, detail="GitHub refused access to this resource.") from exc
            if exc.code not in github.TRANSIENT_STATUSES or last:
                raise _status_error(exc) from exc
        except _Transient:
            if last:
                raise
        else:
            coordinator.observe(resource, headers or {})
            coordinator.succeeded()
            return result
        coordinator.backoff(attempt)
    raise AssertionError("unreachable")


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


# Issue list, up to 4 comment pages, and one referenced issue with its comments.
MAX_DISCUSSION_REQUESTS = 7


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
        except github.GitHubRateLimited:
            raise  # stop here rather than go on to spend a model call
        except HTTPException:
            pass
    return discussions
