"""Seniority: a job's level, and how well it fits a resume's level (build step 5b).

A job's level comes from its title when the title says it ("Senior", "Intern"), else from
the years of experience its must-have requirements ask for. A job that says neither has no
level and is treated as sitting between junior and mid. Level changes a match's rank; it
never hides a job.

The factors in _FIT are judgement calls, not learned weights; revisit them with the eval
set (step 8).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Literal, get_args

Level = Literal["intern", "new_grad", "junior", "mid", "senior", "staff_plus"]
LEVELS: tuple[Level, ...] = get_args(Level)
Degree = Literal["bachelor", "master", "phd"]
_DEGREES: tuple[Degree, ...] = get_args(Degree)

# --- years of experience ------------------------------------------------------------

_WORDS = {
    w: n
    for n, w in enumerate(
        ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), start=1
    )
}
_NUMBER = rf"(?:\d{{1,2}}(?:\.\d)?|{'|'.join(_WORDS)})"
# "5+ years", "2 to 3 years", "3 - 5 yrs"; the lower bound is what the job requires.
_YEARS = re.compile(
    rf"(?<![\d.])\b(?P<low>{_NUMBER})\s*\+?\s*(?:(?:-|–|—|to)\s*{_NUMBER}\s*\+?\s*)?"
    r"(?:years?|yrs?)\b(?!\s*(?:old|of age|of (?:university|college|study|education)))",
    re.I,
)
_UPPER_BOUND = re.compile(
    r"\b(?:less|fewer|no more) than\s*$|\bup to\s*$|\b(?:last|past)\s*$", re.I
)
# Larger numbers are company history ("20 years in business"), not a requirement.
MAX_YEARS = 15


def required_years(requirements: Iterable[str]) -> float | None:
    """The most years of experience any of these requirements asks for, if any does."""
    found: list[float] = []
    for text in requirements:
        for match in _YEARS.finditer(text):
            if _UPPER_BOUND.search(text[: match.start()]):
                continue
            low = match["low"].lower()
            years = float(_WORDS.get(low, low))
            if years <= MAX_YEARS:
                found.append(years)
    return max(found, default=None)


def level_for_years(years: float) -> Level:
    if years < 1:
        return "new_grad"
    if years < 3:
        return "junior"
    if years < 5:
        return "mid"
    return "senior"


# --- job level ----------------------------------------------------------------------

_INTERN = re.compile(r"\b(?:intern|internship|co-?op)\b", re.I)
_NEW_GRAD = re.compile(
    r"\bnew[ -]?grad(?:uate)?s?\b|\b(?:university|recent) graduates?\b|\bgraduate program\b"
    r"|\bearly[ -]career\b|\bentry[ -]level\b|\brotational program\b",
    re.I,
)
_STAFF_PLUS = re.compile(
    r"\b(?:(?<!chief of )staff|principal|distinguished|fellow|director|vp|vice president"
    r"|head of|chief(?! of staff))\b"
    # People managers; product, program and account managers are judged by their years.
    r"|\bengineering manager\b|\bengineer manager\b|^(?:senior |sr\.? )?manager\b",
    re.I,
)
_SENIOR = re.compile(r"\b(?:senior|sr|lead|architect|iv)\b", re.I)
_JUNIOR = re.compile(r"\b(?:junior|jr)\b", re.I)
_MID = re.compile(r"\b(?:intermediate|manager|iii|3)\b", re.I)
_SECOND = re.compile(r"\b(?:II|2)\b")
_FIRST = re.compile(r"\b(?:associate|(?-i:I)|1)\b", re.I)


def job_level(title: str, must_requirements: Iterable[str]) -> tuple[Level | None, float | None]:
    """(level, years of experience asked for); either is None when the posting is silent."""
    years = required_years(must_requirements)
    if _INTERN.search(title):
        # Years in an internship posting are limits or schooling, not a requirement.
        return "intern", None
    if _NEW_GRAD.search(title):
        return "new_grad", years
    if _STAFF_PLUS.search(title):
        return "staff_plus", years
    if _SENIOR.search(title):
        return "senior", years
    if _JUNIOR.search(title):
        return "junior", years
    by_years = level_for_years(years) if years is not None else None
    if _MID.search(title):
        return (by_years if by_years == "senior" else "mid"), years
    if by_years is not None:
        # "Engineer II" with 1.5 years is still no entry-level job.
        floor: Level = "junior" if _SECOND.search(title) else "new_grad"
        return max(by_years, floor, key=LEVELS.index), years
    if _SECOND.search(title):
        return "mid", None
    if _FIRST.search(title):
        return "junior", None
    return None, None


# --- fit ----------------------------------------------------------------------------

# Rows: the resume's level. Columns: the job's level, in LEVELS order.
_FIT: dict[Level, tuple[float, ...]] = {
    "intern": (1.0, 0.9, 0.5, 0.35, 0.2, 0.1),
    "new_grad": (0.5, 1.0, 0.95, 0.65, 0.3, 0.1),
    "junior": (0.2, 0.8, 1.0, 0.85, 0.45, 0.15),
    "mid": (0.05, 0.4, 0.8, 1.0, 0.75, 0.35),
    "senior": (0.05, 0.2, 0.45, 0.85, 1.0, 0.75),
    "staff_plus": (0.05, 0.1, 0.3, 0.6, 0.9, 1.0),
}
# From this factor on, a job counts as being at the resume's level.
SAME_LEVEL = 0.7
# From this factor on, the nearest jobs are always considered, however senior the rest are.
WORTH_SCORING = 0.5


def level_fit(resume: Level | None, job: Level | None) -> float:
    """Ranking factor, 0-1. An unknown resume level changes nothing."""
    if resume is None:
        return 1.0
    row = _FIT[resume]
    if job is None:
        return (row[LEVELS.index("junior")] + row[LEVELS.index("mid")]) / 2
    return row[LEVELS.index(job)]


def near_levels(resume: Level) -> tuple[Level, ...]:
    """Job levels whose postings are always considered for this resume."""
    return tuple(job for job in LEVELS if level_fit(resume, job) >= WORTH_SCORING)


LevelGap = Literal["above", "below"]


def level_gap(resume: Level | None, job: Level | None) -> LevelGap | None:
    """Whether the job is clearly above or below the resume's level."""
    if resume is None or job is None or level_fit(resume, job) >= SAME_LEVEL:
        return None
    return "above" if LEVELS.index(job) > LEVELS.index(resume) else "below"


# --- degrees (student roles) --------------------------------------------------------

_DEGREE_PATTERNS: dict[Degree, re.Pattern[str]] = {
    "phd": re.compile(r"\bph\.?\s?d\b|\bdoctora(?:l|te)\b", re.I),
    "master": re.compile(
        r"\bmaster(?:['’]?s\b|\s+of\b)|\b(?:m\.?sc|m\.?eng|mba)\b|(?-i:\bMS\b(?!\s+Office))", re.I
    ),
    "bachelor": re.compile(
        r"\bbachelor(?:['’]?s)?\b|\bundergrad(?:uate)?\b|\b(?:b\.?sc|b\.?eng|b\.?a\.?sc)\b"
        r"|(?-i:\bBS\b)",
        re.I,
    ),
}
# How much a student role that needs a higher degree than the resume has still counts.
DEGREE_FACTOR = 0.4


def degrees_in(text: str) -> list[Degree]:
    """Degrees a text names, lowest first."""
    return [d for d in _DEGREES if _DEGREE_PATTERNS[d].search(text)]


def required_degree(title: str, must_requirements: Iterable[str]) -> Degree | None:
    """The lowest degree a student role accepts; the title wins ("PhD Data Scientist, Intern")."""
    named = degrees_in(title) or [d for text in must_requirements for d in degrees_in(text)]
    return min(named, key=_DEGREES.index, default=None)


def missing_degree(
    resume: Degree | None, job_level: Level | None, title: str, must_requirements: Iterable[str]
) -> Degree | None:
    """The degree an intern or new-grad role asks for beyond the resume's, if any.

    Other jobs are left alone: they nearly always accept experience instead.
    """
    if resume is None or job_level not in ("intern", "new_grad"):
        return None
    needed = required_degree(title, must_requirements)
    if needed is None or _DEGREES.index(needed) <= _DEGREES.index(resume):
        return None
    return needed
