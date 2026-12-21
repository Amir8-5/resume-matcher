"""Stage 2: how well a resume covers a job's requirements (build step 5a).

Each requirement is judged once:
- it names dictionary skills: matched if the resume shows any of them, else a gap;
- it asks for a degree, years of experience or travel: not assessed;
- anything else: a "possible" match if an Experience or Projects bullet is similar
  enough, else "unclear". Unclear traits and logistics ("passion for community",
  "available in summer") don't count against the job: no resume shows them.

Only named skills are counted ("4 of 6 must-have skills"). In a small
labeled sample only about half of the similarity matches were right, so those are shown
as possible, move the ranking only a little, and are never turned into gaps.

Raw e5 similarities all sit in a narrow band, so vectors are centered first: the mean
requirement and mean bullet vectors (data/centering.json) are subtracted.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import TYPE_CHECKING, Literal

import numpy as np

from core.resumes import Bullet
from core.skills import find_skills, shows

if TYPE_CHECKING:
    from numpy.typing import NDArray

Outcome = Literal["matched", "possible", "gap", "unclear", "not_assessed"]
Reason = Literal["degree", "years", "travel"]

# Centered similarity from which a bullet is shown as a possible match.
POSSIBLE_CUTOFF = 0.30
# Ranking credit for similarity rises from 0 at FLOOR to 1 at CEILING, and counts this
# much next to a named skill.
SIMILARITY_FLOOR = 0.10
SIMILARITY_CEILING = 0.40
SIMILARITY_WEIGHT = 0.25
# Pulls jobs with only a few assessed requirements toward PRIOR_SCORE, so one covered
# requirement out of one doesn't outrank eight out of nine.
PRIOR_WEIGHT = 2.0
PRIOR_SCORE = 0.15

# Skills lines resemble almost every requirement, so they only count for named skills.
SIMILARITY_SECTIONS = ("experience", "projects")
_SECTION_RANK = {"experience": 0, "projects": 0, "skills": 1}

_YEARS = re.compile(r"\b\d+\s*\+?\s*(?:(?:-|–|—|to)\s*\d+\s*\+?\s*)?(?:years?|yrs?)\b", re.I)
_TRAVEL = re.compile(
    r"\btravel\b.{0,60}\d\s*%|\d\s*%.{0,30}\btravel\b"
    r"|\b(?:willing\w*|able|ability|comfortable|can)\b.{0,20}\btravel\b",
    re.I,
)
_DEGREE = re.compile(
    r"\b(?:bachelor|master)['’]?s?\b(?=.{0,40}\b(?:degree|in|or)\b)|(?<!high )\bdegree\b"
    r"|\bph\.?d\b|\bgraduation date\b"
    r"|\b(?:b\.?sc|m\.?sc|mba)\b|\bdiploma\b"
    # "BS or MS in ..."; the exact case keeps out words and "MS Office".
    r"|\b(?-i:BS|BA|MS|MA)\b(?=\s*(?:/|,|or\b|in\b))",
    re.I,
)

# Traits, logistics and general CS knowledge. Only the start of a requirement is checked,
# so one that merely ends in "...in a collaborative team" still counts.
_GENERIC = re.compile(
    r"\b(?:passion\w*|curio(?:us|sity)|excited|energi[sz]ed|enthusias\w+|empath\w+|humility"
    r"|self[- ](?:starter|motivated|directed)|team player|adaptab\w+|ambiguity|ambiguous"
    r"|start-?up environment|fast[- ]paced|attention to detail|detail[- ]oriented"
    r"|(?:communication|interpersonal|organi[sz]ational|problem[- ]solving|time management) skills?"
    r"|problem[- ]solv(?:er|ing)|desire to learn"
    r"|(?:ability|eager\w*|willing\w*) to (?:quickly )?learn"
    r"|learn(?:s|ing)? quickly|quickly learn|growth mindset|work ethic|inclusive culture"
    r"|(?:available|availability) (?:during|for|to)|(?:in|based in) (?:the|our) \w* ?office"
    r"|(?:cs|computer science|programming) (?:fundamentals|concepts|principles))\b",
    re.I,
)
GENERIC_PREFIX = 50


@dataclass(frozen=True)
class Requirement:
    text: str
    kind: str  # "must" or "nice"
    weight: float


@dataclass(frozen=True)
class Judgement:
    requirement: Requirement
    outcome: Outcome
    # Ranking credit, 0-1, and how much it counts; not assessed requirements count 0.
    value: float = 0.0
    weight: float = 0.0
    # matched: the skills found on both sides; gap: the skills that are missing.
    skills: tuple[str, ...] = ()
    bullet: Bullet | None = None
    reason: Reason | None = None
    # The requirement also asks for years of experience, which aren't checked yet.
    years_not_checked: bool = False


@dataclass(frozen=True)
class Tally:
    covered: int
    total: int


@dataclass(frozen=True)
class Coverage:
    judgements: tuple[Judgement, ...]
    # None when there is nothing to assess.
    score: float | None

    def tally(self, kind: str) -> Tally:
        """Requirements of this kind that name skills: how many the resume shows."""
        named = [
            j.outcome
            for j in self.judgements
            if j.requirement.kind == kind and j.outcome in ("matched", "gap")
        ]
        return Tally(named.count("matched"), len(named))


@lru_cache(maxsize=50_000)
def _requirement_skills(text: str) -> frozenset[str]:
    # Only for job text: resume text must not outlive the resume in a process-wide cache.
    return find_skills(text)


@lru_cache(maxsize=1)
def _means() -> tuple[NDArray[np.float32], NDArray[np.float32]]:
    data = json.loads((files("core") / "data" / "centering.json").read_text("utf-8"))
    return (
        np.asarray(data["passage_mean"], dtype=np.float32),
        np.asarray(data["query_mean"], dtype=np.float32),
    )


def center(vectors: NDArray[np.float32], mean: NDArray[np.float32]) -> NDArray[np.float32]:
    shifted = vectors - mean
    norms = np.linalg.norm(shifted, axis=1, keepdims=True)
    return shifted / np.where(norms == 0.0, 1.0, norms)


class ResumeProfile:
    """What a resume shows, prepared once and then compared with many jobs."""

    def __init__(self, bullets: Sequence[Bullet], vectors: Mapping[int, NDArray[np.float32]]):
        self._skill_bullets: dict[str, list[Bullet]] = {}
        for bullet in bullets:
            text = f"{bullet.entry} | {bullet.text}" if bullet.entry else bullet.text
            for skill in shows(find_skills(text)):
                self._skill_bullets.setdefault(skill, []).append(bullet)

        self._bullets = [b for b in bullets if b.section in SIMILARITY_SECTIONS and b.id in vectors]
        self._matrix = (
            center(np.stack([vectors[b.id] for b in self._bullets]), _means()[1])
            if self._bullets
            else None
        )

    def best_bullets(self, passages: NDArray[np.float32]) -> list[tuple[Bullet | None, float]]:
        """For each requirement vector, the most similar bullet and its similarity."""
        if self._matrix is None or len(passages) == 0:
            return [(None, 0.0)] * len(passages)
        scores = center(passages, _means()[0]) @ self._matrix.T
        best = scores.argmax(axis=1)
        return [
            (self._bullets[column], float(scores[row, column])) for row, column in enumerate(best)
        ]

    def judge(self, requirement: Requirement, best: tuple[Bullet | None, float]) -> Judgement:
        asks_years = bool(_YEARS.search(requirement.text))
        wanted = _requirement_skills(requirement.text)
        if wanted:
            shared = sorted(s for s in wanted if s in self._skill_bullets)
            if not shared:
                return Judgement(
                    requirement,
                    "gap",
                    0.0,
                    requirement.weight,
                    tuple(sorted(wanted)),
                    years_not_checked=asks_years,
                )
            return Judgement(
                requirement,
                "matched",
                1.0,
                requirement.weight,
                tuple(shared),
                self._evidence(shared, best[0]),
                years_not_checked=asks_years,
            )
        if _DEGREE.search(requirement.text):
            return Judgement(requirement, "not_assessed", reason="degree")
        if asks_years:
            return Judgement(requirement, "not_assessed", reason="years")
        if _TRAVEL.search(requirement.text):
            return Judgement(requirement, "not_assessed", reason="travel")

        bullet, similarity = best
        credit = _credit(similarity)
        weight = requirement.weight * SIMILARITY_WEIGHT
        if bullet is not None and similarity >= POSSIBLE_CUTOFF:
            return Judgement(requirement, "possible", credit, weight, bullet=bullet)
        if _GENERIC.search(requirement.text[:GENERIC_PREFIX]):
            return Judgement(requirement, "unclear")
        return Judgement(requirement, "unclear", credit, weight)

    def _evidence(self, shared: Sequence[str], similar: Bullet | None) -> Bullet:
        """The bullet that shows the most shared skills; work beats a bare skills list."""
        hits: dict[int, int] = {}
        by_id: dict[int, Bullet] = {}
        for skill in shared:
            for bullet in self._skill_bullets[skill]:
                hits[bullet.id] = hits.get(bullet.id, 0) + 1
                by_id[bullet.id] = bullet
        similar_id = similar.id if similar is not None else None
        return min(
            by_id.values(),
            key=lambda b: (
                _SECTION_RANK.get(b.section, 2),
                -hits[b.id],
                b.id != similar_id,
                b.id,
            ),
        )


def _credit(similarity: float) -> float:
    return float(np.interp(similarity, [SIMILARITY_FLOOR, SIMILARITY_CEILING], [0.0, 1.0]))


def score_job(
    profile: ResumeProfile,
    requirements: Sequence[Requirement],
    best: Sequence[tuple[Bullet | None, float]],
) -> Coverage:
    """Judge every requirement of one job; `best` comes from `profile.best_bullets`."""
    judgements = tuple(
        profile.judge(requirement, match)
        for requirement, match in zip(requirements, best, strict=True)
    )
    weight = sum(j.weight for j in judgements)
    if weight == 0.0 and all(j.outcome == "not_assessed" for j in judgements):
        return Coverage(judgements, None)
    total = PRIOR_WEIGHT * PRIOR_SCORE + sum(j.weight * j.value for j in judgements)
    return Coverage(judgements, total / (PRIOR_WEIGHT + weight))
