import json

import pytest
from fastapi import HTTPException

from app import db, main
from app.discussions import validate_findings
from app.safeguards import INACTIVE_CLASSIFIER, decide_recommendation, neutral_headlines
from tests.auth_helpers import owner_client
from tests.test_agent_evidence import github, run, tool

REPO = "acme/widget-sdk-python"
STABLE = "Development Status :: 5 - Production/Stable"
STATEMENT = "This project is no longer maintained."


def discussion(text, role="OWNER", number=1):
    item = {"id": f"issue-{number}", "url": f"https://github.com/{REPO}/issues/{number}", "title": "Status", "text": text}
    if role:
        item["thread"] = {"title": "Status", "body": "", "author_association": "NONE", "comments": [("x", role, text)]}
    return item


def verify(text, quote=None, role="OWNER", claim="The project is abandoned"):
    items = [discussion(text, role)]
    raw = [{"summary": claim, "quote": quote or text, "source_id": "issue-1", "confidence": "high"}]
    found, _ = validate_findings(items, raw)
    return found, items


def decide(model="review_alternatives", text=None, quote=None, role="OWNER", archived=False, classifiers=()):
    found, items = verify(text, quote, role) if text else ([], [])
    return decide_recommendation(
        model, archived=archived, classifiers=list(classifiers), findings=found, discussions=items, repo=REPO
    )


def title(text, quote=None, role="OWNER"):
    found, items = verify(text, quote, role)
    return neutral_headlines(found, items, REPO)[0]["summary"]


def test_archived_repository_allows_review():
    assert decide(archived=True) == "review_alternatives"


def test_explicit_pypi_inactive_allows_review():
    assert decide(classifiers=[INACTIVE_CLASSIFIER]) == "review_alternatives"


@pytest.mark.parametrize("role", ["OWNER", "MEMBER", "COLLABORATOR"])
@pytest.mark.parametrize(
    "text",
    [
        STATEMENT,
        "This SDK is being officially deprecated. See #209 for more information",
        "Widget SDK hasn't been maintained for several years now, so we're archiving the repository and package.",
        "widget-sdk is deprecated, consider upgrading to the new client.",
        "We are archiving this repository.",
        "We're looking for new maintainers.",
        "This project is  dead!",
        "I can no longer maintain this package.",
    ],
)
def test_relevant_maintainer_statement_allows_review(role, text):
    assert decide(text=text, role=role) == "review_alternatives"


@pytest.mark.parametrize(
    "text",
    [
        "Thanks, merged in the next release.",
        "The old_connect function is deprecated.",
        "This method is no longer maintained.",
        "Python 2 is no longer supported.",
        "This package is no longer supported on Windows.",
        "This project is not deprecated.",
        "This project is not abandoned, we still maintain it.",
        "I don't think this project is dead.",
        "If this project is abandoned we will say so.",
        "We might deprecate this package next year.",
        "Is this project no longer maintained?",
        "boto3 is deprecated.",
        "> This project is no longer maintained.\n\nThat is wrong.",
        "This project was abandoned, but we have picked it up again.",
        "This project is deprecated, but we still maintain it.",
        "This project is deprecated. Just kidding.",
        "This repository was archived. It has since been unarchived.",
        "People keep saying this project is abandoned.",
        'Someone claimed "this project is dead" which is wrong.',
        "```\nWARNING: this package is deprecated\n```",
        "This library is dead simple to use.",
    ],
)
def test_irrelevant_or_ambiguous_maintainer_quote_does_not_allow_review(text):
    assert decide(text=text, quote=text.removeprefix("> ").removeprefix("```\n").split("\n")[0]) == "keep_watching"


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("Is it true that this project is no longer maintained?", "this project is no longer maintained"),
        ("It is not the case that this project is no longer maintained.", "this project is no longer maintained."),
        ("This project is no longer maintained on Windows.", "This project is no longer maintained"),
    ],
)
def test_fragment_cannot_drop_its_context(text, quote):
    assert decide(text=text, quote=quote) == "keep_watching"


@pytest.mark.parametrize("role", ["NONE", "CONTRIBUTOR", None])
def test_statement_without_a_maintainer_role_does_not_allow_review(role):
    assert decide(text=STATEMENT, role=role) == "keep_watching"


@pytest.mark.parametrize("role", ["OWNER", "NONE", None])
def test_question_is_labelled_as_a_question_and_never_allows_review(role):
    question = "Is this project still maintained?"
    assert title(question, role=role) == "Question about maintenance"
    assert decide(text=question, role=role) == "keep_watching"
    assert decide("no_clear_concern", text=question, role=role, classifiers=[STABLE]) == "keep_watching"


@pytest.mark.parametrize("archived", [False, None])
def test_no_verified_quotes_and_no_metadata_basis(archived):
    assert decide(archived=archived) == "keep_watching"


@pytest.mark.parametrize("value", [None, "", "abandoned", "REVIEW_ALTERNATIVES", [], {"a": 1}])
def test_missing_or_invalid_recommendation_is_keep_watching(value):
    assert decide(value, archived=True) == "keep_watching"
    assert decide(value, classifiers=[STABLE]) == "keep_watching"


@pytest.mark.parametrize("reply", [{}, {"recommendation": "junk"}, {"recommendation": []}])
def test_agent_defaults_to_keep_watching(monkeypatch, reply):
    result, _ = run(monkeypatch, [{"content": json.dumps({"findings": [], **reply})}], [], github())
    assert result["recommendation"] == "keep_watching"


def test_no_clear_concern_needs_positive_confirmation():
    assert decide("no_clear_concern", classifiers=[STABLE]) == "no_clear_concern"
    for kwargs in (
        {},  # no development status: missing metadata is not health
        {"classifiers": [STABLE], "archived": None},
        {"classifiers": [STABLE], "archived": True},
        {"classifiers": [STABLE, INACTIVE_CLASSIFIER]},
        {"classifiers": [STABLE], "text": STATEMENT, "role": "NONE"},
    ):
        assert decide("no_clear_concern", **kwargs) == "keep_watching"


def test_keep_watching_is_never_raised():
    assert decide("keep_watching", archived=True, text=STATEMENT) == "keep_watching"


@pytest.mark.parametrize(
    ("text", "role", "expected"),
    [
        (STATEMENT, "OWNER", "Maintainer statement about end of maintenance"),
        ("This library is deprecated.", "NONE", "Commenter statement about deprecation or archiving"),
        ("This library is deprecated.", None, "Statement about deprecation or archiving (author role not established)"),
        ("We're looking for new maintainers.", "MEMBER", "Maintainer statement about maintainer availability"),
        ("The build fails on Windows.", "OWNER", "Quoted discussion passage"),
        ("Why does the build fail?", "NONE", "Question from a discussion"),
    ],
)
def test_headlines_are_derived_from_the_source_not_the_model(text, role, expected):
    assert title(text, role=role) == expected


def test_exaggerated_headline_and_rejected_finding_have_no_influence():
    items = [discussion("The build fails on Windows.")]
    raw = [
        {"summary": "ABANDONED AND DEPRECATED", "quote": "The build fails on Windows.", "source_id": "issue-1"},
        {"summary": "Maintainer quit", "quote": STATEMENT, "source_id": "issue-1"},
    ]
    found, _ = validate_findings(items, raw)
    shown = neutral_headlines(found, items, REPO)
    assert [f["summary"] for f in shown] == ["Quoted discussion passage"]
    assert decide_recommendation(
        "review_alternatives", archived=False, classifiers=[], findings=shown, discussions=items, repo=REPO
    ) == "keep_watching"


@pytest.mark.parametrize(("archived", "expected"), [(True, "review_alternatives"), (False, "keep_watching"), (None, "keep_watching")])
def test_endpoint_applies_safeguards_and_keeps_the_response_shape(tmp_path, monkeypatch, archived, expected):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "radar.db"))
    db.initialize_db()

    def fetch(url):
        if "api.github.com" not in url:
            return {"info": {"name": "demo", "home_page": f"https://github.com/{REPO}", "classifiers": []}}
        if archived is None:
            raise HTTPException(status_code=503, detail="rate limited")
        return {"archived": archived}

    monkeypatch.setattr(main, "fetch_json", fetch)
    monkeypatch.setattr(main, "fetch_github_discussions", lambda repo: [])
    monkeypatch.setattr(main, "run_discussion_agent", lambda *a: {
        "summary": "",
        "recommendation": "review_alternatives",
        "findings": [{"summary": "Abandoned!", "quote": "Is it maintained?", "source_id": "issue-1"}],
        "discussions": [discussion("Is it maintained?", "NONE")],
        "tool_trace": [],
        "provider_model": ("groq", "test"),
    })
    client = owner_client(monkeypatch)

    body = client.post("/api/package/demo/discussions").json()
    assert set(body) == {
        "repository", "discussions_reviewed", "findings", "assessment", "recommendation", "tool_trace",
        "evidence_validation", "provider", "model", "latency_ms", "checked_at", "note", "report",
    }
    assert set(body["findings"][0]) == {"summary", "category", "quote", "confidence", "source_url", "source_title", "sources"}
    assert body["findings"][0]["summary"] == "Question about maintenance"
    assert body["recommendation"] == expected
    saved = client.get("/api/discussion-history/demo").json()["analyses"][0]
    assert saved["recommendation"] == expected
    assert saved["findings"][0]["summary"] == "Question about maintenance"
