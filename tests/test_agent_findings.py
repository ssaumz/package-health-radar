"""Which findings survive the agent pipeline and strict quote validation.

These use scripted model replies. They show what is rejected, not how a real model behaves.
"""

import json

import pytest
from fastapi import HTTPException

from app import agent
from app.discussions import validate_findings
from tests.test_agent_evidence import github, run, seed, tool

STATEMENT = "This project is no longer maintained.\nPlease migrate to the new client."
SEEDS = [seed(f"Status\n\nComment by owner:\n{STATEMENT}"), seed("Question\nIs anyone still reviewing patches?", number=2)]


def judge(monkeypatch, *findings):
    reply = {"content": json.dumps({"summary": "s", "recommendation": "keep_watching", "findings": list(findings)})}
    result, _ = run(monkeypatch, [tool("inspect_repository"), reply], SEEDS, github())
    return validate_findings(result["discussions"], result["findings"])


def finding(quote, source_id="issue-1"):
    return {"summary": "s", "quote": quote, "source_id": source_id, "confidence": "high"}


@pytest.mark.parametrize(
    ("quote", "source_id"),
    [(STATEMENT, "issue-1"), ("no longer maintained.", "issue-1"), ("Is anyone still reviewing patches?", "issue-2")],
)
def test_exact_contiguous_quote_with_correct_source_is_verified(monkeypatch, quote, source_id):
    found, audit = judge(monkeypatch, finding(quote, source_id))
    assert [item["quote"] for item in found] == [quote]
    assert found[0]["source_url"].endswith("/issues/" + source_id.removeprefix("issue-"))
    assert audit["verified_raw_findings"] == 1


@pytest.mark.parametrize("source_id", ["inspect_repository", "search_issues", "repository", "issue-99", ""])
def test_tool_names_and_unknown_sources_are_rejected(monkeypatch, source_id):
    found, audit = judge(monkeypatch, finding(STATEMENT, source_id))
    assert found == []
    assert audit["unsupported_source"] == 1


@pytest.mark.parametrize("quote", ['"archived": true', '"updated_at": "2020-04-08T22:50:01Z"', "2025-01-02", "v1"])
def test_metadata_attributed_to_a_real_issue_is_rejected(monkeypatch, quote):
    found, audit = judge(monkeypatch, finding(quote))
    assert found == []
    assert audit["unsupported_quote"] == 1


@pytest.mark.parametrize(
    "quote",
    [
        "Is anyone still reviewing patches?",  # real text, but from issue-2
        "The maintainers have abandoned this project.",  # inference
        "This project is no longer maintained. Please migrate",  # newline replaced
        "This project is ... maintained.",  # elided
        "no longer maintained.\nPlease move to the new client.",  # one word changed
        "THIS PROJECT IS NO LONGER MAINTAINED.",
        "",
    ],
)
def test_approximate_or_unsupported_quotes_are_rejected(monkeypatch, quote):
    found, audit = judge(monkeypatch, finding(quote))
    assert found == []
    assert audit["unsupported_quote"] == 1


def test_mixed_reply_keeps_only_the_supported_finding(monkeypatch):
    found, audit = judge(
        monkeypatch,
        finding(STATEMENT),
        finding('"archived": true', "inspect_repository"),
        finding("Nobody maintains it.", "issue-2"),
    )
    assert [item["quote"] for item in found] == [STATEMENT]
    assert (audit["raw_findings"], audit["unsupported_source"], audit["unsupported_quote"]) == (3, 1, 1)


def test_model_is_told_what_is_quotable(monkeypatch):
    steps = [tool("inspect_repository")] * 3 + [{"content": json.dumps({"findings": []})}]
    result, requests = run(monkeypatch, steps, SEEDS, github())
    first, last = requests[0][0], requests[-1][0]
    assert first[0]["content"] == agent.SYSTEM_PROMPT
    for phrase in ("DISCUSSION EVIDENCE", "REPOSITORY METADATA", "INFERENCE", "Never a tool name", "omit the finding"):
        assert phrase in agent.SYSTEM_PROMPT
    status = json.loads([m for m in requests[1][0] if m["role"] == "tool"][0]["content"])
    assert status["evidence_type"].startswith("repository metadata")
    assert "never metadata" in last[-1]["content"]
    assert result["findings"] == []


def test_oversized_search_limit_is_clamped_not_rejected(monkeypatch):
    # A "maximum" in the schema makes Groq reject the whole request with HTTP 400.
    parameters = next(t["function"]["parameters"] for t in agent.TOOLS if t["function"]["name"] == "search_issues")
    assert "maximum" not in parameters["properties"]["limit"]
    urls = []
    base = github()

    def fetch(url):
        urls.append(url)
        return base(url)

    run(monkeypatch, [tool("search_issues", query="dead", limit=10), {"content": '{"findings": []}'}], [], fetch)
    assert "per_page=5" in urls[0]


@pytest.mark.parametrize(("error", "attempts"), [("json_validate_failed", 2), ("something else", 1)])
def test_only_invalid_json_is_resent_and_only_once(monkeypatch, error, attempts):
    calls = []

    def chat(messages, tools):
        calls.append(messages)
        raise HTTPException(status_code=502, detail=f"Groq returned HTTP 400: {error}")

    monkeypatch.setattr(agent, "chat_completion", chat)
    with pytest.raises(HTTPException):
        agent._final_answer([])
    assert len(calls) == attempts


def test_final_call_says_there_are_no_tools(monkeypatch):
    steps = [tool("inspect_repository")] * 3 + [{"content": '{"findings": []}'}]
    _, requests = run(monkeypatch, steps, SEEDS, github())
    assert requests[-1][0][0]["content"].endswith(agent.FINAL_STEP_NOTE)
    assert requests[0][0][0]["content"] == agent.SYSTEM_PROMPT
