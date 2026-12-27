"""The score table shown to users, and the rule-built investigation report."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.discussions import validate_findings
from app.report import build_report
from app.safeguards import neutral_headlines
from app.scoring import calculate_risk_score

ROWS = json.loads((Path(__file__).parents[1] / "frontend/src/scoreRules.json").read_text())
QUIET = dict(github_archived=False, pypi_inactive=False, release_age=10, recent_commits=100,
             stale_pull_requests=0, open_pull_requests=0, unanswered_stale_issues=0, open_issues=0)


@pytest.mark.parametrize("row", ROWS, ids=[row["signal"] for row in ROWS])
def test_each_row_of_the_table_shown_to_users_matches_the_scoring_code(row):
    assert calculate_risk_score(**{**QUIET, **row["inputs"]})[0] == row["points"]


@pytest.mark.parametrize("inputs", [
    {"release_age": 365}, {"recent_commits": 20}, {"stale_pull_requests": 2, "open_pull_requests": 2},
    {"stale_pull_requests": 3, "open_pull_requests": 13}, {"unanswered_stale_issues": 3, "open_issues": 16},
])
def test_just_under_a_threshold_adds_nothing(inputs):
    assert calculate_risk_score(**{**QUIET, **inputs})[0] == 0


def finding(text, title="A thread", explanation=None, role="NONE"):
    discussion = {"id": "issue-1", "url": "u", "title": title, "text": text,
                  "thread": {"title": title, "body": "", "author_association": "NONE", "comments": [("a", role, text)]}}
    raw = {"quote": text, "source_id": "issue-1", "confidence": "high"}
    if explanation:
        raw["explanation"] = explanation
    verified, _ = validate_findings([discussion], [raw])
    return neutral_headlines(verified, [discussion], "a/pandas")[0]


def test_a_feature_deprecation_is_not_reported_as_a_maintenance_concern():
    item = finding("We should deprecate the dialect option in read_csv.", "DEPR: dialect")
    assert item["category"] == "api_change"
    report = build_report([item], 3, "keep_watching")
    assert report["action"] == "Check the changes before you upgrade"
    assert "not a maintenance risk by themselves" in report["summary"]


def test_a_stated_concern_and_a_question_are_told_apart():
    concern = finding("This project is no longer maintained.", role="OWNER")
    question = finding("Is this project still maintained?")
    assert (concern["category"], question["category"]) == ("concern", "question")
    assert build_report([concern], 1, "review_alternatives")["action"] == "Consider alternatives"
    assert build_report([question], 1, "keep_watching")["headline"] == "Open questions about maintenance"


def test_no_evidence_draws_no_conclusion():
    report = build_report([], 4, "keep_watching")
    assert report["headline"] == "Not enough evidence to draw a conclusion"
    assert "not proof there is none" in report["summary"]


@pytest.mark.parametrize("claim", [
    "The project is abandoned.", "A maintainer says it will be removed.",
    # Both written by the live model about nose.
    "The issue explicitly states that nose is not maintained anymore.",
    "The issue mentions the last release date, indicating inactivity.",
    'The thread says "no more releases".', "x" * 400,
])
def test_an_explanation_that_judges_attributes_or_quotes_is_dropped(claim):
    assert "explanation" not in finding("Please add a dark theme.", explanation=claim)


def test_a_plain_explanation_is_kept():
    text = "This asks to drop an option used when reading CSV files."
    assert finding("We should deprecate dialect.", explanation=text)["explanation"] == text
