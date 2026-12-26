"""Write fetched Greenhouse boards into Postgres.

Per board, in one transaction:
- upsert each posting's raw JSON into raw_postings;
- upsert normalized jobs on (source, external_id), writing only rows whose content_hash
  changed (or that were closed and came back);
- mark open jobs that are missing from the board's response as closed;
- remember the board's ETag so the next run can skip an unchanged board (HTTP 304).
"""

import json
import logging
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, literal_column, select, true, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from core.models import Company, Job, RawPosting
from worker.greenhouse import SOURCE
from worker.greenhouse.client import BoardFetch, GreenhouseClient, board_jobs
from worker.greenhouse.normalize import normalize_job
from worker.greenhouse.seeds import Board

log = logging.getLogger(__name__)


@dataclass
class BoardStats:
    token: str
    status: str
    fetched: int = 0
    canada: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    closed: int = 0


@dataclass
class RunStats:
    boards: list[BoardStats] = field(default_factory=list)

    def total(self, attr: str) -> int:
        return sum(getattr(b, attr) for b in self.boards)


def sync_companies(session: Session, boards: Iterable[Board]) -> dict[str, Company]:
    """Insert seeded boards as companies (or refresh their name); return them by token."""
    boards = list(boards)
    if boards:
        stmt = insert(Company).values(
            [{"name": b.name, "source": SOURCE, "board_token": b.token} for b in boards]
        )
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=["source", "board_token"],
                set_={"name": stmt.excluded.name, "active": True},
            )
        )
    tokens = [b.token for b in boards]
    companies = session.scalars(
        select(Company).where(Company.source == SOURCE, Company.board_token.in_(tokens))
    )
    return {c.board_token: c for c in companies}


def store_board(
    session: Session,
    company: Company,
    jobs: list[dict[str, Any]],
    etag: str | None,
    now: datetime | None = None,
) -> BoardStats:
    """Upsert one board's full job list (a complete snapshot) and close what's missing."""
    now = now or datetime.now(UTC)
    stats = BoardStats(token=company.board_token, status="ok", fetched=len(jobs))
    normalized = [normalize_job(raw) for raw in jobs]
    stats.canada = sum(j.is_canada for j in normalized)

    for raw_batch, job_batch in zip(_batches(jobs), _batches(normalized), strict=True):
        raw_stmt = insert(RawPosting).values(
            [
                {
                    "company_id": company.id,
                    "source": SOURCE,
                    "external_id": str(raw["id"]),
                    "payload": raw,
                    "fetched_at": now,
                }
                for raw in raw_batch
            ]
        )
        session.execute(
            raw_stmt.on_conflict_do_update(
                index_elements=["source", "external_id"],
                set_={
                    "company_id": raw_stmt.excluded.company_id,
                    "payload": raw_stmt.excluded.payload,
                    "fetched_at": raw_stmt.excluded.fetched_at,
                },
            )
        )

        job_stmt = insert(Job).values(
            [{"company_id": company.id, "source": SOURCE, **asdict(j)} for j in job_batch]
        )
        excluded = job_stmt.excluded
        changed_or_reopened = (Job.content_hash != excluded.content_hash) | (Job.status != "open")
        upsert = job_stmt.on_conflict_do_update(
            index_elements=["source", "external_id"],
            set_={
                **{
                    col: excluded[col]
                    for col in (
                        "company_id",
                        "title",
                        "url",
                        "location_raw",
                        "is_canada",
                        "language",
                        "description_text",
                        "posted_at",
                        "source_updated_at",
                        "content_hash",
                    )
                },
                "status": "open",
                "updated_at": func.now(),
            },
            where=changed_or_reopened,
        ).returning(literal_column("(xmax = 0)").label("inserted"))
        # Rows skipped by the WHERE (unchanged) return nothing.
        written = session.execute(upsert).scalars().all()
        inserted = sum(1 for was_inserted in written if was_inserted)
        stats.inserted += inserted
        stats.updated += len(written) - inserted
        stats.unchanged += len(job_batch) - len(written)

    seen = [j.external_id for j in normalized]
    close = (
        update(Job)
        .where(
            Job.company_id == company.id,
            Job.source == SOURCE,
            Job.status == "open",
            Job.external_id.not_in(seen) if seen else true(),
        )
        .values(status="closed", updated_at=func.now())
    )
    stats.closed = session.execute(close).rowcount

    company.etag = etag
    company.last_fetched_at = now
    return stats


# Rows per INSERT; keeps every statement well under Postgres's 65,535-parameter limit.
BATCH_SIZE = 500


def _batches(items: list, size: int = BATCH_SIZE) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def ingest_boards(
    boards: list[Board],
    client: GreenhouseClient,
    session_scope: Callable[[], AbstractContextManager[Session]],
    force: bool = False,
) -> RunStats:
    """Fetch and store each board; each board commits on its own so one failure doesn't
    lose the others."""
    run = RunStats()
    with session_scope() as session:
        etags = {token: company.etag for token, company in sync_companies(session, boards).items()}

    for board in boards:
        try:
            fetch = client.fetch_board(board.token, etag=None if force else etags.get(board.token))
            stats = _store_fetch(board, fetch, session_scope)
        except Exception:
            log.exception("%s: failed", board.token)
            stats = BoardStats(token=board.token, status="error")
        run.boards.append(stats)
        log.info(
            "%-12s %-12s fetched=%d canada=%d inserted=%d updated=%d unchanged=%d closed=%d",
            stats.token,
            stats.status,
            stats.fetched,
            stats.canada,
            stats.inserted,
            stats.updated,
            stats.unchanged,
            stats.closed,
        )
    return run


def _store_fetch(
    board: Board,
    fetch: BoardFetch,
    session_scope: Callable[[], AbstractContextManager[Session]],
) -> BoardStats:
    if fetch.status == "not_modified":
        return BoardStats(token=board.token, status="unchanged")
    if fetch.status == "not_found":
        # Don't close its jobs: a missing board is more likely a token problem than every
        # job closing at once. Fix the seed list instead.
        log.warning("%s: board not found (404); check the token", board.token)
        return BoardStats(token=board.token, status="not_found")
    with session_scope() as session:
        company = session.scalars(
            select(Company).where(Company.source == SOURCE, Company.board_token == board.token)
        ).one()
        return store_board(session, company, fetch.jobs, fetch.etag)


def ingest_file(
    board: Board,
    path: Path,
    session_scope: Callable[[], AbstractContextManager[Session]],
) -> BoardStats:
    """Load a saved board response ({"jobs": [...]}) instead of calling Greenhouse."""
    jobs = board_jobs(json.loads(path.read_text(encoding="utf-8")))
    with session_scope() as session:
        company = sync_companies(session, [board])[board.token]
        return store_board(session, company, jobs, etag=None)
