"""The readable investigation report, built by rules from verified findings only.

Nothing here is written by the model, so the summary and recommendation cannot claim
more than the quotes and repository facts support.
"""

from __future__ import annotations

from typing import Any

from app.safeguards import REVIEW, NO_CONCERN

CONCERN = "concern"
QUESTION = "question"
API_CHANGE = "api_change"
DISCUSSION = "discussion"


def _quotes(count: int, singular: str, plural: str) -> str:
    return f"1 verified quote {singular}" if count == 1 else f"{count} verified quotes {plural}"


def build_report(findings: list[dict[str, Any]], reviewed: int, recommendation: str | None) -> dict[str, str]:
    counts = {kind: 0 for kind in (CONCERN, QUESTION, API_CHANGE, DISCUSSION)}
    for finding in findings:
        kind = finding.get("category")
        counts[kind if kind in counts else DISCUSSION] += 1

    sentences = [f"The investigator read {reviewed} issue thread{'' if reviewed == 1 else 's'}."]
    if counts[CONCERN]:
        sentences.append(_quotes(counts[CONCERN], "states", "state") + " a concern about the project itself. Check who wrote it.")
    if counts[QUESTION]:
        sentences.append(_quotes(counts[QUESTION], "raises or discusses", "raise or discuss")
                         + " maintenance. That alone does not show the project is unmaintained.")
    if counts[API_CHANGE]:
        sentences.append(_quotes(counts[API_CHANGE], "is", "are")
                         + " about changes or deprecations of features. These are normal in a developed library and are not a maintenance risk by themselves.")
    if counts[DISCUSSION]:
        sentences.append(_quotes(counts[DISCUSSION], "does", "do") + " not state a maintenance concern.")
    if not findings:
        sentences.append("No verified quote expresses a maintenance concern. That is not proof there is none: only some threads were read.")

    if counts[CONCERN]:
        headline = "A maintenance concern is stated"
    elif counts[QUESTION]:
        headline = "Open questions about maintenance"
    elif counts[API_CHANGE]:
        headline = "Feature changes are being discussed"
    elif recommendation == NO_CONCERN:
        headline = "No maintenance concern found in the threads read"
    else:
        headline = "Not enough evidence to draw a conclusion"

    if recommendation == REVIEW:
        action = "Consider alternatives"
        reason = ("A verified statement from a maintainer expresses a concern." if counts[CONCERN]
                  else "GitHub shows the repository as archived, or PyPI marks the package inactive.")
    elif counts[CONCERN] or counts[QUESTION]:
        action = "Look into the maintenance questions before relying on it"
        reason = "Open the linked threads and check how the maintainers responded."
    elif counts[API_CHANGE]:
        action = "Check the changes before you upgrade"
        reason = "The linked threads discuss changes that could require code updates."
    elif recommendation == NO_CONCERN:
        action = "Continue using and monitoring"
        reason = "The repository is not archived, PyPI lists an established status, and no quote raises a concern."
    else:
        action = "Keep monitoring"
        reason = "These threads do not support a stronger conclusion. Use the score's signals and check again later."

    return {"headline": headline, "summary": " ".join(sentences), "action": action, "reason": reason}
