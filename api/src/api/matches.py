"""Stage 1 resume-to-job match search (build step 4).

Reads the resume vector from Redis without numpy, searches through `VectorIndex` with
optional filters, and hydrates the ranked jobs from Postgres. Stage 2 reranking,
explanations, gaps, and seniority fit build on top of this in step 5.
"""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from redis import Redis
from sqlalchemy import select, true
from sqlalchemy.orm import Session

from api.errors import ApiError, ErrorResponse
from api.resumes import get_redis, load_resume
from core.db import iter_session
from core.models import Company, Job
from core.resumes import ResumeStore
from core.vector_index import SearchFilters, VectorIndex, get_vector_index

router = APIRouter(prefix="/resumes", tags=["matches"])

SessionDep = Annotated[Session, Depends(iter_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]
MAX_BIGINT = (1 << 63) - 1


def get_index(session: SessionDep) -> VectorIndex:
    return get_vector_index(session)


VectorIndexDep = Annotated[VectorIndex, Depends(get_index)]


class MatchItem(BaseModel):
    job_id: int
    title: str
    company_name: str
    location_raw: str | None
    posted_at: datetime | None
    url: str
    score: float


class MatchListResponse(BaseModel):
    resume_id: str
    items: list[MatchItem]


@router.get(
    "/{resume_id}/matches",
    response_model=MatchListResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Unknown or expired resume"},
        409: {"model": ErrorResponse, "description": "Resume is not ready yet"},
    },
)
def list_matches(
    resume_id: str,
    session: SessionDep,
    redis: RedisDep,
    index: VectorIndexDep,
    company: Annotated[int | None, Query(ge=1, le=MAX_BIGINT)] = None,
    location: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    posted_after: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
) -> MatchListResponse:
    """Rank open Canadian English jobs against the parsed resume via stage 1 vector search."""
    store = ResumeStore(redis)
    resume = load_resume(store, resume_id)
    if resume.status != "ready":
        raise ApiError(409, "not_ready", "This resume isn't ready to match yet.")

    vector = store.resume_vector_list(resume.id)
    if vector is None:
        return MatchListResponse(resume_id=resume.id, items=[])

    normalized_location = location.strip() if location is not None else None
    filters = SearchFilters(
        company_id=company,
        location=normalized_location or None,
        posted_after=posted_after,
    )
    hits = index.search(vector, k=limit, filters=filters)
    if not hits:
        return MatchListResponse(resume_id=resume.id, items=[])

    # Project only the columns needed for MatchItem (skip job_vector and description_text),
    # and re-check eligibility so a stale external index (M1) never leaks closed jobs.
    rows = session.execute(
        select(
            Job.id,
            Job.title,
            Company.name.label("company_name"),
            Job.location_raw,
            Job.posted_at,
            Job.url,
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

    items: list[MatchItem] = []
    for hit in hits:
        row = by_id.get(hit.job_id)
        if row is None:
            continue
        items.append(
            MatchItem(
                job_id=row.id,
                title=row.title,
                company_name=row.company_name,
                location_raw=row.location_raw,
                posted_at=row.posted_at,
                url=row.url,
                score=hit.score,
            )
        )
    return MatchListResponse(resume_id=resume.id, items=items)
