"""Resume-to-job matches (build steps 4 and 5).

Stage 1 finds the nearest jobs through `VectorIndex`, with optional filters: the nearest
overall, plus the nearest at the resume's level. Most postings are senior, so without the
second search nearly all internships would be cut before they were scored. Stage 2
(`core.coverage`) compares every requirement of those jobs with the resume's bullets, and
the result is scaled by how well the levels fit (`core.levels`).
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel
from redis import Redis
from sqlalchemy import func, select, true
from sqlalchemy.orm import Session

from api.errors import ApiError, ErrorResponse
from api.limits import VisitorDep, check_match_detail, check_match_search
from api.resumes import get_redis, load_resume
from core.coverage import Coverage, Judgement, Reason, Requirement, ResumeProfile, score_job
from core.db import iter_session
from core.levels import (
    DEGREE_FACTOR,
    Degree,
    Level,
    LevelGap,
    level_fit,
    level_gap,
    missing_degree,
    near_levels,
)
from core.models import Company, Job, JobChunk
from core.resumes import Resume, ResumeStore, SectionKind
from core.vector_index import SearchFilters, SearchHit, VectorIndex, get_vector_index

router = APIRouter(prefix="/resumes", tags=["matches"])

SessionDep = Annotated[Session, Depends(iter_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]
MAX_BIGINT = (1 << 63) - 1
# How many of the nearest jobs stage 2 reranks, overall and again at the resume's level.
CANDIDATES = 200


def get_index(session: SessionDep) -> VectorIndex:
    return get_vector_index(session)


VectorIndexDep = Annotated[VectorIndex, Depends(get_index)]


RequirementKind = Literal["must", "nice"]


class SkillCount(BaseModel):
    """Requirements that name a skill: how many the resume shows, out of how many."""

    covered: int
    total: int


class MatchItem(BaseModel):
    job_id: int
    title: str
    company_name: str
    location_raw: str | None
    posted_at: datetime | None
    url: str
    # For ordering only; None when the posting has no requirement to compare.
    score: float | None
    # None when the posting doesn't say.
    level: Level | None
    min_years: float | None
    # Set when the job is clearly above or below the resume's level.
    level_gap: LevelGap | None
    # The degree a student role asks for beyond the resume's.
    missing_degree: Degree | None
    must: SkillCount
    nice: SkillCount
    # Locations of identical postings that were folded into this one.
    also_in: list[str]


class MatchListResponse(BaseModel):
    resume_id: str
    # The level jobs were ranked for; None when unknown.
    level: Level | None
    items: list[MatchItem]


class EvidenceBullet(BaseModel):
    section: SectionKind
    entry: str | None
    text: str


class SkillMatch(BaseModel):
    requirement: str
    kind: RequirementKind
    skills: list[str]
    bullet: EvidenceBullet
    years_not_checked: bool


class PossibleMatch(BaseModel):
    requirement: str
    kind: RequirementKind
    bullet: EvidenceBullet


class SkillGap(BaseModel):
    requirement: str
    kind: RequirementKind
    # The posting names these; any one of them would have covered it.
    skills: list[str]


class UnclearRequirement(BaseModel):
    requirement: str
    kind: RequirementKind


class UnassessedRequirement(BaseModel):
    requirement: str
    kind: RequirementKind
    reason: Reason


class MatchDetail(BaseModel):
    resume_id: str
    job_id: int
    must: SkillCount
    nice: SkillCount
    matched: list[SkillMatch]
    possible: list[PossibleMatch]
    gaps: list[SkillGap]
    unclear: list[UnclearRequirement]
    not_assessed: list[UnassessedRequirement]


@dataclass
class JobRequirements:
    requirements: list[Requirement] = field(default_factory=list)
    vectors: list[bytes] = field(default_factory=list)


def _ready_resume(store: ResumeStore, resume_id: str) -> Resume:
    resume = load_resume(store, resume_id)
    if resume.status != "ready":
        raise ApiError(409, "not_ready", "This resume isn't ready to match yet.")
    return resume


def _load_requirements(session: Session, job_ids: Sequence[int]) -> dict[int, JobRequirements]:
    # vector_send returns pgvector's binary format, which numpy reads directly; parsing
    # ~2,000 vectors from text takes longer than the rest of the request.
    rows = session.execute(
        select(
            JobChunk.job_id,
            JobChunk.text,
            JobChunk.kind,
            JobChunk.weight,
            func.vector_send(JobChunk.embedding).label("vector"),
        )
        .where(JobChunk.job_id.in_(job_ids))
        .order_by(JobChunk.job_id, JobChunk.position)
    )
    by_job: dict[int, JobRequirements] = defaultdict(JobRequirements)
    for row in rows:
        by_job[row.job_id].requirements.append(Requirement(row.text, row.kind, row.weight))
        by_job[row.job_id].vectors.append(bytes(row.vector))
    return by_job


def _decode(vectors: Sequence[bytes]) -> np.ndarray:
    # Header: dimension and an unused field, 2 bytes each; then big-endian float32s.
    return np.stack([np.frombuffer(v, dtype=">f4", offset=4) for v in vectors]).astype(np.float32)


def _score_jobs(profile: ResumeProfile, jobs: dict[int, JobRequirements]) -> dict[int, Coverage]:
    """Compare all requirements in one matrix product, then judge them job by job."""
    vectors = [v for job in jobs.values() for v in job.vectors]
    if not vectors:
        return {}
    best = profile.best_bullets(_decode(vectors))
    out: dict[int, Coverage] = {}
    start = 0
    for job_id, job in jobs.items():
        end = start + len(job.requirements)
        out[job_id] = score_job(profile, job.requirements, best[start:end])
        start = end
    return out


def _count(coverage: Coverage, kind: RequirementKind) -> SkillCount:
    tally = coverage.tally(kind)
    return SkillCount(covered=tally.covered, total=tally.total)


NOTHING = Coverage((), None)


def _candidates(
    index: VectorIndex, vector: list[float], filters: SearchFilters, level: Level | None
) -> list[SearchHit]:
    hits = index.search(vector, k=CANDIDATES, filters=filters)
    if level is not None:
        near = replace(filters, levels=near_levels(level))
        seen = {hit.job_id for hit in hits}
        extra = index.search(vector, k=CANDIDATES, filters=near)
        hits = hits + [hit for hit in extra if hit.job_id not in seen]
    return hits


@router.get(
    "/{resume_id}/matches",
    response_model=MatchListResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Unknown or expired resume"},
        409: {"model": ErrorResponse, "description": "Resume is not ready yet"},
        429: {"model": ErrorResponse, "description": "Rate limit; see Retry-After"},
    },
)
def list_matches(
    resume_id: str,
    session: SessionDep,
    redis: RedisDep,
    index: VectorIndexDep,
    visitor: VisitorDep,
    company: Annotated[int | None, Query(ge=1, le=MAX_BIGINT)] = None,
    location: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    posted_after: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
) -> MatchListResponse:
    """Rank open Canadian English jobs by covered requirements and fit with the resume's level.

    Jobs at another level rank lower; they are never left out."""
    store = ResumeStore(redis)
    resume = _ready_resume(store, resume_id)
    check_match_search(redis, visitor)

    vector = store.resume_vector_list(resume.id)
    if vector is None:
        return MatchListResponse(resume_id=resume.id, level=resume.level, items=[])

    normalized_location = location.strip() if location is not None else None
    filters = SearchFilters(
        company_id=company,
        location=normalized_location or None,
        posted_after=posted_after,
    )
    hits = _candidates(index, vector, filters, resume.level)
    if not hits:
        return MatchListResponse(resume_id=resume.id, level=resume.level, items=[])

    # Project only the columns needed for MatchItem (skip job_vector and description_text),
    # and re-check eligibility so a stale external index (M1) never leaks closed jobs.
    rows = session.execute(
        select(
            Job.id,
            Job.title,
            Job.company_id,
            Company.name.label("company_name"),
            Job.location_raw,
            Job.posted_at,
            Job.url,
            Job.level,
            Job.min_years,
        )
        .join(Company, Company.id == Job.company_id)
        .where(
            Job.id.in_([hit.job_id for hit in hits]),
            Job.status == "open",
            Job.is_canada == true(),
            Job.language == "en",
        )
    ).all()
    by_id = {row.id: row for row in rows}

    requirements = _load_requirements(session, list(by_id))
    profile = ResumeProfile(resume.bullets, store.bullet_vectors(resume.id))
    coverage = _score_jobs(profile, requirements)

    degree_gaps = {
        row.id: missing_degree(
            resume.degree,
            row.level,
            row.title,
            [r.text for r in requirements[row.id].requirements if r.kind == "must"],
        )
        for row in rows
    }
    scores: dict[int, float] = {}
    for row in rows:
        covered = coverage.get(row.id, NOTHING).score
        if covered is not None:
            factor = DEGREE_FACTOR if degree_gaps[row.id] else 1.0
            scores[row.id] = covered * level_fit(resume.level, row.level) * factor

    def rank(hit: SearchHit) -> tuple[bool, float, float, int]:
        score = scores.get(hit.job_id)
        return (score is None, -(score or 0.0), -hit.score, hit.job_id)

    items: list[MatchItem] = []
    seen: dict[tuple, MatchItem] = {}
    for hit in sorted((h for h in hits if h.job_id in by_id), key=rank):
        row = by_id[hit.job_id]
        texts = tuple(r.text for r in requirements[row.id].requirements)
        key = (row.company_id, row.title.strip().lower(), texts)
        # Without requirements there is nothing to tell two postings apart by.
        first = seen.get(key) if texts else None
        if first is not None:
            place = row.location_raw
            if place and place != first.location_raw and place not in first.also_in:
                first.also_in.append(place)
            continue
        found = coverage.get(row.id, NOTHING)
        item = MatchItem(
            job_id=row.id,
            title=row.title,
            company_name=row.company_name,
            location_raw=row.location_raw,
            posted_at=row.posted_at,
            url=row.url,
            score=scores.get(row.id),
            level=row.level,
            min_years=row.min_years,
            level_gap=level_gap(resume.level, row.level),
            missing_degree=degree_gaps[row.id],
            must=_count(found, "must"),
            nice=_count(found, "nice"),
            also_in=[],
        )
        seen[key] = item
        items.append(item)
    return MatchListResponse(resume_id=resume.id, level=resume.level, items=items[:limit])


def _evidence(judgement: Judgement) -> EvidenceBullet:
    bullet = judgement.bullet
    assert bullet is not None  # matched and possible always carry one
    return EvidenceBullet(section=bullet.section, entry=bullet.entry, text=bullet.text)


@router.get(
    "/{resume_id}/matches/{job_id}",
    response_model=MatchDetail,
    responses={
        404: {"model": ErrorResponse, "description": "Unknown or expired resume, or closed job"},
        409: {"model": ErrorResponse, "description": "Resume is not ready yet"},
        429: {"model": ErrorResponse, "description": "Rate limit; see Retry-After"},
    },
)
def get_match(
    resume_id: str,
    job_id: Annotated[int, Path(ge=1, le=MAX_BIGINT)],
    session: SessionDep,
    redis: RedisDep,
    visitor: VisitorDep,
) -> MatchDetail:
    """Every requirement of one job: what the resume shows, what's missing, what's unclear."""
    store = ResumeStore(redis)
    resume = _ready_resume(store, resume_id)
    check_match_detail(redis, visitor)
    eligible = session.scalar(
        select(Job.id).where(
            Job.id == job_id,
            Job.status == "open",
            Job.is_canada == true(),
            Job.language == "en",
        )
    )
    if eligible is None:
        raise ApiError(404, "job_not_found", "This posting isn't open anymore.")

    profile = ResumeProfile(resume.bullets, store.bullet_vectors(resume.id))
    coverage = _score_jobs(profile, _load_requirements(session, [job_id])).get(job_id, NOTHING)
    detail = MatchDetail(
        resume_id=resume.id,
        job_id=job_id,
        must=_count(coverage, "must"),
        nice=_count(coverage, "nice"),
        matched=[],
        possible=[],
        gaps=[],
        unclear=[],
        not_assessed=[],
    )
    for j in coverage.judgements:
        base = {"requirement": j.requirement.text, "kind": j.requirement.kind}
        match j.outcome:
            case "matched":
                detail.matched.append(
                    SkillMatch(
                        **base,
                        skills=list(j.skills),
                        bullet=_evidence(j),
                        years_not_checked=j.years_not_checked,
                    )
                )
            case "possible":
                detail.possible.append(PossibleMatch(**base, bullet=_evidence(j)))
            case "gap":
                detail.gaps.append(SkillGap(**base, skills=list(j.skills)))
            case "unclear":
                detail.unclear.append(UnclearRequirement(**base))
            case "not_assessed":
                detail.not_assessed.append(UnassessedRequirement(**base, reason=j.reason))
    return detail
