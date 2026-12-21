"""Vector search boundary (build step 4).

All job vector writes and stage 1 similarity search go through `VectorIndex` so M0
(pgvector) and M1 (the separate C++ vector engine) implement the exact same contract.
Postgres remains the source of truth for job metadata and vectors.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Protocol

from sqlalchemy import func, select, true, update
from sqlalchemy.orm import Session

from core.levels import Level
from core.models import VECTOR_DIM, Job

HNSW_MIN_EF_SEARCH = 40
HNSW_MAX_EF_SEARCH = 1000


@dataclass(frozen=True)
class VectorItem:
    """One job vector to insert or replace in the index."""

    job_id: int
    vector: Sequence[float]


@dataclass(frozen=True)
class SearchFilters:
    """Metadata filters applied alongside stage 1 similarity search."""

    company_id: int | None = None
    location: str | None = None
    posted_after: date | None = None
    # Only jobs known to be at one of these levels.
    levels: tuple[Level, ...] | None = None


@dataclass(frozen=True)
class SearchHit:
    """One ranked candidate returned by `VectorIndex.search`."""

    job_id: int
    score: float


class VectorIndex(Protocol):
    """Storage-agnostic vector index contract (pgvector in M0, C++ engine in M1)."""

    def upsert(self, items: Sequence[VectorItem]) -> None: ...

    def delete(self, job_ids: Sequence[int]) -> None: ...

    def search(
        self,
        vector: Sequence[float],
        k: int,
        filters: SearchFilters | None = None,
    ) -> list[SearchHit]: ...


def _validate_vector(vector: Sequence[float]) -> list[float]:
    values = [float(x) for x in vector]
    if len(values) != VECTOR_DIM:
        raise ValueError(f"expected {VECTOR_DIM}-d vector, got {len(values)}")
    norm_sq = 0.0
    for x in values:
        if not math.isfinite(x):
            raise ValueError("vector must contain only finite numbers")
        norm_sq += x * x
    if norm_sq == 0.0:
        raise ValueError("vector must have non-zero norm")
    return values


class PgVectorIndex:
    """M0 VectorIndex backed by pgvector HNSW on `jobs.job_vector`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert(self, items: Sequence[VectorItem]) -> None:
        validated = [(item.job_id, _validate_vector(item.vector)) for item in items]
        for job_id, vec in validated:
            self.session.execute(update(Job).where(Job.id == job_id).values(job_vector=vec))

    def delete(self, job_ids: Sequence[int]) -> None:
        ids = list(job_ids)
        if not ids:
            return
        self.session.execute(update(Job).where(Job.id.in_(ids)).values(job_vector=None))

    def search(
        self,
        vector: Sequence[float],
        k: int,
        filters: SearchFilters | None = None,
    ) -> list[SearchHit]:
        if k <= 0:
            return []
        vec = _validate_vector(vector)

        # pgvector 0.8.x iterative scan prevents filtered HNSW queries from coming up
        # short; transaction-local set_config keeps pooled connections clean.
        ef_search = min(HNSW_MAX_EF_SEARCH, max(HNSW_MIN_EF_SEARCH, k))
        self.session.execute(
            select(
                func.set_config("hnsw.iterative_scan", "relaxed_order", True),
                func.set_config("hnsw.ef_search", str(ef_search), True),
            )
        )

        distance = Job.job_vector.cosine_distance(vec)
        stmt = select(Job.id, (1.0 - distance).label("score")).where(
            Job.status == "open",
            Job.is_canada == true(),
            Job.language == "en",
            Job.job_vector.is_not(None),
        )
        if filters is not None:
            if filters.company_id is not None:
                stmt = stmt.where(Job.company_id == filters.company_id)
            location = filters.location.strip() if filters.location is not None else ""
            if location:
                stmt = stmt.where(Job.location_raw.icontains(location, autoescape=True))
            if filters.posted_after is not None:
                stmt = stmt.where(
                    Job.posted_at >= datetime.combine(filters.posted_after, time.min, tzinfo=UTC)
                )
            if filters.levels is not None:
                stmt = stmt.where(Job.level.in_(filters.levels))

        # Keep distance as the sole ORDER BY key so Postgres can use ix_jobs_job_vector_hnsw.
        stmt = stmt.order_by(distance).limit(k)
        rows = self.session.execute(stmt).all()
        hits: list[SearchHit] = []
        for job_id, raw_score in rows:
            score = float(raw_score)
            if not math.isfinite(score):
                continue
            hits.append(SearchHit(job_id=job_id, score=max(-1.0, min(1.0, score))))
        # relaxed_order can return slight out-of-order hops; sort the top-k deterministically.
        hits.sort(key=lambda h: (-h.score, h.job_id))
        return hits


def get_vector_index(session: Session) -> VectorIndex:
    """Return the active VectorIndex implementation (pgvector in M0)."""
    return PgVectorIndex(session)
