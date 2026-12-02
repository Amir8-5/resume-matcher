"""Seed list of Greenhouse boards (worker/seeds/greenhouse.toml)."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

# Relative to the repo root locally, and to /app in the worker image (the Dockerfile
# copies the whole worker/ folder there), so running from either place finds it.
DEFAULT_SEED_PATH = Path("worker/seeds/greenhouse.toml")


@dataclass(frozen=True)
class Board:
    token: str
    name: str


def load_boards(path: Path = DEFAULT_SEED_PATH) -> list[Board]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    boards = [Board(token=b["token"], name=b["name"]) for b in data.get("boards", [])]
    tokens = [b.token for b in boards]
    duplicates = sorted({t for t in tokens if tokens.count(t) > 1})
    if duplicates:
        raise ValueError(f"duplicate board tokens in {path}: {', '.join(duplicates)}")
    return boards
