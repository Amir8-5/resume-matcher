"""API test helpers: point the app at the rolled-back test session, and seed jobs."""

from collections.abc import Callable, Iterator
from datetime import datetime
from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import app
from core.db import iter_session
from core.models import Company, Job


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    # Every request's Depends(iter_session) gets the test's session instead, so the
    # API sees rows the test inserted, and they still roll back afterwards.
    app.dependency_overrides[iter_session] = lambda: db_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def make_company(db_session: Session) -> Callable[..., Company]:
    seq = count(1)

    def make(name: str = "Acme") -> Company:
        company = Company(name=name, source="greenhouse", board_token=f"board-{next(seq)}")
        db_session.add(company)
        db_session.flush()  # assigns company.id without committing
        return company

    return make


@pytest.fixture
def make_job(db_session: Session, make_company: Callable[..., Company]) -> Callable[..., Job]:
    seq = count(1)
    default_company: list[Company] = []

    def make(
        posted_at: datetime | None,
        *,
        company: Company | None = None,
        title: str = "Software Engineer",
        location_raw: str | None = "Toronto, ON",
        is_canada: bool = True,
        language: str | None = "en",
        status: str = "open",
        description_text: str | None = "We are hiring.",
        job_vector: list[float] | None = None,
        level: str | None = None,
        min_years: float | None = None,
    ) -> Job:
        if company is None:
            if not default_company:
                default_company.append(make_company())
            company = default_company[0]
        n = next(seq)
        job = Job(
            company_id=company.id,
            source="greenhouse",
            external_id=f"ext-{n}",
            title=title,
            url=f"https://example.com/jobs/{n}",
            location_raw=location_raw,
            is_canada=is_canada,
            language=language,
            description_text=description_text,
            posted_at=posted_at,
            status=status,
            content_hash=f"hash-{n}",
            job_vector=job_vector,
            level=level,
            min_years=min_years,
        )
        db_session.add(job)
        db_session.flush()
        return job

    return make
