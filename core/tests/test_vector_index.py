import math
from datetime import UTC, date, datetime
from itertools import count

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from core.models import VECTOR_DIM, Company, Job
from core.vector_index import PgVectorIndex, SearchFilters, VectorItem, get_vector_index

_SEQ = count(1)


def _basis(axis: int, second_axis: int | None = None, weight: float = 0.0) -> list[float]:
    """Unit vector in R^384 with non-zero entries on 1 or 2 axes."""
    vec = [0.0] * VECTOR_DIM
    if second_axis is None:
        vec[axis] = 1.0
        return vec
    a = math.cos(weight)
    b = math.sin(weight)
    vec[axis] = a
    vec[second_axis] = b
    return vec


def _company(session: Session, name: str = "Acme") -> Company:
    n = next(_SEQ)
    company = Company(name=name, source="greenhouse", board_token=f"vi-board-{n}")
    session.add(company)
    session.flush()
    return company


def _job(
    session: Session,
    company: Company,
    *,
    location_raw: str | None = "Toronto, ON",
    is_canada: bool = True,
    language: str | None = "en",
    status: str = "open",
    posted_at: datetime | None = datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
) -> Job:
    n = next(_SEQ)
    job = Job(
        company_id=company.id,
        source="greenhouse",
        external_id=f"vi-ext-{n}",
        title=f"Engineer {n}",
        url=f"https://example.com/jobs/{n}",
        location_raw=location_raw,
        is_canada=is_canada,
        language=language,
        posted_at=posted_at,
        status=status,
        content_hash=f"vi-hash-{n}",
    )
    session.add(job)
    session.flush()
    return job


def test_validate_vector_rejects_invalid_vectors() -> None:
    index = PgVectorIndex(session=None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=str(VECTOR_DIM)):
        index.upsert([VectorItem(job_id=1, vector=[1.0, 0.0])])
    with pytest.raises(ValueError, match=str(VECTOR_DIM)):
        index.search([1.0, 0.0], k=5)
    with pytest.raises(ValueError, match="non-zero"):
        index.search([0.0] * VECTOR_DIM, k=5)
    bad_nan = _basis(0)
    bad_nan[0] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        index.upsert([VectorItem(job_id=1, vector=bad_nan)])
    bad_inf = _basis(0)
    bad_inf[0] = float("inf")
    with pytest.raises(ValueError, match="finite"):
        index.search(bad_inf, k=5)
    assert index.search([1.0, 0.0], k=0) == []


def test_upsert_and_search_ranks_by_cosine_similarity(db_session: Session) -> None:
    company = _company(db_session)
    exact = _job(db_session, company)
    angled = _job(db_session, company)
    orthogonal = _job(db_session, company)

    index = get_vector_index(db_session)
    index.upsert(
        [
            VectorItem(exact.id, _basis(0)),
            VectorItem(angled.id, _basis(0, 1, math.pi / 4)),
            VectorItem(orthogonal.id, _basis(1)),
        ]
    )

    hits = index.search(_basis(0), k=3)
    assert [h.job_id for h in hits] == [exact.id, angled.id, orthogonal.id]
    assert hits[0].score == pytest.approx(1.0, abs=1e-5)
    assert hits[1].score == pytest.approx(math.sqrt(0.5), abs=1e-5)
    assert hits[2].score == pytest.approx(0.0, abs=1e-5)

    top_two = index.search(_basis(0), k=2)
    assert [h.job_id for h in top_two] == [exact.id, angled.id]


def test_upsert_replaces_and_delete_removes_vectors(db_session: Session) -> None:
    company = _company(db_session)
    first = _job(db_session, company)
    second = _job(db_session, company)

    index = get_vector_index(db_session)
    index.upsert([VectorItem(first.id, _basis(0)), VectorItem(second.id, _basis(1))])
    assert [h.job_id for h in index.search(_basis(0), k=2)] == [first.id, second.id]

    # Flip vectors: second is now the exact match.
    index.upsert([VectorItem(first.id, _basis(1)), VectorItem(second.id, _basis(0))])
    assert [h.job_id for h in index.search(_basis(0), k=2)] == [second.id, first.id]

    index.delete([second.id])
    db_session.expire_all()
    assert db_session.get(Job, second.id).job_vector is None
    assert [h.job_id for h in index.search(_basis(0), k=5)] == [first.id]


def test_search_excludes_ineligible_jobs(db_session: Session) -> None:
    company = _company(db_session)
    eligible = _job(db_session, company)
    closed = _job(db_session, company, status="closed")
    us_only = _job(db_session, company, is_canada=False)
    french = _job(db_session, company, language="fr")
    unknown_lang = _job(db_session, company, language=None)
    _unembedded = _job(db_session, company)

    index = get_vector_index(db_session)
    index.upsert(
        [
            VectorItem(eligible.id, _basis(1)),
            VectorItem(closed.id, _basis(0)),
            VectorItem(us_only.id, _basis(0)),
            VectorItem(french.id, _basis(0)),
            VectorItem(unknown_lang.id, _basis(0)),
        ]
    )

    hits = index.search(_basis(0), k=10)
    assert [h.job_id for h in hits] == [eligible.id]


def test_search_filters_company_location_and_posted_after(db_session: Session) -> None:
    faire = _company(db_session, "Faire")
    cohere = _company(db_session, "Cohere")

    j_recent = _job(
        db_session,
        faire,
        location_raw="Toronto, ON · 100% remote",
        posted_at=datetime(2026, 12, 15, 0, 0, tzinfo=UTC),
    )
    j_older = _job(
        db_session,
        faire,
        location_raw="Waterloo, ON",
        posted_at=datetime(2026, 11, 20, 12, 0, tzinfo=UTC),
    )
    j_undated = _job(db_session, faire, location_raw="Toronto, ON", posted_at=None)
    j_other = _job(
        db_session,
        cohere,
        location_raw="Toronto, ON",
        posted_at=datetime(2026, 12, 16, 12, 0, tzinfo=UTC),
    )

    index = get_vector_index(db_session)
    index.upsert(
        [
            VectorItem(j_recent.id, _basis(0)),
            VectorItem(j_older.id, _basis(0)),
            VectorItem(j_undated.id, _basis(0)),
            VectorItem(j_other.id, _basis(0)),
        ]
    )

    by_company = index.search(_basis(0), k=10, filters=SearchFilters(company_id=cohere.id))
    assert [h.job_id for h in by_company] == [j_other.id]

    by_literal_pct = index.search(_basis(0), k=10, filters=SearchFilters(location="%"))
    assert [h.job_id for h in by_literal_pct] == [j_recent.id]

    by_date = index.search(_basis(0), k=10, filters=SearchFilters(posted_after=date(2026, 12, 15)))
    assert {h.job_id for h in by_date} == {j_recent.id, j_other.id}

    combined = index.search(
        _basis(0),
        k=10,
        filters=SearchFilters(
            company_id=faire.id,
            location="  toronto  ",
            posted_after=date(2026, 12, 15),
        ),
    )
    assert [h.job_id for h in combined] == [j_recent.id]

    # Empty/whitespace location filter must not exclude jobs with NULL location_raw.
    j_no_loc = _job(db_session, faire, location_raw=None)
    index.upsert([VectorItem(j_no_loc.id, _basis(0))])
    all_faire = index.search(
        _basis(0), k=10, filters=SearchFilters(company_id=faire.id, location="   ")
    )
    assert j_no_loc.id in {h.job_id for h in all_faire}


def test_search_iterative_scan_uses_hnsw_for_selective_filter(db_session: Session) -> None:
    company = _company(db_session, "BigCo")

    items: list[VectorItem] = []
    # 55 closer noise jobs (> HNSW default ef_search=40) + 5 slightly farther target jobs
    # filtered by unindexed location_raw so Postgres must scan via ix_jobs_job_vector_hnsw.
    for i in range(55):
        job = _job(db_session, company, location_raw="NoiseCity, ON")
        items.append(VectorItem(job.id, _basis(0, 1, 0.01 * (i + 1) / 55)))

    target_ids: list[int] = []
    for i in range(5):
        job = _job(db_session, company, location_raw="TargetCity, ON")
        target_ids.append(job.id)
        items.append(VectorItem(job.id, _basis(0, 1, 0.4 + 0.05 * i)))

    index = get_vector_index(db_session)
    index.upsert(items)

    # Force HNSW index planning on this tiny test table (no SeqScan or B-tree+Sort)
    # so the test verifies index eligibility AND exercises pgvector iterative scan.
    db_session.execute(text("SET LOCAL enable_seqscan = off"))
    db_session.execute(text("SET LOCAL enable_sort = off"))
    plan_lines = db_session.scalars(
        text(
            "EXPLAIN SELECT id FROM jobs "
            "WHERE status = 'open' AND is_canada = true AND language = 'en' "
            "AND job_vector IS NOT NULL AND location_raw ILIKE '%TargetCity%' "
            "ORDER BY job_vector <=> CAST(:v AS vector) LIMIT 5"
        ),
        {"v": "[" + ",".join(str(x) for x in _basis(0)) + "]"},
    ).all()
    assert any("ix_jobs_job_vector_hnsw" in line for line in plan_lines), "\n".join(plan_lines)

    hits = index.search(_basis(0), k=5, filters=SearchFilters(location="TargetCity"))
    assert [h.job_id for h in hits] == target_ids
    # Verify transaction-local set_config applied iterative scan cleanly.
    assert db_session.scalar(select(text("current_setting('hnsw.iterative_scan')"))) == (
        "relaxed_order"
    )


def test_search_filters_by_level(db_session: Session) -> None:
    company = _company(db_session)
    jobs = {level: _job(db_session, company) for level in ("intern", "junior", "senior", None)}
    for level, job in jobs.items():
        job.level = level
    index = PgVectorIndex(db_session)
    index.upsert([VectorItem(job.id, _basis(0)) for job in jobs.values()])
    db_session.flush()

    hits = index.search(_basis(0), k=10, filters=SearchFilters(levels=("intern", "junior")))
    assert {h.job_id for h in hits} == {jobs["intern"].id, jobs["junior"].id}
    assert len(index.search(_basis(0), k=10)) == 4
