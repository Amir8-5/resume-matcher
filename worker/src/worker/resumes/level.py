"""Estimate a resume's level from its dates and titles (build step 5b). Pure functions.

- Still studying: intern, or new grad when graduation is only months away. Someone doing a
  graduate degree after years of work is judged by the work instead.
- Otherwise by years of dated work outside internships, counted from the first degree on.
- No dates to go by: no level. The user picks one on the review page.

Only a short note ("graduating May 2028") is kept, never the dates themselves.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from core.levels import Degree, Level, degrees_in, level_for_years
from core.resumes import SectionKind

Block = tuple[SectionKind, list[str]]

# Students this close to graduating look for full-time jobs, not internships.
NEW_GRAD_MONTHS = 8
# A graduate student with this much work behind them isn't looking for an internship.
EXPERIENCED_YEARS = 3
STAFF_YEARS = 6
RECENT_GRAD_MONTHS = 24

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_SEASONS = {"winter": 1, "spring": 4, "summer": 6, "fall": 9, "autumn": 9}


def _point(prefix: str) -> str:
    """A date: "May 2028", "Summer 2025", "05/2024" or "2024"."""
    return (
        rf"(?:(?P<{prefix}name>{_MONTH}|{'|'.join(_SEASONS)})\.?,?\s+"
        rf"|(?P<{prefix}num>0?[1-9]|1[0-2])/)?(?P<{prefix}year>(?:19|20)\d{{2}})"
    )


_DATES = re.compile(
    rf"\b{_point('a')}\b"
    rf"(?:\s*(?:-|–|—|to)\s*(?:{_point('b')}|(?P<now>present|current|now|ongoing))\b)?",
    re.I,
)
_STUDENT_ROLE = re.compile(
    r"\b(?:intern|internship|co-?op|student|teaching assistant|research assistant)\b", re.I
)
_IN_PROGRESS = re.compile(r"\b(?:expected|anticipated|candidate|pursuing|in progress)\b", re.I)
_NOT_A_DEGREE = re.compile(
    r"\b(?:high school|secondary|dean['’]?s|awards?|scholarships?|hono(?:u)?rs?|certificat\w+)\b",
    re.I,
)
_STAFF_TITLE = re.compile(
    r"\b(?:staff|principal|distinguished|director|vp|vice president|head of)\b"
    r"|\bengineering manager\b",
    re.I,
)
_BULLET = re.compile(r"^\s*[•·▪◦●○■□➢►▸‣⁃\-–—*]\s+")


@dataclass(frozen=True)
class Estimate:
    level: Level | None = None
    note: str | None = None
    degree: Degree | None = None


@dataclass(frozen=True)
class _Span:
    """Months since year 0; `has_start` is False for a single date."""

    start: int
    end: int
    has_start: bool
    ongoing: bool
    # The end names a month, not just a year.
    exact: bool


def _month(match: re.Match[str], prefix: str) -> int | None:
    name, number = match[f"{prefix}name"], match[f"{prefix}num"]
    if number:
        return int(number)
    if not name:
        return None
    name = name.lower()
    return _SEASONS.get(name) or _MONTHS.index(name[:3]) + 1


def _index(year: int, month: int) -> int:
    return year * 12 + month - 1


def _spans(line: str, today: int) -> Iterator[_Span]:
    for m in _DATES.finditer(line):
        start_month = _month(m, "a")
        if m["now"]:
            yield _Span(_index(int(m["ayear"]), start_month or 1), today, True, True, True)
        elif m["byear"]:
            end_month = _month(m, "b")
            start = _index(int(m["ayear"]), start_month or 1)
            # "2024 - 2025" says little; count it as one year, not two.
            end = _index(int(m["byear"]), end_month or start_month or 1)
            yield _Span(start, end, True, False, end_month is not None)
        else:
            # Year only: assume a spring graduation.
            at = _index(int(m["ayear"]), start_month or 5)
            yield _Span(at, at, False, False, start_month is not None)


def _lines(blocks: list[Block], kind: SectionKind) -> list[str]:
    return [line for k, lines in blocks if k == kind for line in lines]


def _show(month: int, exact: bool) -> str:
    year, m = divmod(month, 12)
    return f"{_MONTHS[m].title()} {year}" if exact else str(year)


def _work_months(lines: list[str], since: int | None, today: int) -> int:
    """Months covered by dated roles, leaving out internships and other student roles."""
    covered: set[int] = set()
    for i, line in enumerate(lines):
        if _BULLET.match(line):
            continue
        for span in _spans(line, today):
            # The title can be on the line before or after the dates.
            nearby = [line, *(x for x in lines[max(0, i - 1) : i + 2] if not _BULLET.match(x))]
            if any(_STUDENT_ROLE.search(x) for x in nearby) or not span.has_start:
                continue
            start = max(span.start, since) if since is not None else span.start
            covered.update(range(start, min(span.end, today)))
    return len(covered)


def _years_text(months: int) -> str:
    if months < 12:
        return "less than a year of work experience"
    years = round(months / 12)
    return f"about {years} {'year' if years == 1 else 'years'} of work experience"


def estimate_level(blocks: list[Block], today: date) -> Estimate:
    now = _index(today.year, today.month)
    education = _lines(blocks, "education")
    experience = _lines(blocks, "experience")
    degree = max(
        (d for line in education for d in degrees_in(line)),
        key=("bachelor", "master", "phd").index,
        default=None,
    )

    school = [line for line in education if not _NOT_A_DEGREE.search(line)]
    if not any(True for line in school for _ in _spans(line, now)):
        school = education
    spans = [(span, line) for line in school for span in _spans(line, now)]
    graduation = max((span for span, _ in spans), key=lambda s: s.end, default=None)
    studying = any(
        span.ongoing
        or span.end > now
        # "Expected 2026", read in December 2026.
        or (not span.exact and span.end // 12 == today.year and _IN_PROGRESS.search(line))
        for span, line in spans
    ) or (not spans and any(_IN_PROGRESS.search(line) for line in education))

    if studying:
        known = graduation is not None and not graduation.ongoing and graduation.end >= now
        note = (
            f"graduating {_show(graduation.end, graduation.exact)}" if known else "still studying"
        )
        months = _work_months(experience, None, now)
        # Undergrads' club and part-time roles add up, so only graduate students count here.
        if degree in ("master", "phd") and months >= EXPERIENCED_YEARS * 12:
            return Estimate(level_for_years(months / 12), f"{_years_text(months)}, {note}", degree)
        soon = known and graduation.end - now <= NEW_GRAD_MONTHS
        return Estimate("new_grad" if soon else "intern", note, degree)

    # Work before the first degree was most likely part-time or unrelated.
    first_degree = min((span.end for span, _ in spans), default=None)
    months = _work_months(experience, first_degree, now)
    years = months / 12
    if graduation is None and months == 0:
        return Estimate(degree=degree)
    if graduation is not None and years < 1 and now - graduation.end > RECENT_GRAD_MONTHS:
        # Years since graduating, but no work we could date: don't guess.
        return Estimate(degree=degree)
    level = level_for_years(years)
    if years >= STAFF_YEARS and any(
        _STAFF_TITLE.search(line) for line in experience if not _BULLET.match(line)
    ):
        level = "staff_plus"
    note = _years_text(months)
    if graduation is not None and years < 1:
        note = f"graduated {_show(graduation.end, graduation.exact)}, {note}"
    return Estimate(level, note, degree)
