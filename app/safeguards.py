"""Deterministic recommendation badge and finding headlines.

Nothing here trusts the model's wording. Relevance is decided by a narrow set of
explicit phrases about the project itself; anything they miss counts as ambiguous,
which keeps the badge at "keep_watching".
"""

from __future__ import annotations

import re
from typing import Any

from app.summary import _authorship, _own_words

KEEP_WATCHING = "keep_watching"
REVIEW = "review_alternatives"
NO_CONCERN = "no_clear_concern"
INACTIVE_CLASSIFIER = "Development Status :: 7 - Inactive"
ACTIVE_CLASSIFIERS = {
    "Development Status :: 4 - Beta",
    "Development Status :: 5 - Production/Stable",
    "Development Status :: 6 - Mature",
}

DEPRECATION = "deprecation or archiving"
UNMAINTAINED = "end of maintenance"
AVAILABILITY = "maintainer availability"

_NOUN = r"(?:project|repository|repo|package|library|sdk)"
# What may follow a status word. "no longer supported on Windows" is not about the project.
_END = r"(?=\s*(?:$|[.!,;:()\[—–-]|(?:and|anymore|as of|since|in favou?r of)\b))"
_COPULA = (
    r"\s+(?:is|was|has been|has now been|will be)(?:\s+(?:now|officially|formally|being|completely|effectively))*\s+"
)
_WE = r"\b(?:we are|we're|we will|we'll|we have|we've|i am|i'm|i will|i'll|i have|i've)"
_HEDGE_ANYWHERE = re.compile(r"\b(?:if|unless|whether|but|however|although|though)\b", re.IGNORECASE)
# A later retraction or revival, anywhere in the same passage, makes it ambiguous.
_REVERSAL = re.compile(
    r"\b(?:just kidding|outdated|not true|no longer true|unarchived|revived|resum\w*|(?:active|maintained) again|"
    r"picked (?:it|this) (?:back )?up)\b",
    re.IGNORECASE,
)
_CODE_BLOCK = re.compile(r"```.*?(?:```|$)", re.DOTALL)
_HEDGE_BEFORE = re.compile(
    r"\b(?:not|never|nobody|no one|might|may|could|would|should|maybe|perhaps|propos\w*|consider\w*|seems?|"
    r"think|thought|wonder\w*|doubt\w*|rumou?r\w*|heard|assum\w*|when|once|until|say|says|saying|said|claim\w*|told)\b|n't\b",
    re.IGNORECASE,
)
_MAINTENANCE_WORDS = re.compile(
    r"maintain|deprecat|abandon|archiv|discontinu|end[- ]of[- ]life|unmaintained|\bdead\b|\bsupport", re.IGNORECASE
)


def _sentences(text: str):
    """(start, end) spans split on line breaks and sentence punctuation."""
    start = 0
    for match in re.finditer(r"[.!?]+(?=\s|$)|\n", text):
        yield start, match.end()
        start = match.end()
    if start < len(text):
        yield start, len(text)


def _patterns(repo: str) -> list[tuple[str, re.Pattern[str]]]:
    name = repo.rsplit("/", 1)[-1].lower()
    names = {name, re.sub(r"^python[-_]|[-_]python$", "", name)}
    alternatives = "|".join(
        r"[-_ ]?".join(re.escape(part) for part in re.split(r"[-_]", n)) for n in sorted(names, key=len, reverse=True)
    )
    subject = (
        rf"(?:\b(?:this|our)\s+(?:[\w-]+\s+)?{_NOUN}|\bthe\s+{_NOUN}|\b(?:{alternatives})(?:\s+{_NOUN})?)"
    )
    rules = [
        (DEPRECATION, rf"{subject}{_COPULA}(?:deprecated|retired|discontinued|archived){_END}"),
        (DEPRECATION, rf"{subject}(?:\s+has)?(?:\s+reached)?(?:\s+its)?\s+end[- ]of[- ]life{_END}"),
        (DEPRECATION, rf"{_WE}\s+(?:now\s+)?(?:archiving|deprecating|discontinuing|retiring|archived|deprecated|"
                      rf"discontinued|retired|archive|deprecate|discontinue|retire)\s+(?:this|the)\s+{_NOUN}\b"),
        (UNMAINTAINED, rf"{subject}{_COPULA}(?:no longer (?:being )?(?:actively )?(?:maintained|supported|developed)|"
                       rf"unmaintained|abandoned|dead){_END}"),
        (UNMAINTAINED, rf"{subject}\s+(?:has not|hasn't) been (?:actively )?maintained\b"),
        (UNMAINTAINED, rf"\b(?:we|i)\s+(?:can|will|am able to)\s+no longer\s+(?:maintain|support)\s+(?:this|the)\s+{_NOUN}{_END}"),
        (AVAILABILITY, r"\b(?:looking for|seeking|need(?:s|ing)?)\s+(?:a\s+)?new\s+(?:co-?)?maintainers?\b"),
        (AVAILABILITY, rf"{_WE}\s+stepping (?:down|back|away) (?:as (?:a |the )?maintainer|from maintaining)\b"),
    ]
    return [(kind, re.compile(pattern, re.IGNORECASE)) for kind, pattern in rules]


def _read_passage(passage: str, quote: str, repo: str) -> tuple[str | None, bool]:
    """Classify the sentences of a source passage that the quote touches: (concern, is_question)."""
    text = passage.replace("\r\n", "\n").replace("’", "'")
    wanted = quote.replace("\r\n", "\n").replace("’", "'")
    at = text.find(wanted)
    if at < 0:
        return None, False
    end = at + len(wanted)
    retracted = bool(_REVERSAL.search(text))
    # Blank out code blocks (same length, so positions still line up): they are samples, not statements.
    text = _CODE_BLOCK.sub(lambda block: re.sub(r"[^\n]", " ", block.group()), text)
    concern, question = None, False
    for start, stop in _sentences(text):
        if stop <= at or start >= end:
            continue
        sentence = text[start:stop].rstrip()
        if sentence.endswith("?"):
            question = True
            continue
        if retracted or _HEDGE_ANYWHERE.search(sentence):
            continue
        for kind, pattern in _patterns(repo):
            match = pattern.search(sentence)
            # The matching words must be part of what was quoted, not merely nearby.
            if match and start + match.start() < end and start + match.end() > at:
                if not _HEDGE_BEFORE.search(sentence[: match.start()]):
                    concern = concern or kind
    return concern, question


def classify(finding: dict[str, Any], discussions: list[dict[str, Any]], repo: str) -> dict[str, Any]:
    """What a verified finding's sources establish: author role, concern type, question."""
    quote = finding["quote"]
    by_url = {item["url"]: item for item in discussions}
    urls = [s["url"] for s in finding.get("sources") or []] or [finding.get("source_url", "")]
    result: dict[str, Any] = {"role": "unknown", "concern": None, "maintainer_concern": None, "question": False}
    roles = set()
    for url in urls:
        discussion = by_url.get(url)
        if not discussion:
            continue
        role = _authorship(discussion, quote)
        roles.add(role)
        for text in discussion.get("versions") or [discussion["text"]]:
            concern, question = _read_passage(text, quote, repo)
            result["concern"] = result["concern"] or concern
            result["question"] = result["question"] or question
        if role == "maintainer":
            thread = discussion["thread"]
            passages = [(thread.get("author_association"), thread.get("body", ""))]
            passages += [(r, body) for _, r, body in thread.get("comments", [])]
            for association, body in passages:
                if association in {"OWNER", "MEMBER", "COLLABORATOR"}:
                    concern, question = _read_passage(_own_words(body), quote, repo)
                    result["maintainer_concern"] = result["maintainer_concern"] or concern
                    result["question"] = result["question"] or question
    if "maintainer" in roles:
        result["role"] = "maintainer"
    elif roles == {"other"}:
        result["role"] = "other"
    return result


def headline(info: dict[str, Any], quote: str) -> str:
    """A neutral label. A question is never presented as a statement."""
    if info["question"] or quote.rstrip().endswith("?"):
        return "Question about maintenance" if _MAINTENANCE_WORDS.search(quote) else "Question from a discussion"
    if info["maintainer_concern"]:
        return f"Maintainer statement about {info['maintainer_concern']}"
    if info["concern"]:
        if info["role"] == "other":
            return f"Commenter statement about {info['concern']}"
        return f"Statement about {info['concern']} (author role not established)"
    return "Quoted discussion passage"


def neutral_headlines(
    findings: list[dict[str, Any]], discussions: list[dict[str, Any]], repo: str
) -> list[dict[str, Any]]:
    """Replace every model-written headline. `findings` must already be verified."""
    return [{**f, "summary": headline(classify(f, discussions, repo), f["quote"])} for f in findings]


def decide_recommendation(
    model_value: Any,
    *,
    archived: bool | None,
    classifiers: list[str],
    findings: list[dict[str, Any]],
    discussions: list[dict[str, Any]],
    repo: str,
) -> str:
    """The model may propose a badge; it is shown only if the evidence allows it."""
    infos = [classify(f, discussions, repo) for f in findings]
    inactive = INACTIVE_CLASSIFIER in classifiers
    if model_value == REVIEW:
        stated = any(i["maintainer_concern"] and not i["question"] for i in infos)
        return REVIEW if archived is True or inactive or stated else KEEP_WATCHING
    if model_value == NO_CONCERN:
        # Needs positive confirmation: unknown or missing metadata is not evidence of health.
        healthy = archived is False and not inactive and bool(ACTIVE_CLASSIFIERS & set(classifiers))
        return NO_CONCERN if healthy and not any(i["concern"] or i["question"] for i in infos) else KEEP_WATCHING
    return KEEP_WATCHING
