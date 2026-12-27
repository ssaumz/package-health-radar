import pytest

from app import github


@pytest.fixture(autouse=True)
def fresh_github_budget():
    """Rate-limit state is process-wide; no test should inherit another's."""
    github.coordinator.reset()
    yield
    github.coordinator.reset()
