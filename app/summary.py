"""Server-side safeguard for the investigation summary.

The model writes the summary, so it can claim things no verified quote supports.
The discussion sentence is therefore rebuilt from verified findings alone, and the
other model sentences are only ever kept or removed, never trusted for attribution.
"""

from __future__ import annotations

import re
from typing import Any

MAINTAINER_ROLES = {"OWNER", "MEMBER", "COLLABORATOR"}  # as in docs/maintenance-outcome-definition.md
NO_EVIDENCE = "Discussion evidence: No verified discussion evidence was found."
MAX_QUOTES = 3
MAX_QUOTE_CHARS = 160
MAX_SECTION_CHARS = 400

_LABELS = re.compile(r"(Repository metadata|Discussion evidence|Inference)\s*:", re.IGNORECASE)
# Wording that reports what someone said. Deliberately broad: removing is the safe mistake.
_ATTRIBUTION = re.compile(
    r"\b(?:maintainers?|owners?|authors?|contributors?|collaborators?|members?|stated|states|said|says|"
    r"wrote|writes|according to|announc\w*|confirm\w*|acknowledg\w*|declar\w*|report\w*|comment\w*|"
    r"mention\w*|quot\w*|discussions?|threads?)\b|\bissue[-\s]?#?\d|#\d|[\"“”]",
    re.IGNORECASE,
)


def _own_words(text: str) -> str:
    """Drop Markdown blockquote lines: they repeat what somebody else wrote."""
    return "\n".join("" if line.lstrip().startswith(">") else line for line in text.splitlines())


def _authorship(discussion: dict[str, Any], quote: str) -> str:
    """"maintainer", "other" or "unknown", from GitHub's author_association only."""
    thread = discussion.get("thread")
    if not thread:
        return "unknown"
    wanted = quote.replace("\r\n", "\n")
    passages = [(thread.get("author_association"), thread.get("body", ""))]
    passages += [(role, body) for _, role, body in thread.get("comments", [])]
    roles = {role for role, body in passages if wanted in _own_words(body).replace("\r\n", "\n")}
    if roles & MAINTAINER_ROLES:
        return "maintainer"
    if roles and not roles & {None, "UNKNOWN"}:
        return "other"
    return "unknown"


def _describe(finding: dict[str, Any], by_url: dict[str, dict[str, Any]]) -> str:
    quote = finding["quote"]
    sources: dict[str, list[str]] = {}
    for source in finding.get("sources") or [{"url": finding.get("source_url", "")}]:
        discussion = by_url.get(source["url"])
        if discussion:
            label = "#" + discussion["id"].removeprefix("issue-")
            sources.setdefault(_authorship(discussion, quote), []).append(label)
    if "maintainer" in sources:
        where, who = sources["maintainer"], "written by a repository maintainer"
    elif "other" in sources and "unknown" not in sources:
        where, who = sources["other"], "written by a commenter without a maintainer role"
    else:
        where, who = [label for labels in sources.values() for label in labels], "author role not established"

    shown = " ".join(quote.splitlines())
    if len(shown) > MAX_QUOTE_CHARS:
        shown = shown[:MAX_QUOTE_CHARS].rstrip() + "…"
    location = f"issue {', '.join(where[:3])}, " if where else ""
    return f"“{shown}” ({location}{who})"


def discussion_sentence(findings: list[dict[str, Any]], discussions: list[dict[str, Any]]) -> str:
    """One sentence built only from verified findings; the model's claim text is never used."""
    if not findings:
        return NO_EVIDENCE
    by_url = {item["url"]: item for item in discussions}
    parts = [_describe(finding, by_url) for finding in findings[:MAX_QUOTES]]
    extra = len(findings) - MAX_QUOTES
    if extra > 0:
        parts.append(f"{extra} more listed below")
    return f"Discussion evidence: verified quotes include {'; '.join(parts)}."


def _model_sections(summary: str) -> dict[str, str]:
    """Labelled sections of the model summary; unlabelled text is discarded."""
    pieces = _LABELS.split(summary)
    sections: dict[str, str] = {}
    for label, text in zip(pieces[1::2], pieces[2::2]):
        sections.setdefault(label.lower(), text.strip())
    return sections


def build_summary(
    model_summary: str,
    findings: list[dict[str, Any]],
    audit: dict[str, int],
    discussions: list[dict[str, Any]],
) -> str:
    """`findings` must be the output of validate_findings, never the raw model list."""
    sections = _model_sections(model_summary)

    def kept(name: str) -> str:
        text = sections.get(name, "")
        return "" if len(text) > MAX_SECTION_CHARS or _ATTRIBUTION.search(text) else text

    parts = []
    if metadata := kept("repository metadata"):
        parts.append(f"Repository metadata: {metadata}")
    parts.append(discussion_sentence(findings, discussions))
    # An inference may rest on a quote that failed verification, so it goes if any did.
    rejected = audit["unsupported_source"] + audit["unsupported_quote"]
    if not rejected and (inference := kept("inference")):
        parts.append(f"Inference: {inference}")
    return " ".join(parts)
