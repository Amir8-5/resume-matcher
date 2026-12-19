import math
import subprocess
import sys
from collections.abc import Iterator
from datetime import UTC, datetime

import numpy as np
import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy.orm import Session

from api.main import app
from api.resumes import get_redis
from core.db import iter_session
from core.models import VECTOR_DIM
from core.resumes import Bullet, Resume, ResumeStore


def _basis(axis: int, second_axis: int | None = None, angle: float = 0.0) -> list[float]:
    vec = [0.0] * VECTOR_DIM
    if second_axis is None:
        vec[axis] = 1.0
        return vec
    vec[axis] = math.cos(angle)
    vec[second_axis] = math.sin(angle)
    return vec


@pytest.fixture
def client(db_session: Session, redis_conn: Redis) -> Iterator[TestClient]:
    app.dependency_overrides[iter_session] = lambda: db_session
    app.dependency_overrides[get_redis] = lambda: redis_conn
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def store(redis_conn: Redis) -> ResumeStore:
    return ResumeStore(redis_conn)


def _ready_resume(store: ResumeStore, vector: list[float] | None) -> Resume:
    resume = store.create("file-hash")
    resume.status = "ready"
    if vector is None:
        resume.bullets = [Bullet(1, "education", "BSc Computer Science")]
        store.set_vectors(resume, {}, None)
    else:
        arr = np.array(vector, dtype=np.float32)
        resume.bullets = [Bullet(1, "experience", "Built backend APIs in Python")]
        store.set_vectors(resume, {1: arr}, arr)
    return resume


def test_matches_ranked_by_similarity_and_respects_limit(client, store, make_company, make_job):
    faire = make_company("Faire")
    cohere = make_company("Cohere")
    j_best = make_job(
        datetime(2026, 12, 14, 10, 0, tzinfo=UTC),
        company=faire,
        title="Backend Engineer",
        location_raw="Waterloo, ON",
        job_vector=_basis(0),
    )
    j_mid = make_job(
        datetime(2026, 12, 13, 10, 0, tzinfo=UTC),
        company=cohere,
        title="Search Engineer",
        location_raw="Toronto, ON",
        job_vector=_basis(0, 1, math.pi / 4),
    )
    j_low = make_job(
        datetime(2026, 12, 12, 10, 0, tzinfo=UTC),
        company=cohere,
        title="Frontend Engineer",
        location_raw="Toronto, ON",
        job_vector=_basis(1),
    )
    # Ineligible jobs must not show up even with an identical vector.
    make_job(
        datetime(2026, 12, 15, tzinfo=UTC), company=faire, status="closed", job_vector=_basis(0)
    )
    make_job(
        datetime(2026, 12, 15, tzinfo=UTC), company=faire, is_canada=False, job_vector=_basis(0)
    )
    make_job(datetime(2026, 12, 15, tzinfo=UTC), company=faire, language="fr", job_vector=_basis(0))

    resume = _ready_resume(store, _basis(0))
    r = client.get(f"/api/v1/resumes/{resume.id}/matches")
    assert r.status_code == 200
    body = r.json()
    assert body["resume_id"] == resume.id
    assert [item["job_id"] for item in body["items"]] == [j_best.id, j_mid.id, j_low.id]
    assert body["items"][0]["company_name"] == "Faire"
    assert body["items"][0]["title"] == "Backend Engineer"
    assert body["items"][0]["score"] == pytest.approx(1.0, abs=1e-5)
    assert body["items"][1]["score"] == pytest.approx(math.sqrt(0.5), abs=1e-5)

    r_limited = client.get(f"/api/v1/resumes/{resume.id}/matches?limit=2")
    assert r_limited.status_code == 200
    assert [item["job_id"] for item in r_limited.json()["items"]] == [j_best.id, j_mid.id]


def test_matches_filters_by_company_location_and_posted_after(
    client, store, make_company, make_job
):
    faire = make_company("Faire")
    cohere = make_company("Cohere")
    j_match = make_job(
        datetime(2026, 12, 15, 12, 0, tzinfo=UTC),
        company=faire,
        location_raw="Toronto, ON · 100% remote",
        job_vector=_basis(0),
    )
    make_job(
        datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
        company=faire,
        location_raw="Toronto, ON",
        job_vector=_basis(0),
    )
    make_job(
        datetime(2026, 12, 15, 12, 0, tzinfo=UTC),
        company=cohere,
        location_raw="Toronto, ON",
        job_vector=_basis(0),
    )

    resume = _ready_resume(store, _basis(0))
    r = client.get(
        f"/api/v1/resumes/{resume.id}/matches",
        params={"company": faire.id, "location": "%", "posted_after": "2026-12-15"},
    )
    assert r.status_code == 200
    assert [item["job_id"] for item in r.json()["items"]] == [j_match.id]


def test_matches_returns_empty_list_when_resume_has_no_embedded_bullets(client, store, make_job):
    make_job(datetime(2026, 12, 15, tzinfo=UTC), job_vector=_basis(0))
    resume = _ready_resume(store, None)

    r = client.get(f"/api/v1/resumes/{resume.id}/matches")
    assert r.status_code == 200
    assert r.json() == {"resume_id": resume.id, "items": []}


@pytest.mark.parametrize("resume_id", ["0" * 32, "not-an-id"])
def test_matches_returns_404_for_unknown_or_malformed_resume(client, resume_id):
    r = client.get(f"/api/v1/resumes/{resume_id}/matches")
    assert (r.status_code, r.json()["error"]["code"]) == (404, "not_found")
    assert r.json()["error"]["message"]


@pytest.mark.parametrize("status", ["queued", "parsing", "embedding", "failed"])
def test_matches_returns_409_when_resume_not_ready(client, store, status):
    resume = store.create("h")
    resume.status = status
    store.save(resume)

    r = client.get(f"/api/v1/resumes/{resume.id}/matches")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "not_ready")


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=201",
        "company=abc",
        "company=0",
        "company=-1",
        f"company={1 << 63}",
        "posted_after=not-a-date",
        "location=",
    ],
)
def test_matches_validates_query_params(client, store, query):
    resume = _ready_resume(store, _basis(0))
    r = client.get(f"/api/v1/resumes/{resume.id}/matches?{query}")
    assert r.status_code == 422


def test_matches_trims_whitespace_location_and_drops_blank(client, store, make_job):
    job = make_job(
        datetime(2026, 12, 15, tzinfo=UTC),
        location_raw="Toronto, ON",
        job_vector=_basis(0),
    )
    job_no_loc = make_job(
        datetime(2026, 12, 15, tzinfo=UTC),
        location_raw=None,
        job_vector=_basis(1),
    )
    resume = _ready_resume(store, _basis(0))

    r_trimmed = client.get(
        f"/api/v1/resumes/{resume.id}/matches", params={"location": "  Toronto  "}
    )
    assert r_trimmed.status_code == 200
    assert [item["job_id"] for item in r_trimmed.json()["items"]] == [job.id]

    r_blank = client.get(f"/api/v1/resumes/{resume.id}/matches", params={"location": "   "})
    assert r_blank.status_code == 200
    assert {item["job_id"] for item in r_blank.json()["items"]} == {job.id, job_no_loc.id}


def test_api_import_does_not_require_numpy_or_torch():
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, api.main; "
            "assert 'numpy' not in sys.modules and 'torch' not in sys.modules",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
