import json

from app.main import validate_findings
from scripts.evaluate_discussions import (
    DEFAULT_FIXTURE,
    SYNTHETIC_FIXTURE,
    classification_metrics,
    load_benchmark,
    repository_metrics,
)


def test_validation_accepts_exact_quotes_and_collapses_duplicate_quotes():
    discussions = [
        {
            "id": "issue-1",
            "url": "https://github.com/example/project/issues/1",
            "title": "Maintainer update",
            "text": "I can no longer maintain this package.",
        },
        {
            "id": "issue-2",
            "url": "https://github.com/example/project/issues/2",
            "title": "Follow-up",
            "text": "I can no longer maintain this package.",
        },
    ]
    raw_findings = [
        {"source_id": "issue-1", "quote": "I can no longer maintain this package.", "summary": "Maintainer stepping away", "confidence": "high"},
        {"source_id": "issue-2", "quote": "I can no longer maintain this package.", "summary": "Same notice", "confidence": "medium"},
    ]

    verified, audit = validate_findings(discussions, raw_findings)

    assert len(verified) == 1
    assert len(verified[0]["sources"]) == 2
    assert audit == {
        "raw_findings": 2,
        "verified_raw_findings": 2,
        "unsupported_source": 0,
        "unsupported_quote": 0,
        "duplicate_quotes_collapsed": 1,
    }


def test_validation_rejects_unknown_sources_and_unsupported_quotes():
    discussions = [{
        "id": "issue-1",
        "url": "https://github.com/example/project/issues/1",
        "title": "Maintainer update",
        "text": "The project will continue to receive updates.",
    }]
    raw_findings = [
        {"source_id": "missing-issue", "quote": "The project will continue to receive updates."},
        {"source_id": "issue-1", "quote": "This project is abandoned."},
        {"source_id": "issue-1", "quote": ""},
    ]

    verified, audit = validate_findings(discussions, raw_findings)

    assert verified == []
    assert audit["unsupported_source"] == 1
    assert audit["unsupported_quote"] == 2


def test_classification_metrics_report_false_alarms_and_misses():
    metrics = classification_metrics(
        {"deprecated": True, "active": False, "unknown": True},
        {"deprecated", "active"},
    )

    assert metrics["confusion_matrix"] == [[0, 1], [1, 1]]
    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 0.5
    assert metrics["f1"] == 0.5


def test_synthetic_benchmark_has_balanced_labels():
    cases = load_benchmark(SYNTHETIC_FIXTURE)

    assert len(cases) == 12
    assert sum(case["label"] == "concern" for case in cases) == 6
    assert sum(case["label"] == "no_concern" for case in cases) == 6


def test_real_benchmark_is_balanced_and_has_repository_labels():
    cases = load_benchmark(DEFAULT_FIXTURE)

    assert len(cases) == 16
    assert sum(case["label"] == "concern" for case in cases) == 8
    assert sum(case["label"] == "no_concern" for case in cases) == 8
    assert all(case.get("repository") and case.get("annotation_basis") for case in cases)


def test_repository_metrics_are_grouped_by_repository():
    cases = [
        {"case_id": "one", "repository": "team/project", "label": "concern"},
        {"case_id": "two", "repository": "team/project", "label": "no_concern"},
        {"case_id": "three", "repository": "other/repo", "label": "concern"},
    ]

    metrics = repository_metrics(cases, {"one", "three"})

    assert metrics["team/project"]["confusion_matrix"] == [[1, 0], [0, 1]]
    assert metrics["other/repo"]["confusion_matrix"] == [[0, 0], [0, 1]]


def test_benchmark_rejects_duplicate_case_ids(tmp_path):
    payload = {
        "cases": [
            {"case_id": "same", "label": "concern", "discussion": {"id": "one", "url": "x", "title": "x", "text": "x"}},
            {"case_id": "same", "label": "no_concern", "discussion": {"id": "two", "url": "y", "title": "y", "text": "y"}},
        ]
    }
    fixture_path = tmp_path / "fixture.json"
    fixture_path.write_text(json.dumps(payload), encoding="utf-8")

    try:
        load_benchmark(fixture_path)
    except ValueError as error:
        assert "unique" in str(error)
    else:
        raise AssertionError("Duplicate benchmark case IDs should be rejected.")
