import json

from app import agent
from scripts import evaluate_discussion_agent


def test_discussion_agent_calls_scoped_tool_then_returns_structured_finding(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    calls = iter([
        {
            "tool_calls": [{
                "id": "call-repo",
                "function": {"name": "inspect_repository", "arguments": "{}"},
            }],
        },
        {
            "content": json.dumps({
                "summary": "The repository is archived.",
                "recommendation": "review_alternatives",
                "findings": [{
                    "summary": "Repository archived",
                    "quote": "This project is archived.",
                    "source_id": "issue-7",
                    "confidence": "high",
                }],
            }),
        },
    ])
    monkeypatch.setattr(agent, "chat_completion", lambda messages, tools: next(calls))

    def fetch_json(url):
        if url.endswith("/repos/example/project"):
            return {"archived": True, "pushed_at": "2025-01-01T00:00:00Z", "open_issues_count": 0}
        return []

    result = agent.run_discussion_agent(
        "example/project",
        [{"id": "issue-7", "url": "https://github.com/example/project/issues/7", "title": "Status", "text": "This project is archived."}],
        fetch_json,
    )

    assert result["recommendation"] == "review_alternatives"
    assert result["tool_trace"] == [{"tool": "inspect_repository", "ok": True, "arguments": {}}]
    assert result["findings"][0]["quote"] in result["discussions"][0]["text"]
    assert result["provider_model"][0] in {"groq", "openai", "ollama"}


def test_agent_evaluation_writes_partial_metrics_and_tool_traces(tmp_path, monkeypatch):
    fixtures = tmp_path / "fixtures.json"
    fixtures.write_text(json.dumps({
        "cases": [{
            "case_id": "case-1",
            "repository": "example/project",
            "label": "concern",
            "annotation_basis": "Test case.",
            "discussion": {
                "id": "issue-1",
                "url": "https://github.com/example/project/issues/1",
                "title": "Maintainer update",
                "text": "I can no longer maintain this package.",
            },
        }],
    }), encoding="utf-8")
    monkeypatch.setattr(evaluate_discussion_agent, "run_discussion_agent", lambda repo, discussions, fetcher: {
        "summary": "Maintainer stepping away.",
        "recommendation": "review_alternatives",
        "findings": [{"summary": "Maintainer leaving", "quote": discussions[0]["text"], "source_id": discussions[0]["id"], "confidence": "high"}],
        "discussions": discussions,
        "tool_trace": [{"tool": "search_issues", "ok": True}],
        "provider_model": ("ollama", "test-model"),
    })

    report = evaluate_discussion_agent.run_evaluation(fixtures, tmp_path / "result.json")

    assert report["status"] == "complete"
    assert report["classification"]["true_positives"] == 1
    assert report["tool_calls"] == {"search_issues": 1}
    assert report["evidence_validation"]["verified_raw_findings"] == 1
