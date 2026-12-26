"""RQ jobs: parse an uploaded resume, and re-embed it after edits.

The RQ entry points (`parse_resume`, `reembed_resume`) take only plain arguments; the
`run_*` functions they call take the store and embedder, so tests can pass fakes.
File bytes arrive in the job payload and are never written anywhere.
"""

import logging
from datetime import UTC, datetime

from redis import Redis
from rq import get_current_job
from rq.timeouts import JobTimeoutException

from core.embedding import Embedder, normalized_mean
from core.resume_files import detect_type
from core.resumes import Bullet, ResumeStore, redis_client
from worker.resumes.level import estimate_level
from worker.resumes.parse import ResumeError, extract_lines, section_blocks, split_sections

log = logging.getLogger(__name__)

_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    """One model per worker process, loaded on first use (or at startup by the worker)."""
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder


def _store() -> ResumeStore:
    # The queue's own connection, so the store and the queue are the same Redis.
    job = get_current_job()
    conn: Redis = job.connection if job is not None else redis_client()
    return ResumeStore(conn)


def parse_resume(resume_id: str, data: bytes) -> None:
    run_parse(_store(), get_embedder(), resume_id, data)


def reembed_resume(resume_id: str, version: int) -> None:
    run_reembed(_store(), get_embedder(), resume_id, version)


def run_parse(store: ResumeStore, embedder: Embedder, resume_id: str, data: bytes) -> None:
    resume = store.get(resume_id)
    if resume is None:
        log.info("a resume expired or was deleted before parsing")
        return
    resume.status = "parsing"
    store.save(resume, expected_version=0)
    try:
        file_type = detect_type(data)
        if file_type is None:
            raise ResumeError("unsupported_type", "Upload a PDF or Word (.docx) file.")
        lines = extract_lines(data, file_type)
        parsed = split_sections(lines)
        resume.bullets = [
            Bullet(i, p.section, p.text, p.entry) for i, p in enumerate(parsed, start=1)
        ]
        if not any(b.is_embedded for b in resume.bullets):
            raise ResumeError(
                "no_bullets",
                "We couldn't find Experience, Projects or Skills sections in this resume.",
            )
        estimate = estimate_level(section_blocks(lines), datetime.now(UTC).date())
        resume.detected_level = estimate.level
        resume.level_note = estimate.note
        resume.degree = estimate.degree
        resume.status = "embedding"
        if store.save(resume, expected_version=0) != "ok":
            return
        _embed_and_store(store, embedder, resume, existing={}, expected_version=0)
    except ResumeError as exc:
        _fail(store, resume_id, exc.message, version=0)
    except JobTimeoutException:
        _fail(store, resume_id, "This resume took too long to read. Try a simpler file.", 0)
        raise
    except Exception:
        _fail(store, resume_id, "Something went wrong reading this resume. Try another file.", 0)
        raise


def run_reembed(store: ResumeStore, embedder: Embedder, resume_id: str, version: int) -> None:
    resume = store.get(resume_id)
    if resume is None or resume.version != version:
        # Expired, or edited again: the newer edit queued its own job.
        return
    try:
        result = _embed_and_store(
            store,
            embedder,
            resume,
            existing=store.bullet_vectors(resume_id),
            expected_version=version,
        )
        if result == "conflict":
            # Never log the id: whoever has it can open the resume.
            log.info("a resume was edited during re-embedding; the newer job will finish")
    except Exception:
        _fail(store, resume_id, "Something went wrong updating this resume.", version)
        raise


def _embed_and_store(store, embedder, resume, existing, expected_version):
    embedded = [b for b in resume.bullets if b.is_embedded]
    todo = [b for b in embedded if b.id not in existing]
    fresh = embedder.embed_queries([b.text for b in todo])
    vectors = dict(existing)
    vectors.update({b.id: v for b, v in zip(todo, fresh, strict=True)})
    vectors = {b.id: vectors[b.id] for b in embedded}
    resume_vector = normalized_mean(list(vectors.values())) if vectors else None
    resume.status = "ready"
    resume.error = None
    new = {bid: v for bid, v in vectors.items() if bid not in existing}
    return store.set_vectors(resume, new, resume_vector, expected_version=expected_version)


def _fail(store: ResumeStore, resume_id: str, message: str, version: int | None = None) -> None:
    resume = store.get(resume_id)
    if resume is None:
        return
    resume.status = "failed"
    resume.error = message
    store.save(resume, expected_version=version)
