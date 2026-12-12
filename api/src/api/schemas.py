"""Response models for the jobs API. They define the JSON shape and the OpenAPI spec
that the web app's generated TypeScript client is built from."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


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
