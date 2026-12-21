import copy
import hashlib
import html
import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from core.embedding import DIM, Embedder
from core.models import Job, JobChunk
from worker.greenhouse.ingest import store_board, sync_companies
from worker.greenhouse.seeds import Board
from worker.requirements.embed import content_html, embed_jobs

FIXTURE = Path(__file__).parent / "fixtures" / "greenhouse_board.json"

POSTING = """<p><strong>About us</strong></p><p>We build payments.</p>
<p><strong>Requirements</strong></p>
<ul><li>3+ years of Python experience</li><li>Experience with Postgres is a plus</li></ul>"""


class HashModel:
    """Deterministic stand-in for the model: a unit vector derived from each text."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def encode(self, sentences, **kwargs):
        self.texts.extend(sentences)
        out = []
        for s in sentences:
            seed = int.from_bytes(hashlib.sha256(s.encode()).digest()[:4], "little")
            v = np.random.default_rng(seed).normal(size=DIM)
            out.append(v / np.linalg.norm(v))
        return np.array(out, dtype=np.float32)


def posting(external_id: int, content: str, location: str = "Toronto, ON", language="en"):
    job = copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8"))["jobs"][0])
    job.update(
        id=external_id,
        title=f"Engineer {external_id}",
        content=html.escape(content),
        location={"name": location},
        language=language,
    )
    job["offices"] = []
    return job


@pytest.fixture
def scope(db_session: Session):
    @contextmanager
    def _scope():
        yield db_session
        db_session.flush()

    return _scope


@pytest.fixture
def board(db_session: Session):
    company = sync_companies(db_session, [Board("example", "Example Co")])["example"]

    def _store(*jobs):
        store_board(db_session, company, list(jobs), etag=None)
        db_session.flush()

    return _store


@pytest.fixture
def model() -> HashModel:
    return HashModel()


def job(session: Session, external_id: int) -> Job:
    found = session.scalar(select(Job).where(Job.external_id == str(external_id)))
    session.refresh(found)
    return found


def chunks(session: Session, job_id: int) -> list[tuple[int, str, str, float]]:
    rows = session.scalars(
        select(JobChunk).where(JobChunk.job_id == job_id).order_by(JobChunk.position)
    )
    return [(c.position, c.kind, c.text, c.weight) for c in rows]


def test_content_html_unescapes_greenhouse_content_once():
    assert (
        content_html({"content": "&lt;li&gt;A &amp;amp; B&lt;/li&gt;"}, None)
        == "<li>A &amp; B</li>"
    )
    assert content_html(None, "Plain <text>") == "Plain &lt;text&gt;"


def test_first_run_embeds_eligible_jobs(db_session, scope, board, model):
    board(
        posting(1, POSTING),
        posting(2, POSTING, location="San Francisco, CA"),
        posting(3, POSTING, language="fr"),
    )

    stats = embed_jobs(scope, Embedder(model=model))

    assert (stats.embedded, stats.chunks, stats.skipped_language) == (1, 2, 1)
    toronto = job(db_session, 1)
    assert chunks(db_session, toronto.id) == [
        (0, "must", "3+ years of Python experience", 1.0),
        (1, "nice", "Experience with Postgres is a plus", 0.5),
    ]
    assert model.texts[0] == "passage: 3+ years of Python experience"
    assert toronto.embedded_hash == toronto.content_hash
    assert np.isclose(np.linalg.norm(toronto.job_vector), 1.0)
    for other in (2, 3):
        assert job(db_session, other).job_vector is None
        assert job(db_session, other).embedded_hash is None


def test_rerun_skips_unchanged_jobs_unless_forced(db_session, scope, board, model):
    board(posting(1, POSTING))
    embed_jobs(scope, Embedder(model=model))

    assert embed_jobs(scope, Embedder(model=model)).embedded == 0
    assert embed_jobs(scope, Embedder(model=model), force=True).embedded == 1
    assert len(chunks(db_session, job(db_session, 1).id)) == 2


def test_changed_content_replaces_the_chunks(db_session, scope, board, model):
    board(posting(1, POSTING), posting(2, POSTING))
    embed_jobs(scope, Embedder(model=model))
    before = job(db_session, 2).job_vector.copy()

    board(
        posting(1, "<h2>Requirements</h2><ul><li>Five years of Go in production</li></ul>"),
        posting(2, POSTING),
    )
    stats = embed_jobs(scope, Embedder(model=model))

    assert stats.embedded == 1
    assert chunks(db_session, job(db_session, 1).id) == [
        (0, "must", "Five years of Go in production", 1.0)
    ]
    assert np.array_equal(job(db_session, 2).job_vector, before)


def test_closed_job_loses_its_vector_and_chunks(db_session, scope, board, model):
    board(posting(1, POSTING))
    embed_jobs(scope, Embedder(model=model))
    db_session.execute(update(Job).where(Job.external_id == "1").values(status="closed"))

    stats = embed_jobs(scope, Embedder(model=model))

    closed = job(db_session, 1)
    assert stats.cleared == 1
    assert closed.job_vector is None and closed.embedded_hash is None
    assert chunks(db_session, closed.id) == []


def test_job_without_requirements_is_marked_done_without_a_vector(db_session, scope, board, model):
    board(posting(1, "<p>Hi</p>"))

    stats = embed_jobs(scope, Embedder(model=model))

    empty = job(db_session, 1)
    assert (stats.embedded, stats.no_requirements) == (0, 1)
    assert empty.job_vector is None and empty.embedded_hash == empty.content_hash
    assert embed_jobs(scope, Embedder(model=model)).no_requirements == 0


def test_limit_and_batches(db_session, scope, board, model):
    board(*(posting(i, POSTING) for i in range(1, 6)))

    assert embed_jobs(scope, Embedder(model=model), limit=2).embedded == 2
    assert embed_jobs(scope, Embedder(model=model), batch_size=2).embedded == 3


def test_embed_jobs_routes_writes_through_vector_index(db_session, scope, board, model):
    from core.vector_index import PgVectorIndex

    upserted: list[int] = []
    deleted: list[int] = []

    class SpyIndex(PgVectorIndex):
        def upsert(self, items):
            upserted.extend(item.job_id for item in items)
            super().upsert(items)

        def delete(self, job_ids):
            deleted.extend(job_ids)
            super().delete(job_ids)

    board(posting(1, POSTING), posting(2, "<p>Hi</p>"))
    embed_jobs(scope, Embedder(model=model), index_factory=SpyIndex)

    j1, j2 = job(db_session, 1), job(db_session, 2)
    assert upserted == [j1.id]
    assert deleted == [j2.id]

    db_session.execute(update(Job).where(Job.id == j1.id).values(status="closed"))
    embed_jobs(scope, Embedder(model=model), index_factory=SpyIndex)
    assert j1.id in deleted

    # Updating an already-embedded job so it has no requirements must also call delete.
    board(posting(3, POSTING))
    embed_jobs(scope, Embedder(model=model), index_factory=SpyIndex)
    j3 = job(db_session, 3)
    assert j3.id in upserted
    board(posting(3, "<p>Hi</p>"))
    embed_jobs(scope, Embedder(model=model), index_factory=SpyIndex)
    assert j3.id in deleted
    assert job(db_session, 3).job_vector is None
    assert chunks(db_session, j3.id) == []


def test_levels_are_stored_and_refreshed_without_embedding_again(db_session, scope, board, model):
    intern = posting(2, POSTING)
    intern["title"] = "Software Engineer Intern"
    french = posting(3, POSTING, language="fr")
    board(posting(1, POSTING), intern, french)

    assert embed_jobs(scope, Embedder(model=model)).leveled == 2
    assert (job(db_session, 1).level, job(db_session, 1).min_years) == ("mid", 3)
    assert (job(db_session, 2).level, job(db_session, 2).min_years) == ("intern", None)
    assert job(db_session, 3).level is None

    # As after a change to the rules: no model work, only the stale level is rewritten.
    db_session.execute(update(Job).where(Job.external_id == "1").values(level="senior"))
    model.texts.clear()
    assert embed_jobs(scope, Embedder(model=model)).leveled == 1
    db_session.expire_all()
    assert job(db_session, 1).level == "mid"
    assert model.texts == []
