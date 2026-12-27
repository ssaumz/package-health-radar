import json

import pytest

from app import db, main
from app.discussions import validate_findings
from app.summary import NO_EVIDENCE, build_summary
from tests.auth_helpers import owner_client
from tests.test_agent_evidence import github, run, seed, tool

STATEMENT = "This project is no longer maintained."


def discussion(number=1, text=STATEMENT, comments=(), body="", body_role="NONE", read=True):
    item = {"id": f"issue-{number}", "url": f"https://github.com/a/b/issues/{number}", "title": "Status", "text": text}
    if read:
        item["thread"] = {"title": "Status", "body": body, "author_association": body_role, "comments": list(comments)}
    return item


def finding(quote=STATEMENT, number=1, claim="MODEL CLAIM: the maintainer abandoned it"):
    return {"summary": claim, "quote": quote, "source_id": f"issue-{number}", "confidence": "high"}


def summarize(discussions, findings, model_summary=""):
    verified, audit = validate_findings(discussions, findings)
    return build_summary(model_summary, verified, audit, discussions)


@pytest.mark.parametrize("role", ["OWNER", "MEMBER", "COLLABORATOR"])
def test_verified_maintainer_comment_is_attributed(role):
    result = summarize([discussion(comments=[("ann", role, STATEMENT)])], [finding()])
    assert result == f"Discussion evidence: verified quotes include “{STATEMENT}” (issue #1, written by a repository maintainer)."


def test_maintainer_issue_body_is_attributed():
    result = summarize([discussion(body=STATEMENT, body_role="OWNER")], [finding()])
    assert "written by a repository maintainer" in result


@pytest.mark.parametrize("role", ["NONE", "CONTRIBUTOR", "FIRST_TIMER"])
def test_user_comment_is_not_called_a_maintainer_statement(role):
    result = summarize([discussion(comments=[("bob", role, STATEMENT)])], [finding()])
    assert "without a maintainer role" in result
    assert "repository maintainer" not in result


@pytest.mark.parametrize(
    "item",
    [
        discussion(read=False),  # seed or search excerpt: no role information
        discussion(comments=[("bob", "UNKNOWN", STATEMENT)]),
        discussion(comments=[("ann", "OWNER", f"> {STATEMENT}\n\nThat is not true.")]),  # quoting someone else
    ],
)
def test_role_is_not_claimed_unless_the_source_establishes_it(item):
    result = summarize([item], [finding()])
    assert "author role not established" in result
    assert "repository maintainer" not in result


def test_rejected_quote_cannot_influence_the_summary():
    model = (
        "Repository metadata: The repository is archived. "
        "Discussion evidence: a maintainer said the project is dead. "
        "Inference: The project is dead."
    )
    result = summarize([discussion()], [finding("The project is dead.")], model)
    assert result == f"Repository metadata: The repository is archived. {NO_EVIDENCE}"


@pytest.mark.parametrize(
    "claim",
    [
        "A maintainer explicitly stated the project is dead.",
        "The team announced the end of support.",
        "See issue-317 for the decision.",
        'It is "dead".',
    ],
)
def test_attribution_in_other_model_sentences_is_removed(claim):
    model = f"Repository metadata: {claim} Discussion evidence: x. Inference: {claim}"
    assert summarize([discussion()], [], model) == NO_EVIDENCE


def test_plain_metadata_and_inference_are_kept_without_rejections():
    model = "Repository metadata: Archived, last push 2022-01-26. Discussion evidence: none. Inference: It is likely inactive."
    assert summarize([discussion()], [], model) == (
        f"Repository metadata: Archived, last push 2022-01-26. {NO_EVIDENCE} Inference: It is likely inactive."
    )


@pytest.mark.parametrize("model", ["", "A maintainer said this is abandoned."])
def test_zero_verified_findings_and_unlabelled_text_give_the_neutral_fallback(model):
    assert summarize([discussion()], [], model) == NO_EVIDENCE


def test_multiple_findings_use_only_verified_quotes_and_source_roles():
    quotes = ["first statement", "second statement", "third statement", "fourth statement"]
    items = [
        discussion(1, quotes[0], comments=[("ann", "OWNER", quotes[0])]),
        discussion(2, quotes[1], comments=[("bob", "NONE", quotes[1])]),
        discussion(3, quotes[2], read=False),
        discussion(4, quotes[3], read=False),
    ]
    result = summarize(items, [finding(q, n) for n, q in enumerate(quotes, 1)] + [finding("invented", 1)])
    assert result == (
        "Discussion evidence: verified quotes include "
        "“first statement” (issue #1, written by a repository maintainer); "
        "“second statement” (issue #2, written by a commenter without a maintainer role); "
        "“third statement” (issue #3, author role not established); 1 more listed below."
    )
    assert "MODEL CLAIM" not in result and "invented" not in result


def test_thread_read_supplies_roles_but_they_are_not_sent_to_the_model(monkeypatch):
    fetch = github(comments=[("ann", "OWNER", STATEMENT)])
    reply = {"content": json.dumps({"summary": "", "findings": [finding()]})}
    result, requests = run(monkeypatch, [tool("read_issue_thread", issue_number=1), reply], [seed("Status")], fetch)
    verified, audit = validate_findings(result["discussions"], result["findings"])
    assert "written by a repository maintainer" in build_summary("", verified, audit, result["discussions"])
    assert "author_association" not in json.dumps(requests[-1][0])


def test_endpoint_returns_and_saves_the_safe_summary_with_the_same_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "radar.db"))
    db.initialize_db()
    monkeypatch.setattr(main, "fetch_json", lambda url: {"info": {"name": "demo", "home_page": "https://github.com/a/b"}})
    monkeypatch.setattr(main, "fetch_github_discussions", lambda repo: [])
    monkeypatch.setattr(main, "run_discussion_agent", lambda *a: {
        "summary": "Discussion evidence: a maintainer said it is dead.",
        "recommendation": "keep_watching",
        "findings": [finding("not in the source")],
        "discussions": [discussion()],
        "tool_trace": [],
        "provider_model": ("groq", "test"),
    })
    client = owner_client(monkeypatch)

    body = client.post("/api/package/demo/discussions").json()
    assert set(body) == {
        "repository", "discussions_reviewed", "findings", "assessment", "recommendation", "tool_trace",
        "evidence_validation", "provider", "model", "latency_ms", "checked_at", "note", "report",
    }
    assert body["assessment"] == NO_EVIDENCE
    assert body["recommendation"] == "keep_watching"
    saved = client.get("/api/discussion-history/demo").json()["analyses"][0]
    assert saved["assessment"] == NO_EVIDENCE
