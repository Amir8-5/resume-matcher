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
from core.models import VECTOR_DIM, JobChunk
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


def test_jobs_without_requirements_keep_stage_1_order_and_respect_limit(
    client, store, make_company, make_job
):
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
    assert body["items"][0]["score"] is None
    assert body["items"][0]["must"] == {"covered": 0, "total": 0}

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
    assert r.json() == {"resume_id": resume.id, "level": None, "items": []}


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


def test_api_import_does_not_require_torch():
    proc = subprocess.run(
        [sys.executable, "-c", "import sys, api.main; assert 'torch' not in sys.modules"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr


@pytest.fixture
def add_requirements(db_session):
    def add(job, *requirements: tuple[str, str]) -> None:
        for position, (kind, text) in enumerate(requirements):
            db_session.add(
                JobChunk(
                    job_id=job.id,
                    position=position,
                    text=text,
                    kind=kind,
                    weight=1.0 if kind == "must" else 0.5,
                    embedding=_basis(5),
                )
            )
        db_session.flush()

    return add


POSTED = datetime(2026, 12, 15, tzinfo=UTC)


def test_rerank_puts_covered_requirements_above_stage_1_similarity(
    client, store, make_job, add_requirements
):
    nearest = make_job(POSTED, title="Platform Engineer", job_vector=_basis(0))
    covered = make_job(POSTED, title="API Engineer", job_vector=_basis(0, 1, math.pi / 4))
    no_requirements = make_job(POSTED, title="Mystery", job_vector=_basis(0))
    add_requirements(nearest, ("must", "Kubernetes"), ("must", "Kafka"))
    add_requirements(covered, ("must", "Python"), ("nice", "GraphQL"))

    resume = _ready_resume(store, _basis(0))
    r = client.get(f"/api/v1/resumes/{resume.id}/matches")
    items = r.json()["items"]
    assert [i["job_id"] for i in items] == [covered.id, nearest.id, no_requirements.id]
    assert items[0]["must"] == {"covered": 1, "total": 1}
    assert items[0]["nice"] == {"covered": 0, "total": 1}
    assert items[1]["must"] == {"covered": 0, "total": 2}
    assert items[0]["score"] > items[1]["score"]

    # The limit applies after reranking, so the best job isn't cut by stage 1 order.
    top = client.get(f"/api/v1/resumes/{resume.id}/matches?limit=1").json()["items"]
    assert [i["job_id"] for i in top] == [covered.id]


def test_identical_postings_are_folded_into_one(
    client, store, make_company, make_job, add_requirements
):
    brex, other = make_company("Brex"), make_company("Other")
    places = ["Toronto, ON", "Vancouver, BC", "Toronto, ON"]
    same = [
        make_job(POSTED, company=brex, title="GRC Engineer", location_raw=p, job_vector=_basis(0))
        for p in places
    ]
    different_text = make_job(POSTED, company=brex, title="GRC Engineer", job_vector=_basis(0))
    different_company = make_job(POSTED, company=other, title="GRC Engineer", job_vector=_basis(0))
    for job in (*same, different_company):
        add_requirements(job, ("must", "Python"))
    add_requirements(different_text, ("must", "Python and SQL"))

    resume = _ready_resume(store, _basis(0))
    items = client.get(f"/api/v1/resumes/{resume.id}/matches").json()["items"]
    assert {i["job_id"] for i in items} == {same[0].id, different_text.id, different_company.id}
    folded = next(i for i in items if i["job_id"] == same[0].id)
    assert folded["also_in"] == ["Vancouver, BC"]


def test_match_detail_lists_every_requirement_once(client, store, make_job, add_requirements):
    job = make_job(POSTED, job_vector=_basis(0))
    add_requirements(
        job,
        ("must", "5+ years of Python"),
        ("must", "Kubernetes or Terraform"),
        ("nice", "Enjoys ambiguity"),
        ("must", "Bachelor's degree"),
    )
    resume = _ready_resume(store, _basis(0))
    r = client.get(f"/api/v1/resumes/{resume.id}/matches/{job.id}")
    assert r.status_code == 200
    body = r.json()
    assert (body["resume_id"], body["job_id"]) == (resume.id, job.id)
    assert body["must"] == {"covered": 1, "total": 2}
    assert body["matched"] == [
        {
            "requirement": "5+ years of Python",
            "kind": "must",
            "skills": ["Python"],
            "bullet": {
                "section": "experience",
                "entry": None,
                "text": "Built backend APIs in Python",
            },
            "years_not_checked": True,
        }
    ]
    assert body["gaps"] == [
        {
            "requirement": "Kubernetes or Terraform",
            "kind": "must",
            "skills": ["Kubernetes", "Terraform"],
        }
    ]
    assert [u["requirement"] for u in body["unclear"] + body["possible"]] == ["Enjoys ambiguity"]
    assert body["not_assessed"] == [
        {"requirement": "Bachelor's degree", "kind": "must", "reason": "degree"}
    ]


def test_match_detail_for_job_without_requirements_is_empty(client, store, make_job):
    job = make_job(POSTED, job_vector=_basis(0))
    resume = _ready_resume(store, None)
    body = client.get(f"/api/v1/resumes/{resume.id}/matches/{job.id}").json()
    assert body["matched"] == body["possible"] == body["gaps"] == body["unclear"] == []
    assert body["must"] == {"covered": 0, "total": 0}


def test_match_detail_errors(client, store, make_job):
    job = make_job(POSTED, job_vector=_basis(0))
    closed = make_job(POSTED, status="closed", job_vector=_basis(0))
    resume = _ready_resume(store, _basis(0))
    pending = store.create("other")

    def get(resume_id, job_id):
        r = client.get(f"/api/v1/resumes/{resume_id}/matches/{job_id}")
        return r.status_code, r.json().get("error", {}).get("code")

    assert get("0" * 32, job.id) == (404, "not_found")
    assert get(resume.id, closed.id) == (404, "job_not_found")
    assert get(resume.id, 999_999_999) == (404, "job_not_found")
    assert get(pending.id, job.id) == (409, "not_ready")
    assert get(resume.id, 0)[0] == 422


def _with_level(store: ResumeStore, level: str | None, degree: str | None = None) -> Resume:
    resume = _ready_resume(store, _basis(0))
    resume.detected_level, resume.degree = level, degree
    store.save(resume)
    return resume


def test_jobs_at_the_resumes_level_rank_first_but_others_stay(
    client, store, make_job, add_requirements
):
    levels = ["staff_plus", "senior", None, "junior", "intern"]
    jobs = {
        lv: make_job(POSTED, title=f"Dev {lv}", job_vector=_basis(0), level=lv) for lv in levels
    }
    for job in jobs.values():
        add_requirements(job, ("must", "Python"))

    resume = _with_level(store, "intern")
    body = client.get(f"/api/v1/resumes/{resume.id}/matches").json()
    assert body["level"] == "intern"
    order = ["intern", "junior", None, "senior", "staff_plus"]
    assert [i["level"] for i in body["items"]] == order
    assert [i["level_gap"] for i in body["items"]] == [None, "above", None, "above", "above"]

    # The user's own choice wins over the detected level.
    store.choose_level(resume.id, "staff_plus")
    body = client.get(f"/api/v1/resumes/{resume.id}/matches").json()
    assert body["level"] == "staff_plus"
    assert body["items"][0]["level"] == "staff_plus"


def test_far_away_jobs_at_the_resumes_level_still_get_scored(
    client, store, make_job, add_requirements, monkeypatch
):
    monkeypatch.setattr("api.matches.CANDIDATES", 2)
    for n in range(3):
        senior = make_job(POSTED, title=f"Senior {n}", job_vector=_basis(0), level="senior")
        add_requirements(senior, ("must", "Python"))
    intern = make_job(POSTED, title="Intern", job_vector=_basis(1), level="intern")
    add_requirements(intern, ("must", "Python"))

    unknown = _with_level(store, None)
    items = client.get(f"/api/v1/resumes/{unknown.id}/matches").json()["items"]
    assert intern.id not in {i["job_id"] for i in items}

    resume = _with_level(store, "intern")
    items = client.get(f"/api/v1/resumes/{resume.id}/matches").json()["items"]
    assert items[0]["job_id"] == intern.id
    assert len(items) == 3


def test_internships_for_a_higher_degree_rank_below_open_ones(
    client, store, make_job, add_requirements
):
    phd = make_job(POSTED, title="PhD ML Engineer, Intern", job_vector=_basis(0), level="intern")
    any_degree = make_job(POSTED, title="ML Intern", job_vector=_basis(0, 1, 0.5), level="intern")
    add_requirements(phd, ("must", "Python"))
    add_requirements(any_degree, ("must", "Python"), ("must", "Bachelor's or Master's degree"))

    resume = _with_level(store, "intern", "bachelor")
    items = client.get(f"/api/v1/resumes/{resume.id}/matches").json()["items"]
    assert [(i["job_id"], i["missing_degree"]) for i in items] == [
        (any_degree.id, None),
        (phd.id, "phd"),
    ]
