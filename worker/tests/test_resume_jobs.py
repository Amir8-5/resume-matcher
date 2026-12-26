import logging

import numpy as np
import pytest
from fpdf import FPDF
from rq import SimpleWorker
from test_embed_jobs import HashModel

from core.embedding import Embedder
from core.resumes import (
    BulletEdit,
    ResumeStore,
    apply_edits,
    enqueue_parse,
    resume_queue,
)
from worker.resumes import jobs
from worker.resumes.jobs import run_parse, run_reembed

LINES = [
    "Sam Lee",
    "sam@example.com",
    "Experience",
    "Acme Corp 2024 - 2025",
    "- Built a billing service in Go",
    "- Cut p95 latency by 40% with Redis caching",
    "Education",
    "BSc Computer Science 2026",
    "Skills",
    "Languages: Python, Go",
]


def make_pdf(lines: list[str]) -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=10)
    pdf.add_page()
    for line in lines:
        pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


@pytest.fixture
def model():
    return HashModel()


@pytest.fixture
def embedder(model):
    return Embedder(model=model)


@pytest.fixture
def store(redis_conn):
    return ResumeStore(redis_conn)


def test_parse_embeds_experience_projects_and_skills_only(store, embedder, model):
    resume = store.create("h")

    run_parse(store, embedder, resume.id, make_pdf(LINES))

    resume = store.get(resume.id)
    assert resume.status == "ready"
    assert [(b.section, b.text) for b in resume.bullets] == [
        ("experience", "Built a billing service in Go"),
        ("experience", "Cut p95 latency by 40% with Redis caching"),
        ("education", "BSc Computer Science 2026"),
        ("skills", "Languages: Python, Go"),
    ]
    assert model.texts == [
        "query: Built a billing service in Go",
        "query: Cut p95 latency by 40% with Redis caching",
        "query: Languages: Python, Go",
    ]
    vectors = store.bullet_vectors(resume.id)
    assert set(vectors) == {1, 2, 4}
    mean = np.mean([vectors[i] for i in (1, 2, 4)], axis=0)
    assert np.allclose(store.resume_vector(resume.id), mean / np.linalg.norm(mean), atol=1e-6)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"just some text", "Upload a PDF or Word"),
        (make_pdf(["Education", "BSc Computer Science 2026"]), "couldn't find Experience"),
        (b"%PDF-1.7 broken", "can't be read"),
    ],
)
def test_parse_failures_set_failed_status(store, embedder, data, message):
    resume = store.create("h")

    run_parse(store, embedder, resume.id, data)

    resume = store.get(resume.id)
    assert resume.status == "failed"
    assert message in resume.error
    assert store.resume_vector(resume.id) is None


def test_parse_of_an_expired_resume_does_nothing(store, embedder, redis_conn):
    resume = store.create("h")
    redis_conn.delete(f"resume:{resume.id}")

    run_parse(store, embedder, resume.id, make_pdf(LINES))

    assert store.get(resume.id) is None


def test_reembed_only_embeds_changed_bullets(store, embedder, model):
    resume = store.create("h")
    run_parse(store, embedder, resume.id, make_pdf(LINES))
    resume = store.get(resume.id)
    before = store.bullet_vectors(resume.id)
    model.texts.clear()

    edits = [BulletEdit(b.id, b.section, b.text, b.entry) for b in resume.bullets]
    edits[1] = BulletEdit(2, "experience", "Cut p95 latency by 60% with Redis caching")
    del edits[3]  # the Skills line
    edits.append(BulletEdit(None, "projects", "Wrote a resume parser in Python"))
    stale = apply_edits(resume, edits)
    store.save(resume, expected_version=0, drop_vectors=stale)
    run_reembed(store, embedder, resume.id, resume.version)

    assert stale == [2, 4]
    assert model.texts == [
        "query: Cut p95 latency by 60% with Redis caching",
        "query: Wrote a resume parser in Python",
    ]
    after = store.bullet_vectors(resume.id)
    assert set(after) == {1, 2, 5}
    assert np.array_equal(after[1], before[1])
    assert store.get(resume.id).status == "ready"


def test_reembed_skips_a_stale_version(store, embedder, model):
    resume = store.create("h")
    run_parse(store, embedder, resume.id, make_pdf(LINES))
    model.texts.clear()

    run_reembed(store, embedder, resume.id, version=7)

    assert model.texts == []


def test_rq_worker_runs_the_parse_job(redis_conn, embedder, monkeypatch):
    monkeypatch.setattr(jobs, "_embedder", embedder)
    store = ResumeStore(redis_conn)
    queue = resume_queue(redis_conn)
    resume = store.create("h")

    enqueue_parse(queue, resume.id, make_pdf(LINES))
    SimpleWorker([queue], connection=redis_conn).work(burst=True)

    assert store.get(resume.id).status == "ready"
    assert len(queue) == 0


def test_a_job_that_times_out_marks_the_resume_failed(redis_conn, embedder, monkeypatch):
    import time

    import core.resumes

    def slow(lines):
        for _ in range(50):
            time.sleep(0.1)
        return []

    monkeypatch.setattr(jobs, "_embedder", embedder)
    monkeypatch.setattr(jobs, "split_sections", slow)
    monkeypatch.setattr(core.resumes, "PARSE_TIMEOUT", 1)
    store = ResumeStore(redis_conn)
    queue = resume_queue(redis_conn)
    resume = store.create("h")

    enqueue_parse(queue, resume.id, make_pdf(LINES))
    SimpleWorker([queue], connection=redis_conn).work(burst=True)

    resume = store.get(resume.id)
    assert resume.status == "failed"
    assert "took too long" in resume.error


def test_parse_estimates_the_level_and_edits_keep_it(store, embedder):
    resume = store.create("h")
    lines = [line.replace("BSc Computer Science 2026", "BSc, Expected May 2090") for line in LINES]

    run_parse(store, embedder, resume.id, make_pdf(lines))

    resume = store.get(resume.id)
    assert (resume.level, resume.level_note, resume.degree) == (
        "intern",
        "graduating May 2090",
        "bachelor",
    )

    apply_edits(resume, [BulletEdit(1, "experience", "Built a billing service in Rust")])
    resume.status = "embedding"
    store.save(resume, expected_version=0, drop_vectors=[1])
    store.choose_level(resume.id, "junior")
    run_reembed(store, embedder, resume.id, resume.version)
    after = store.get(resume.id)
    assert (after.status, after.level, after.detected_level) == ("ready", "junior", "intern")


def redis_holds(redis_conn, needle: bytes) -> bool:
    """Whether any key or value in the test database contains these bytes."""
    for key in redis_conn.keys():
        if needle in key or needle in (redis_conn.dump(key) or b""):
            return True
    return False


SECRET = b"Sam Lee 416-555-0100"


def test_a_crashed_parse_leaves_no_file_and_logs_nothing_private(
    redis_conn, embedder, monkeypatch, caplog
):
    def crash(*args):
        raise RuntimeError("parser bug")

    monkeypatch.setattr(jobs, "_embedder", embedder)
    monkeypatch.setattr(jobs, "extract_lines", crash)
    monkeypatch.setattr(logging.getLogger("rq.worker"), "propagate", True)
    caplog.set_level(logging.INFO)
    store = ResumeStore(redis_conn)
    queue = resume_queue(redis_conn)
    resume = store.create("h")

    # Uncompressible, so Redis's own string compression can't hide it from the search.
    enqueue_parse(queue, resume.id, b"%PDF-" + SECRET)
    description = queue.get_jobs()[0].description
    SimpleWorker([queue], connection=redis_conn).work(burst=True, logging_level="INFO")

    assert store.get(resume.id).status == "failed"
    assert queue.failed_job_registry.count == 0
    assert not redis_holds(redis_conn, SECRET)
    assert "parser bug" in caplog.text  # the failure itself is still logged
    for text in (caplog.text, description):
        assert resume.id not in text
        assert SECRET.decode() not in text


def test_deleting_a_queued_resume_deletes_its_file(redis_conn):
    store = ResumeStore(redis_conn)
    queue = resume_queue(redis_conn)
    resume, other = store.create("h1"), store.create("h2")
    enqueue_parse(queue, resume.id, b"%PDF-first")
    enqueue_parse(queue, other.id, b"%PDF-second")

    assert store.delete(resume.id)

    assert [job.args[0] for job in queue.get_jobs()] == [other.id]
    assert len(redis_conn.keys("rq:job:*")) == 1
