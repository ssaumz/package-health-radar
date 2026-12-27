import json

import pytest
from fastapi import HTTPException

from app import agent
from app.discussions import validate_findings

QUOTE = "I can no longer maintain this package."


def seed(text, number=1):
    return {"id": f"issue-{number}", "url": f"https://github.com/a/b/issues/{number}", "title": "Status", "text": text}


def tool(name, **arguments):
    return {"tool_calls": [{"id": "c", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}]}


def answer(*quotes):
    findings = [{"summary": "s", "quote": q, "source_id": "issue-1", "confidence": "high"} for q in quotes]
    return {"content": json.dumps({"summary": "s", "recommendation": "keep_watching", "findings": findings})}


def github(body="body", comments=()):
    def fetch(url):
        if "/search/issues" in url:
            return {"total_count": 1, "items": [{"number": 1, "title": "Status", "body": body, "html_url": "https://github.com/a/b/issues/1"}]}
        if url.endswith("/issues/1"):
            return {"title": "Status", "body": body, "comments": len(comments), "html_url": "https://github.com/a/b/issues/1"}
        if "/comments" in url:
            return [{"user": {"login": login}, "author_association": role, "body": text} for login, role, text in comments]
        if "/releases" in url:
            return [{"tag_name": "v1", "published_at": "2025-01-01", "html_url": "https://release-url"}]
        if "/commits" in url:
            return [{"commit": {"author": {"date": "2025-01-02"}}, "html_url": "https://commit-url"}]
        return {"archived": False}

    return fetch


def run(monkeypatch, steps, seeds, fetch):
    """Run the agent with scripted replies; return its result and every request it made."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    replies, requests = iter(steps), []

    def chat(messages, tools):
        requests.append((json.loads(json.dumps(messages)), tools))
        return next(replies)

    monkeypatch.setattr(agent, "chat_completion", chat)
    return agent.run_discussion_agent("a/b", seeds, fetch), requests


def tool_output(requests):
    return json.loads([m for m in requests[-1][0] if m["role"] == "tool"][-1]["content"])


def verified(result):
    found, _ = validate_findings(result["discussions"], result["findings"])
    return [item["quote"] for item in found]


def test_search_does_not_overwrite_a_seed_comment(monkeypatch):
    seeds = [seed(f"Status\nbody\n\nComment by owner:\n{QUOTE}")]
    result, requests = run(monkeypatch, [tool("search_issues", query="x"), answer(QUOTE)], seeds, github())
    assert verified(result) == [QUOTE]
    assert len(result["discussions"]) == 1
    hit = tool_output(requests)["issues"][0]
    assert hit["already_supplied"] is True and "excerpt" not in hit


def test_search_after_a_thread_read_keeps_the_comment(monkeypatch):
    fetch = github(comments=[("owner", "OWNER", QUOTE)])
    steps = [tool("search_issues", query="x"), tool("read_issue_thread", issue_number=1), tool("search_issues", query="y"), answer(QUOTE)]
    result, _ = run(monkeypatch, steps, [], fetch)
    assert verified(result) == [QUOTE]


def test_quotes_stay_strict_and_cannot_span_versions(monkeypatch):
    fetch = github(body="other words")
    result, _ = run(
        monkeypatch,
        [tool("search_issues", query="x"), answer(QUOTE.upper(), "seed only words\nother words", "seed only words")],
        [seed("seed only words")],
        fetch,
    )
    assert verified(result) == ["seed only words"]


def test_text_the_model_never_saw_cannot_be_quoted(monkeypatch):
    body = "x" * 900 + QUOTE  # beyond the 700-character search excerpt
    result, _ = run(monkeypatch, [tool("search_issues", query="x"), answer(QUOTE)], [], github(body=body))
    assert verified(result) == []


def test_thread_already_supplied_is_not_resent_but_keeps_roles(monkeypatch):
    seeds = [seed(f"Status\nbody\n\nComment by owner:\n{QUOTE}")]
    fetch = github(comments=[("owner", "OWNER", QUOTE)])
    result, requests = run(monkeypatch, [tool("read_issue_thread", issue_number=1), answer(QUOTE)], seeds, fetch)
    output = tool_output(requests)
    assert output["already_supplied"] is True and "text" not in output
    assert output["comment_roles"] == [{"author": "owner", "association": "OWNER"}]
    assert verified(result) == [QUOTE]


def test_thread_with_new_comments_is_sent_in_full(monkeypatch):
    fetch = github(comments=[("owner", "OWNER", QUOTE)])
    result, requests = run(monkeypatch, [tool("read_issue_thread", issue_number=1), answer(QUOTE)], [seed("Status\nbody")], fetch)
    assert f"Comment by owner (OWNER):\n{QUOTE}" in tool_output(requests)["text"]
    assert verified(result) == [QUOTE]


def test_repeated_thread_read_sends_the_text_once(monkeypatch):
    fetch = github(body="y" * 6000, comments=[("owner", "OWNER", QUOTE)])  # truncated thread
    steps = [tool("search_issues", query="x"), tool("read_issue_thread", issue_number=1), tool("read_issue_thread", issue_number=1), answer()]
    _, requests = run(monkeypatch, steps, [], fetch)
    reads = [r for r in requests[-1][0][-1]["content"].split("\n[") if r.startswith("read_issue_thread")]
    assert "y" * 100 in reads[0]
    assert "already_supplied" in reads[1] and "y" * 100 not in reads[1]


def test_repository_status_omits_uncitable_urls(monkeypatch):
    _, requests = run(monkeypatch, [tool("inspect_repository"), answer()], [], github())
    output = tool_output(requests)
    assert output["latest_releases"] == [{"tag": "v1", "published_at": "2025-01-01"}]
    assert output["recent_commits"] == ["2025-01-02"]


def test_fourth_call_has_no_tools_and_carries_earlier_results(monkeypatch):
    steps = [tool("inspect_repository")] * 3 + [answer()]
    result, requests = run(monkeypatch, steps, [seed("Status\nbody")], github())
    assert [bool(tools) for _, tools in requests] == [True, True, True, False]
    final = requests[-1][0]
    assert [m["role"] for m in final] == ["system", "user", "user"]
    assert final[2]["content"].count("[inspect_repository {}]") == 3
    assert "Reply now with only the JSON object" in final[2]["content"]
    assert result["recommendation"] == "keep_watching"


def test_tool_request_on_the_fourth_call_stops_without_running_it(monkeypatch):
    fetched = []
    base = github()

    def fetch(url):
        fetched.append(url)
        return base(url)

    with pytest.raises(HTTPException) as error:
        run(monkeypatch, [tool("inspect_repository")] * 4, [], fetch)
    assert error.value.status_code == 502
    assert len(fetched) == 9  # three executed tool rounds of three requests each
