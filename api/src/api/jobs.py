"""Jobs endpoints. Only open, Canadian postings are listed (M0.5 plan)."""

from datetime import UTC, date, datetime, time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from api.cursor import Cursor, encode_cursor, parse_cursor
from api.schemas import (
    MAX_BIGINT,
    CompanyFilter,
    CompanyParam,
    ErrorDetail,
    FiltersResponse,
    JobDetail,
    JobListItem,
    JobListResponse,
    LocationParam,
)
from core.db import iter_session
from core.models import Company, Job

router = APIRouter()

SessionDep = Annotated[Session, Depends(iter_session)]


def after_cursor(cursor: Cursor):
    """Rows that sort after `cursor` in (posted_at DESC NULLS LAST, id DESC) order."""
    if cursor.posted_at is None:
        # Already in the undated tail: only smaller ids among the NULLs remain.
        return and_(Job.posted_at.is_(None), Job.id < cursor.id)
    return or_(
        Job.posted_at < cursor.posted_at,
        and_(Job.posted_at == cursor.posted_at, Job.id < cursor.id),
        Job.posted_at.is_(None),  # NULL < anything is NULL, so undated rows need their own branch
    )


@router.get(
    "/jobs",
    response_model=JobListResponse,
    responses={400: {"model": ErrorDetail, "description": "Invalid cursor"}},
)
def list_jobs(
    session: SessionDep,
    cursor: Annotated[Cursor | None, Depends(parse_cursor)],
    company: CompanyParam = None,
    location: LocationParam = None,
    posted_after: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> JobListResponse:
    stmt = (
        select(Job, Company.name)
        .join(Company, Company.id == Job.company_id)
        .where(Job.status == "open", Job.is_canada)
    )
    if company is not None:
        stmt = stmt.where(Job.company_id == company)
    if location is not None:
        # autoescape: a typed "%" or "_" is matched literally, not as a wildcard.
        stmt = stmt.where(Job.location_raw.icontains(location, autoescape=True))
    if posted_after is not None:
        stmt = stmt.where(Job.posted_at >= datetime.combine(posted_after, time.min, tzinfo=UTC))
    if cursor is not None:
        stmt = stmt.where(after_cursor(cursor))
    stmt = stmt.order_by(Job.posted_at.desc().nulls_last(), Job.id.desc()).limit(limit + 1)

    rows = session.execute(stmt).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = [
        JobListItem(
            id=job.id,
            title=job.title,
            company_name=company_name,
            location_raw=job.location_raw,
            posted_at=job.posted_at,
            url=job.url,
        )
        for job, company_name in rows
    ]
    next_cursor = None
    if has_more:
        last = rows[-1].Job
        next_cursor = encode_cursor(Cursor(posted_at=last.posted_at, id=last.id))
    return JobListResponse(items=items, next_cursor=next_cursor)


SNIPPET_CHARS = 250


def make_snippet(text: str | None, limit: int = SNIPPET_CHARS) -> str | None:
    """The start of the description, cut at a sentence or word boundary."""
    if not text:
        return None
    text = " ".join(text.split())  # collapse the newlines and runs of spaces left by HTML
    if len(text) <= limit:
        return text
    cut = text[:limit]
    sentence_end = cut.rfind(". ")
    if sentence_end >= limit // 2:  # a full sentence, if it isn't too short
        return cut[: sentence_end + 1]
    space = cut.rfind(" ")
    return (cut[:space] if space > 0 else cut).rstrip(",;:-") + "…"


@router.get(
    "/jobs/{job_id}",
    response_model=JobDetail,
    responses={404: {"model": ErrorDetail, "description": "Job not found"}},
)
def get_job(job_id: Annotated[int, Path(ge=1, le=MAX_BIGINT)], session: SessionDep) -> JobDetail:
    row = session.execute(
        select(Job, Company.name)
        .join(Company, Company.id == Job.company_id)
        .where(Job.id == job_id, Job.is_canada)
    ).one_or_none()
    # Missing and non-Canadian look the same from outside; closed jobs are still returned.
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    job, company_name = row
    return JobDetail(
        id=job.id,
        title=job.title,
        company_name=company_name,
        location_raw=job.location_raw,
        posted_at=job.posted_at,
        url=job.url,
        status=job.status,
        snippet=make_snippet(job.description_text),
    )


@router.get("/meta/filters", response_model=FiltersResponse)
def get_filters(session: SessionDep) -> FiltersResponse:
    """Dropdown options: only companies that have at least one listed job."""
    job_count = func.count(Job.id)
    rows = session.execute(
        select(Company.id, Company.name, job_count)
        .join(Job, Job.company_id == Company.id)
        .where(Job.status == "open", Job.is_canada)  # the same rows /jobs lists
        .group_by(Company.id, Company.name)
        .order_by(Company.name, Company.id)
    ).all()
    return FiltersResponse(
        companies=[CompanyFilter(id=id_, name=name, job_count=n) for id_, name, n in rows]
    )
