import json

from scripts import build_demo_data


def test_bundled_sample_data_matches_the_current_scoring_and_safeguards():
    """Regenerate with `python scripts/build_demo_data.py` after changing either."""
    assert json.loads(build_demo_data.OUTPUT.read_text(encoding="utf-8")) == json.loads(build_demo_data.render())
