from pathlib import Path

import pytest

from worker.greenhouse.seeds import load_boards

REPO_SEEDS = Path(__file__).parents[1] / "seeds" / "greenhouse.toml"


def test_repo_seed_file_loads() -> None:
    boards = load_boards(REPO_SEEDS)
    assert len(boards) == 26
    assert {"faire", "d2l", "geotab", "hootsuite"} <= {b.token for b in boards}
    assert all(b.name for b in boards)


def test_duplicate_tokens_are_rejected(tmp_path: Path) -> None:
    seeds = tmp_path / "s.toml"
    seeds.write_text(
        '[[boards]]\ntoken = "a"\nname = "A"\n[[boards]]\ntoken = "a"\nname = "A2"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate"):
        load_boards(seeds)
