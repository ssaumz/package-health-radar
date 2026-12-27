import pytest

from app.main import calculate_risk_score


def calculate(**overrides):
    inputs = {
        "github_archived": False,
        "pypi_inactive": False,
        "release_age": 10,
        "recent_commits": 25,
        "stale_pull_requests": 0,
        "open_pull_requests": 0,
        "unanswered_stale_issues": 0,
        "open_issues": 0,
    }
    return calculate_risk_score(**(inputs | overrides))


@pytest.mark.parametrize(
    ("release_age", "expected_points"),
    [(None, 0), (365, 0), (366, 25), (730, 25), (731, 40)],
)
def test_release_age_thresholds(release_age, expected_points):
    score, _, signals = calculate(release_age=release_age)

    assert score == expected_points
    release_signal = next(signal for signal in signals if signal["label"] == "Latest release")
    assert release_signal["effect"] == ("unknown" if release_age is None else "raises" if expected_points else "lowers")


@pytest.mark.parametrize(
    ("recent_commits", "expected_points"),
    [(0, 35), (1, 20), (4, 20), (5, 8), (19, 8), (20, 0)],
)
def test_commit_activity_thresholds(recent_commits, expected_points):
    score, _, _ = calculate(recent_commits=recent_commits)

    assert score == expected_points


@pytest.mark.parametrize(
    ("stale_pull_requests", "open_pull_requests", "expected_points"),
    [(3, 12, 12), (3, 13, 0), (2, 8, 0), (0, 0, 0)],
)
def test_stale_pr_signal_requires_count_and_share_thresholds(
    stale_pull_requests, open_pull_requests, expected_points
):
    score, _, signals = calculate(
        stale_pull_requests=stale_pull_requests,
        open_pull_requests=open_pull_requests,
    )

    assert score == expected_points
    signal = next(item for item in signals if item["label"] == "Stale open pull requests")
    assert (signal["effect"] == "raises") is (expected_points > 0)


@pytest.mark.parametrize(
    ("unanswered_stale_issues", "open_issues", "expected_points"),
    [(3, 15, 8), (3, 16, 0), (2, 10, 0), (0, 0, 0)],
)
def test_unanswered_issue_signal_requires_count_and_share_thresholds(
    unanswered_stale_issues, open_issues, expected_points
):
    score, _, signals = calculate(
        unanswered_stale_issues=unanswered_stale_issues,
        open_issues=open_issues,
    )

    assert score == expected_points
    signal = next(item for item in signals if item["label"] == "Unanswered stale issues")
    assert (signal["effect"] == "raises") is (expected_points > 0)


def test_published_inactive_status_adds_60_points_only_once():
    score, level, signals = calculate(github_archived=True, pypi_inactive=True)

    assert score == 60
    assert level == "High signals"
    status_signal = next(item for item in signals if item["label"] == "Published maintenance status")
    assert "archived" in status_signal["value"]
    assert "inactive" in status_signal["value"]


def test_score_is_capped_and_high_signal_level_is_returned():
    score, level, _ = calculate(
        github_archived=True,
        release_age=731,
        recent_commits=0,
        stale_pull_requests=3,
        open_pull_requests=12,
        unanswered_stale_issues=3,
        open_issues=15,
    )

    assert score == 100
    assert level == "High signals"


@pytest.mark.parametrize(("expected_points", "expected_level"), [(0, "Few signals"), (35, "Some signals")])
def test_risk_level_labels_match_score_bands(expected_points, expected_level):
    score, level, _ = calculate(recent_commits=0 if expected_points else 25)

    assert score == expected_points
    assert level == expected_level


@pytest.mark.parametrize("archived", [False, True])
@pytest.mark.parametrize("release_age", [None, 100, 366, 731])
@pytest.mark.parametrize("commits", [0, 4, 19, 20])
@pytest.mark.parametrize("backlog", [0, 10])
def test_the_score_is_the_capped_sum_of_the_points_shown(archived, release_age, commits, backlog):
    score, _, signals = calculate(
        github_archived=archived, release_age=release_age, recent_commits=commits,
        stale_pull_requests=backlog, open_pull_requests=20, unanswered_stale_issues=backlog, open_issues=20,
    )
    assert score == min(100, sum(signal["points"] for signal in signals))
    assert all((signal["points"] > 0) == (signal["effect"] == "raises") for signal in signals)
