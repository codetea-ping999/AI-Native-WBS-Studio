from pathlib import Path

import pytest


@pytest.fixture
def sample_wbs() -> str:
    return (Path(__file__).parents[1] / "examples" / "sample-project" / "wbs.md").read_text(
        encoding="utf-8"
    )
