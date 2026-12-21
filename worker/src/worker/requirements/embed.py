"""Split jobs into requirement chunks, embed them, and store chunks + job vectors.

A job is eligible when it is open, Canadian and English. An eligible job is (re)built
when its content_hash differs from embedded_hash (or with force). Each batch is one
transaction: old chunks are replaced, job_vector = normalized mean of the chunk vectors,
embedded_hash = the content_hash the chunks came from. Jobs that are no longer eligible
lose their chunks and vector, so search never returns them.

Every run also (re)works out the level of all eligible jobs from their title and stored
requirements. That takes no model, so a change to the level rules only needs a rerun.
"""

import html
import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, false, func, insert, or_, select, true, update
from sqlalchemy.orm import Session

from core.embedding import Embedder, normalized_mean
from core.levels import job_level
from core.models import Job, JobChunk, RawPosting
from core.vector_index import VectorIndex, VectorItem, get_vector_index
from worker.requirements.split import extract_requirements

log = logging.getLogger(__name__)

BATCH_JOBS = 64
LANGUAGE = "en"


@dataclass
class EmbedStats:
    embedded: int = 0
    chunks: int = 0
    no_requirements: int = 0
    cleared: int = 0
    skipped_language: int = 0
    # Jobs whose stored level or years changed.
    leveled: int = 0


def _eligible():
    return (Job.status == "open") & (Job.is_canada == true()) & (Job.language == LANGUAGE)


def content_html(payload: dict[str, Any] | None, description_text: str | None) -> str:
    """The posting body as HTML: Greenhouse `content` is HTML-escaped once."""
    if payload and payload.get("content"):
        return html.unescape(payload["content"])
    return html.escape(description_text or "")


def clear_ineligible(session: Session, index: VectorIndex | None = None) -> int:
    """Drop chunks and vectors of jobs that are closed, not Canadian or not English."""
    stale = select(Job.id).where(
        ~func.coalesce(_eligible(), false()),
        or_(Job.job_vector.is_not(None), Job.embedded_hash.is_not(None)),
    )
    ids = list(session.scalars(stale))
    if ids:
        vec_index = index if index is not None else get_vector_index(session)
        session.execute(delete(JobChunk).where(JobChunk.job_id.in_(ids)))
        session.execute(update(Job).where(Job.id.in_(ids)).values(embedded_hash=None))
        vec_index.delete(ids)
    return len(ids)


def update_levels(session: Session) -> int:
    """Store level and min_years for eligible jobs; returns how many changed."""
    musts = (
        select(JobChunk.job_id, func.array_agg(JobChunk.text).label("texts"))
        .where(JobChunk.kind == "must")
        .group_by(JobChunk.job_id)
        .subquery()
    )
    rows = session.execute(
        select(Job.id, Job.title, Job.level, Job.min_years, musts.c.texts)
        .outerjoin(musts, musts.c.job_id == Job.id)
        .where(_eligible())
    ).all()
    changes = []
    for row in rows:
        level, years = job_level(row.title, row.texts or [])
        if (level, years) != (row.level, row.min_years):
            changes.append({"id": row.id, "level": level, "min_years": years})
    if changes:
        session.execute(update(Job), changes)
    return len(changes)


def pending_job_ids(session: Session, *, force: bool, limit: int | None) -> list[int]:
    stmt = select(Job.id).where(_eligible()).order_by(Job.id)
    if not force:
        stmt = stmt.where(Job.embedded_hash.is_distinct_from(Job.content_hash))
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(session.scalars(stmt))


def embed_batch(
    session: Session,
    job_ids: list[int],
    embedder: Embedder,
    stats: EmbedStats,
    index: VectorIndex | None = None,
):
    vec_index = index if index is not None else get_vector_index(session)
    rows = session.execute(
        select(Job.id, Job.content_hash, Job.description_text, RawPosting.payload)
        .outerjoin(
            RawPosting,
            (RawPosting.source == Job.source) & (RawPosting.external_id == Job.external_id),
        )
        .where(Job.id.in_(job_ids))
    ).all()

    reqs_by_job = {
        row.id: extract_requirements(content_html(row.payload, row.description_text))
        for row in rows
    }
    texts = [r.text for reqs in reqs_by_job.values() for r in reqs]
    vectors = embedder.embed_passages(texts)

    session.execute(delete(JobChunk).where(JobChunk.job_id.in_(job_ids)))
    chunk_rows: list[dict[str, Any]] = []
    upserts: list[VectorItem] = []
    deletes: list[int] = []
    offset = 0
    for row in rows:
        reqs = reqs_by_job[row.id]
        job_vectors = vectors[offset : offset + len(reqs)]
        offset += len(reqs)
        chunk_rows.extend(
            {
                "job_id": row.id,
                "position": i,
                "text": r.text,
                "kind": r.kind,
                "weight": r.weight,
                "embedding": v,
            }
            for i, (r, v) in enumerate(zip(reqs, job_vectors, strict=True))
        )
        if reqs:
            upserts.append(VectorItem(job_id=row.id, vector=normalized_mean(job_vectors).tolist()))
            stats.embedded += 1
        else:
            deletes.append(row.id)
            stats.no_requirements += 1
            log.warning("job %d: no requirements found; it gets no vector", row.id)
        session.execute(update(Job).where(Job.id == row.id).values(embedded_hash=row.content_hash))
    if chunk_rows:
        session.execute(insert(JobChunk), chunk_rows)
    if upserts:
        vec_index.upsert(upserts)
    if deletes:
        vec_index.delete(deletes)
    stats.chunks += len(chunk_rows)


def embed_jobs(
    session_factory: Callable[[], AbstractContextManager[Session]],
    embedder: Embedder,
    *,
    force: bool = False,
    limit: int | None = None,
    batch_size: int = BATCH_JOBS,
    index_factory: Callable[[Session], VectorIndex] = get_vector_index,
) -> EmbedStats:
    stats = EmbedStats()
    with session_factory() as session:
        stats.cleared = clear_ineligible(session, index=index_factory(session))
        stats.skipped_language = session.scalar(
            select(func.count())
            .select_from(Job)
            .where(Job.status == "open", Job.is_canada == true(), Job.language != LANGUAGE)
        )
        job_ids = pending_job_ids(session, force=force, limit=limit)
    log.info(
        "%d jobs to embed; cleared %d ineligible; skipping %d open Canadian non-English jobs",
        len(job_ids),
        stats.cleared,
        stats.skipped_language,
    )

    for start in range(0, len(job_ids), batch_size):
        batch = job_ids[start : start + batch_size]
        with session_factory() as session:
            embed_batch(session, batch, embedder, stats, index=index_factory(session))
        log.info("embedded %d/%d jobs", min(start + batch_size, len(job_ids)), len(job_ids))

    with session_factory() as session:
        stats.leveled = update_levels(session)
    return stats
