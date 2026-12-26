"""Response models for the jobs API. They define the JSON shape and the OpenAPI spec
that the web app's generated TypeScript client is built from."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import Query
from pydantic import AfterValidator, BaseModel

# The largest number Postgres can compare an id with; anything above is an error there.
MAX_BIGINT = (1 << 63) - 1


def _no_nul(value: str) -> str:
    if "\x00" in value:  # Postgres text can't hold one
        raise ValueError("must not contain a NUL character")
    return value


# Shared by the jobs list and the matches list.
CompanyParam = Annotated[int | None, Query(ge=1, le=MAX_BIGINT)]
LocationParam = Annotated[
    Annotated[str, AfterValidator(_no_nul)] | None, Query(min_length=1, max_length=100)
]


class JobListItem(BaseModel):
    id: int
    title: str
    company_name: str
    location_raw: str | None
    posted_at: datetime | None
    url: str


class JobListResponse(BaseModel):
    items: list[JobListItem]
    # Opaque; pass it back as ?cursor= for the next page. None means this is the last page.
    next_cursor: str | None


class JobDetail(JobListItem):
    status: Literal["open", "closed"]
    snippet: str | None


class CompanyFilter(BaseModel):
    id: int
    name: str
    job_count: int


class FiltersResponse(BaseModel):
    companies: list[CompanyFilter]


class ErrorDetail(BaseModel):
    """Body of an HTTPException response, e.g. {"detail": "Job not found"}."""

    detail: str
