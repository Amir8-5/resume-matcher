import copy
import json
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.models import Company, Job, RawPosting
from worker.greenhouse.client import BoardFetch, GreenhouseClient
from worker.greenhouse.ingest import ingest_boards, ingest_file, store_board, sync_companies
from worker.greenhouse.seeds import Board

FIXTURE = Path(__file__).parent / "fixtures" / "greenhouse_board.json"


def fixture_jobs() -> list[dict]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["jobs"]


@pytest.fixture
def scope(db_session: Session):
    """session_scope stand-in that reuses the test's rolled-back session."""

    @contextmanager
    def _scope():
        yield db_session
        db_session.flush()

    return _scope


@pytest.fixture
def company(db_session: Session) -> Company:
    return sync_companies(db_session, [Board("example", "Example Co")])["example"]


def jobs_by_id(session: Session) -> dict[str, Job]:
    return {j.external_id: j for j in session.scalars(select(Job))}


def test_first_ingest_inserts_everything(db_session: Session, company: Company) -> None:
    stats = store_board(db_session, company, fixture_jobs(), etag='W/"v1"')
    assert (stats.fetched, stats.canada, stats.inserted, stats.updated) == (3, 2, 3, 0)

    jobs = jobs_by_id(db_session)
    assert {k: v.is_canada for k, v in jobs.items()} == {"1001": True, "1002": False, "1003": True}
    assert all(j.status == "open" and j.company_id == company.id for j in jobs.values())
    assert (
        db_session.scalar(select(RawPosting).where(RawPosting.external_id == "1001")).payload[
            "title"
        ]
        == "Software Engineer, Backend"
    )
    assert company.etag == 'W/"v1"' and company.last_fetched_at is not None


def test_rerun_with_same_data_changes_nothing(db_session: Session, company: Company) -> None:
    store_board(db_session, company, fixture_jobs(), etag=None)
    stats = store_board(db_session, company, fixture_jobs(), etag=None)
    assert (stats.inserted, stats.updated, stats.unchanged, stats.closed) == (0, 0, 3, 0)


def test_changed_and_missing_jobs(db_session: Session, company: Company) -> None:
    store_board(db_session, company, fixture_jobs(), etag=None)

    jobs = copy.deepcopy(fixture_jobs())
    jobs[0]["title"] = "Senior Software Engineer, Backend"
    del jobs[1]  # 1002 disappears from the board
    stats = store_board(db_session, company, jobs, etag=None)
    assert (stats.inserted, stats.updated, stats.unchanged, stats.closed) == (0, 1, 1, 1)

    db_session.expire_all()
    current = jobs_by_id(db_session)
    assert current["1001"].title == "Senior Software Engineer, Backend"
    assert current["1002"].status == "closed"


def test_closed_job_reopens_when_it_comes_back(db_session: Session, company: Company) -> None:
    store_board(db_session, company, fixture_jobs(), etag=None)
    store_board(db_session, company, fixture_jobs()[:2], etag=None)  # 1003 closes
    stats = store_board(db_session, company, fixture_jobs(), etag=None)
    assert (stats.updated, stats.closed) == (1, 0)
    db_session.expire_all()
    assert jobs_by_id(db_session)["1003"].status == "open"


def test_empty_board_closes_all_open_jobs(db_session: Session, company: Company) -> None:
    store_board(db_session, company, fixture_jobs(), etag=None)
    stats = store_board(db_session, company, [], etag=None)
    assert stats.closed == 3


class FakeClient:
    def __init__(self, results: dict[str, BoardFetch | Exception]) -> None:
        self.results = results
        self.etags_sent: dict[str, str | None] = {}

    def fetch_board(self, token: str, etag: str | None = None) -> BoardFetch:
        self.etags_sent[token] = etag
        result = self.results[token]
        if isinstance(result, Exception):
            raise result
        return result


def test_ingest_boards_handles_each_outcome(db_session: Session, scope) -> None:
    boards = [
        Board("ok", "OK"),
        Board("same", "Same"),
        Board("gone", "Gone"),
        Board("boom", "Boom"),
    ]
    client = FakeClient(
        {
            "ok": BoardFetch(status="ok", jobs=fixture_jobs(), etag='W/"ok"'),
            "same": BoardFetch(status="not_modified"),
            "gone": BoardFetch(status="not_found"),
            "boom": RuntimeError("network down"),
        }
    )
    run = ingest_boards(boards, client, scope)

    assert {b.token: b.status for b in run.boards} == {
        "ok": "ok",
        "same": "unchanged",
        "gone": "not_found",
        "boom": "error",
    }
    assert run.total("inserted") == 3
    companies = {c.board_token: c for c in db_session.scalars(select(Company))}
    assert set(companies) == {"ok", "same", "gone", "boom"}
    assert companies["ok"].etag == 'W/"ok"'


def test_stored_etag_is_sent_unless_forced(db_session: Session, scope) -> None:
    board = Board("ok", "OK")
    first = FakeClient({"ok": BoardFetch(status="ok", jobs=[], etag='W/"v1"')})
    ingest_boards([board], first, scope)
    assert first.etags_sent["ok"] is None

    second = FakeClient({"ok": BoardFetch(status="not_modified")})
    ingest_boards([board], second, scope)
    assert second.etags_sent["ok"] == 'W/"v1"'

    forced = FakeClient({"ok": BoardFetch(status="not_modified")})
    ingest_boards([board], forced, scope, force=True)
    assert forced.etags_sent["ok"] is None


def test_ingest_file(db_session: Session, scope) -> None:
    stats = ingest_file(Board("example", "Example Co"), FIXTURE, scope)
    assert (stats.inserted, stats.canada) == (3, 2)


def test_a_broken_response_closes_no_jobs(db_session, scope, company) -> None:
    store_board(db_session, company, fixture_jobs(), etag='W/"old"')
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))

    run = ingest_boards([Board("example", "Example Co")], GreenhouseClient(http=http), scope)

    assert [b.status for b in run.boards] == ["error"]
    assert {j.status for j in jobs_by_id(db_session).values()} == {"open"}
    assert company.etag == 'W/"old"'  # so the next run fetches the board again
