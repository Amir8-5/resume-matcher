"""Resume endpoints (build step 3): upload, poll, edit bullets, delete.

Anonymous until step 6: the random id is the only key. Resumes live in Redis for an
hour (core.resumes); the worker parses and embeds them from the RQ queue. Errors use
{"error": {"code", "message"}} so the web app can show the message as-is.
"""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry
from starlette.formparsers import MultiPartParser
from starlette.requests import ClientDisconnect

from api.errors import ApiError, ErrorResponse
from api.limits import VisitorDep, check_bullet_save, check_new_resume, check_upload_attempt
from core.levels import Level
from core.resume_files import (
    MAX_PAGES,
    MAX_UPLOAD_BYTES,
    detect_type,
    docx_fits,
    pdf_page_count,
)
from core.resumes import (
    MAX_BULLET_CHARS,
    MAX_BULLETS,
    QUEUE_MAX,
    RETRY_AFTER_SECONDS,
    BulletEdit,
    EditError,
    Resume,
    ResumeStore,
    SectionKind,
    Status,
    apply_edits,
    enqueue_parse,
    enqueue_reembed,
    redis_client,
    resume_queue,
    upload_hash,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])

# Multipart overhead (boundaries, part headers) on top of the file itself.
MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES + 64 * 1024
# Starlette spools uploads over 1 MB to a temp file; keep the whole (capped) request in
# memory instead, so a resume is never written to disk.
MultiPartParser.spool_max_size = MAX_REQUEST_BYTES

_redis: Redis | None = None


def connect_redis(url: str | None = None) -> Redis:
    # One quick retry, for a connection Redis has dropped. The default of several with
    # growing pauses would hold every request for many seconds while Redis is down.
    return redis_client(url, socket_connect_timeout=2, retry=Retry(NoBackoff(), 1))


def get_redis() -> Redis:
    global _redis
    if _redis is None:
        _redis = connect_redis()
    return _redis


RedisDep = Annotated[Redis, Depends(get_redis)]
_ID = re.compile(r"^[0-9a-f]{32}$")


class BulletOut(BaseModel):
    id: int
    section: SectionKind
    text: str
    entry: str | None
    edited: bool
    # Whether this bullet is matched against job requirements (Experience, Projects, Skills).
    embedded: bool


class ResumeOut(BaseModel):
    id: str
    status: Status
    error: str | None
    bullets: list[BulletOut]
    # The level matches are ranked for: the user's choice, else the detected one.
    level: Level | None
    detected_level: Level | None
    # What the detected level is based on, e.g. "graduating May 2028".
    level_note: str | None
    # Seconds until the resume is deleted; None once it is gone.
    expires_in: int | None


class UploadAccepted(BaseModel):
    id: str
    status: Status


class BulletIn(BaseModel):
    id: int | None = Field(None, description="Existing bullet id; omit for a new bullet")
    section: SectionKind
    text: Annotated[str, Field(min_length=1, max_length=MAX_BULLET_CHARS)]
    entry: Annotated[str | None, Field(max_length=200)] = None


class BulletsPatch(BaseModel):
    """The full list of bullets, in order. Bullets left out are deleted."""

    bullets: Annotated[list[BulletIn], Field(max_length=MAX_BULLETS)]


class LevelPatch(BaseModel):
    level: Level | None = Field(description="null goes back to the detected level")


def to_out(resume: Resume, store: ResumeStore) -> ResumeOut:
    return ResumeOut(
        id=resume.id,
        status=resume.status,
        error=resume.error,
        bullets=[
            BulletOut(
                id=b.id,
                section=b.section,
                text=b.text,
                entry=b.entry,
                edited=b.edited,
                embedded=b.is_embedded,
            )
            for b in resume.bullets
        ],
        level=resume.level,
        detected_level=resume.detected_level,
        level_note=resume.level_note,
        expires_in=store.expires_in(resume.id),
    )


def load_resume(store: ResumeStore, resume_id: str) -> Resume:
    resume = store.get(resume_id) if _ID.match(resume_id) else None
    if resume is None:
        raise _not_found()
    return resume


_load = load_resume


def _not_found() -> ApiError:
    return ApiError(404, "not_found", "This resume doesn't exist or has expired. Upload it again.")


async def _read_upload(request: Request) -> bytes:
    """The `file` part of a multipart body, refusing anything over the size cap early."""
    length = request.headers.get("content-length")
    if length is not None and length.isdigit() and int(length) > MAX_REQUEST_BYTES:
        raise _too_large()

    body = bytearray()
    try:
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > MAX_REQUEST_BYTES:
                raise _too_large()
    except ClientDisconnect as exc:
        raise ApiError(400, "bad_request", "The upload was interrupted.") from exc

    async def replay():
        return {"type": "http.request", "body": bytes(body), "more_body": False}

    buffered = Request(request.scope, replay)
    try:
        form = await buffered.form(max_files=1, max_fields=1)
    except Exception as exc:  # malformed multipart, wrong content type
        raise ApiError(
            400, "bad_request", "Send the resume as multipart form field `file`."
        ) from exc
    upload = form.get("file")
    if upload is None or isinstance(upload, str):
        raise ApiError(400, "bad_request", "Send the resume as multipart form field `file`.")
    data = await upload.read()
    await form.close()
    return data


def _too_large() -> ApiError:
    mb = MAX_UPLOAD_BYTES // (1024 * 1024)
    return ApiError(413, "too_large", f"The file is too large; the limit is {mb} MB.")


UPLOAD_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {
                            "type": "string",
                            "format": "binary",
                            "description": f"PDF (at most {MAX_PAGES} pages) or DOCX, "
                            f"at most {MAX_UPLOAD_BYTES // (1024 * 1024)} MB",
                        }
                    },
                }
            }
        },
    }
}


@router.post(
    "",
    status_code=202,
    response_model=UploadAccepted,
    openapi_extra=UPLOAD_BODY,
    responses={
        400: {"model": ErrorResponse, "description": "Empty, unreadable or too many pages"},
        413: {"model": ErrorResponse, "description": "File too large"},
        415: {"model": ErrorResponse, "description": "Not a PDF or DOCX"},
        429: {"model": ErrorResponse, "description": "Rate limit or full queue; see Retry-After"},
    },
)
async def upload_resume(request: Request, redis: RedisDep, visitor: VisitorDep) -> UploadAccepted:
    """Queue a resume for parsing. Poll GET /resumes/{id} until status is ready or failed.

    Uploading the same file again within the hour returns the same resume, and doesn't
    count as a new one. That holds per visitor: nobody is given someone else's resume.
    """
    # Only reading the body is async. The rest (Redis, opening the file) blocks, so it runs
    # in a thread; on the event loop, one slow file would stall every other request.
    await run_in_threadpool(check_upload_attempt, redis, visitor)
    data = await _read_upload(request)
    return await run_in_threadpool(_accept_upload, redis, visitor, data)


def _accept_upload(redis: Redis, visitor: str, data: bytes) -> UploadAccepted:
    if not data:
        raise ApiError(400, "empty", "The file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise _too_large()
    file_type = detect_type(data)
    if file_type is None:
        raise ApiError(415, "unsupported_type", "Upload a PDF or Word (.docx) file.")
    if file_type == "pdf":
        pages = pdf_page_count(data)
        if pages is None:
            raise ApiError(400, "unreadable", "This PDF can't be read.")
        if pages > MAX_PAGES:
            raise ApiError(400, "too_many_pages", f"Resumes can be at most {MAX_PAGES} pages.")
    elif not docx_fits(data):
        raise ApiError(400, "unreadable", "This Word file is too large once unpacked.")

    store = ResumeStore(redis)
    file_hash = upload_hash(visitor, data)
    existing = store.find_by_hash(file_hash)
    if existing is not None:
        return UploadAccepted(id=existing.id, status=existing.status)

    queue = resume_queue(redis)
    if len(queue) >= QUEUE_MAX:
        raise ApiError(
            429,
            "busy",
            "Lots of resumes are being read right now. Try again in a moment.",
            headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
        )
    check_new_resume(redis, visitor)
    resume = store.create(file_hash)
    enqueue_parse(queue, resume.id, data)
    return UploadAccepted(id=resume.id, status=resume.status)


@router.get(
    "/{resume_id}",
    response_model=ResumeOut,
    responses={404: {"model": ErrorResponse, "description": "Unknown or expired"}},
)
def get_resume(resume_id: str, redis: RedisDep) -> ResumeOut:
    store = ResumeStore(redis)
    return to_out(_load(store, resume_id), store)


@router.patch(
    "/{resume_id}/bullets",
    status_code=202,
    response_model=ResumeOut,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid edit"},
        404: {"model": ErrorResponse, "description": "Unknown or expired"},
        409: {"model": ErrorResponse, "description": "Still parsing, failed, or edited meanwhile"},
        429: {"model": ErrorResponse, "description": "Rate limit; see Retry-After"},
    },
)
def edit_bullets(
    resume_id: str, body: BulletsPatch, redis: RedisDep, visitor: VisitorDep
) -> ResumeOut:
    """Replace the bullets. Changed and new ones are re-embedded (status embedding → ready)."""
    store = ResumeStore(redis)
    resume = _load(store, resume_id)
    if resume.status not in ("ready", "embedding"):
        raise ApiError(409, "not_ready", "This resume can't be edited until it has been read.")

    version = resume.version
    edits = [BulletEdit(b.id, b.section, b.text, b.entry) for b in body.bullets]
    try:
        stale = apply_edits(resume, edits)
    except EditError as exc:
        raise ApiError(400, "invalid_edit", str(exc).capitalize() + ".") from exc
    if resume.version == version:
        return to_out(resume, store)

    check_bullet_save(redis, visitor)
    resume.status = "embedding"
    resume.error = None
    result = store.save(resume, expected_version=version, drop_vectors=stale)
    if result == "gone":
        raise _not_found()
    if result == "conflict":
        raise ApiError(409, "conflict", "This resume changed while saving. Reload and try again.")
    enqueue_reembed(resume_queue(redis), resume.id, resume.version)
    return to_out(resume, store)


@router.patch(
    "/{resume_id}/level",
    response_model=ResumeOut,
    responses={404: {"model": ErrorResponse, "description": "Unknown or expired"}},
)
def set_level(resume_id: str, body: LevelPatch, redis: RedisDep) -> ResumeOut:
    """Choose the level to rank jobs for, or reset it to the detected one."""
    store = ResumeStore(redis)
    resume = _load(store, resume_id)
    if store.choose_level(resume.id, body.level) != "ok":
        raise _not_found()
    resume.chosen_level = body.level
    return to_out(resume, store)


@router.delete(
    "/{resume_id}",
    status_code=204,
    response_class=Response,
    responses={404: {"model": ErrorResponse, "description": "Unknown or expired"}},
)
def delete_resume(resume_id: str, redis: RedisDep) -> Response:
    if not _ID.match(resume_id) or not ResumeStore(redis).delete(resume_id):
        raise _not_found()
    return Response(status_code=204)
