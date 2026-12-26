"""Anonymous resumes in Redis (build step 3; accounts and Postgres come in step 6).

One Redis hash per resume, `resume:{id}`, expiring RESUME_TTL seconds after upload:
- `meta`: JSON (status, error, sections, bullets, version, detected level);
- `level`: the level the user picked, if any;
- `vec:{bullet_id}`: float32 bytes of an embedded bullet;
- `vector`: float32 bytes of the resume vector (normalized mean of its bullet vectors).
`resume-hash:{upload_hash}` points at the resume a visitor got for a file, so the same
upload from them within the hour is answered without parsing again. The visitor is part of
the hash: someone else with the same file gets a resume of their own, since an id lets its
holder read, edit and delete. The file itself is never stored.

The id is a random 128-bit token: knowing it is what grants access until step 6 adds
sessions.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import struct
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal

from redis import Redis
from rq import Queue, Worker
from rq.exceptions import NoSuchJobError
from rq.job import Job

from core.levels import Degree, Level
from core.settings import get_settings

if TYPE_CHECKING:
    # numpy comes with the worker's embed extra; the api image doesn't have it.
    import numpy as np

RESUME_TTL = 3600
QUEUE_NAME = "resumes"
# More queued resumes than this → 429 with Retry-After.
QUEUE_MAX = 20
RETRY_AFTER_SECONDS = 30
PARSE_TIMEOUT = 20
MAX_BULLETS = 80
MAX_BULLET_CHARS = 500

Status = Literal["queued", "parsing", "embedding", "ready", "failed"]
WriteResult = Literal["ok", "gone", "conflict"]
SectionKind = Literal["experience", "projects", "skills", "education", "summary", "other"]
# Sections whose bullets are embedded and matched against job requirements.
EMBEDDED_SECTIONS: tuple[SectionKind, ...] = ("experience", "projects", "skills")


@dataclass
class Bullet:
    id: int
    section: SectionKind
    text: str
    # Heading of the entry it belongs to ("Acme Corp · Software Developer"), if any.
    entry: str | None = None
    edited: bool = False

    @property
    def is_embedded(self) -> bool:
        return self.section in EMBEDDED_SECTIONS


@dataclass
class Resume:
    id: str
    status: Status
    # From upload_hash: the visitor and the file together.
    file_hash: str
    created_at: str
    error: str | None = None
    bullets: list[Bullet] = field(default_factory=list)
    # Bumped by every edit, so a re-embed job can tell it is stale.
    version: int = 0
    # Read from the dates and titles in the file; None when it doesn't say enough.
    detected_level: Level | None = None
    # Why, in a few words: "graduating May 2028".
    level_note: str | None = None
    degree: Degree | None = None
    # The user's own choice. Kept in its own Redis field, not in meta, so that a running
    # parse or re-embed job, which writes meta back, can't undo it.
    chosen_level: Level | None = None

    @property
    def level(self) -> Level | None:
        return self.chosen_level or self.detected_level

    def to_json(self) -> str:
        data = asdict(self)
        del data["chosen_level"]
        return json.dumps(data)

    @classmethod
    def from_json(cls, raw: str | bytes) -> Resume:
        data = json.loads(raw)
        data["bullets"] = [Bullet(**b) for b in data["bullets"]]
        return cls(**data)

    def next_bullet_id(self) -> int:
        return max((b.id for b in self.bullets), default=0) + 1


def new_id() -> str:
    return secrets.token_hex(16)


def redis_client(url: str | None = None, **kwargs: Any) -> Redis:
    return Redis.from_url(url or get_settings().redis_url, **kwargs)


def _key(resume_id: str) -> str:
    return f"resume:{resume_id}"


def upload_hash(visitor: str, data: bytes) -> str:
    """Identifies one visitor's upload of one file, without storing either."""
    return hashlib.sha256(visitor.encode() + b"\0" + data).hexdigest()


def _hash_key(file_hash: str) -> str:
    return f"resume-hash:{file_hash}"


def _vec_field(bullet_id: int) -> str:
    return f"vec:{bullet_id}"


# Atomic conditional HSET. A resume that expired must not come back (without a TTL)
# because a late job wrote to it, and a job working from an older version of the
# bullets must not overwrite a newer edit. ARGV[1]: expected version or ''; ARGV[2]: n,
# then n fields to delete, then field, value pairs to set. Returns 1 written, 0 gone,
# -1 version conflict.
_CONDITIONAL_HSET = """
if redis.call('EXISTS', KEYS[1]) == 0 then return 0 end
if ARGV[1] ~= '' then
  local meta = redis.call('HGET', KEYS[1], 'meta')
  if not meta or tostring(cjson.decode(meta)['version']) ~= ARGV[1] then return -1 end
end
local n = tonumber(ARGV[2])
if n > 0 then redis.call('HDEL', KEYS[1], unpack(ARGV, 3, 2 + n)) end
redis.call('HSET', KEYS[1], unpack(ARGV, 3 + n))
return 1
"""


class ResumeStore:
    def __init__(self, redis: Redis, ttl: int = RESUME_TTL) -> None:
        self.redis = redis
        self.ttl = ttl
        self._conditional_hset = redis.register_script(_CONDITIONAL_HSET)

    def _write(
        self,
        resume_id: str,
        mapping: dict[str, bytes | str],
        expected_version: int | None,
        delete: list[str] | None = None,
    ) -> WriteResult:
        expected = "" if expected_version is None else str(expected_version)
        delete = delete or []
        args: list[bytes | str] = [
            expected,
            str(len(delete)),
            *delete,
            *(x for pair in mapping.items() for x in pair),
        ]
        result = int(self._conditional_hset(keys=[_key(resume_id)], args=args))
        return {1: "ok", 0: "gone", -1: "conflict"}[result]  # type: ignore[return-value]

    def create(self, file_hash: str) -> Resume:
        resume = Resume(
            id=new_id(),
            status="queued",
            file_hash=file_hash,
            created_at=datetime.now(UTC).isoformat(),
        )
        key = _key(resume.id)
        with self.redis.pipeline() as pipe:
            pipe.hset(key, "meta", resume.to_json())
            pipe.expire(key, self.ttl)
            pipe.set(_hash_key(file_hash), resume.id, ex=self.ttl)
            pipe.execute()
        return resume

    def get(self, resume_id: str) -> Resume | None:
        raw, chosen = self.redis.hmget(_key(resume_id), "meta", "level")
        if raw is None:
            return None
        resume = Resume.from_json(raw)
        resume.chosen_level = chosen.decode() if chosen else None  # type: ignore[assignment]
        return resume

    def choose_level(self, resume_id: str, level: Level | None) -> WriteResult:
        """Remember the level the user picked; None goes back to the detected one."""
        return self._write(resume_id, {"level": level or ""}, None)

    def find_by_hash(self, file_hash: str) -> Resume | None:
        resume_id = self.redis.get(_hash_key(file_hash))
        if resume_id is None:
            return None
        resume = self.get(resume_id.decode())
        return resume if resume is not None and resume.status != "failed" else None

    def save(
        self,
        resume: Resume,
        expected_version: int | None = None,
        drop_vectors: list[int] | None = None,
    ) -> WriteResult:
        """Write meta back (keeping the original expiry), dropping the given bullet vectors.

        With expected_version, only if the stored meta still has that version.
        """
        delete = [_vec_field(b) for b in drop_vectors or []]
        return self._write(resume.id, {"meta": resume.to_json()}, expected_version, delete)

    def set_vectors(
        self,
        resume: Resume,
        vectors: dict[int, np.ndarray],
        resume_vector: np.ndarray | None,
        expected_version: int | None = None,
    ) -> WriteResult:
        """Store bullet vectors and meta together; drop vectors of bullets that are gone."""
        import numpy as np

        key = _key(resume.id)
        mapping: dict[str, bytes | str] = {
            _vec_field(bid): np.asarray(v, dtype=np.float32).tobytes() for bid, v in vectors.items()
        }
        if resume_vector is not None:
            mapping["vector"] = np.asarray(resume_vector, dtype=np.float32).tobytes()
        mapping["meta"] = resume.to_json()
        result = self._write(resume.id, mapping, expected_version)
        if result != "ok":
            return result
        keep = {_vec_field(b.id) for b in resume.bullets if b.is_embedded}
        stale = [f for f in (f.decode() for f in self.redis.hkeys(key)) if f.startswith("vec:")]
        stale = [f for f in stale if f not in keep]
        if resume_vector is None:
            stale.append("vector")
        if stale:
            self.redis.hdel(key, *stale)
        return "ok"

    def bullet_vectors(self, resume_id: str) -> dict[int, np.ndarray]:
        import numpy as np

        out: dict[int, np.ndarray] = {}
        for name, raw in self.redis.hgetall(_key(resume_id)).items():
            name = name.decode()
            if name.startswith("vec:"):
                out[int(name[4:])] = np.frombuffer(raw, dtype=np.float32)
        return out

    def resume_vector(self, resume_id: str) -> np.ndarray | None:
        import numpy as np

        raw = self.redis.hget(_key(resume_id), "vector")
        return np.frombuffer(raw, dtype=np.float32) if raw is not None else None

    def resume_vector_list(self, resume_id: str) -> list[float] | None:
        """The resume vector as plain floats — safe to call without numpy (api image)."""
        raw = self.redis.hget(_key(resume_id), "vector")
        if raw is None:
            return None
        if len(raw) % 4 != 0:
            raise ValueError(f"corrupt resume vector byte length: {len(raw)}")
        count = len(raw) // 4
        return list(struct.unpack(f"<{count}f", raw))

    def expires_in(self, resume_id: str) -> int | None:
        ttl = self.redis.ttl(_key(resume_id))
        return ttl if ttl is not None and ttl >= 0 else None

    def delete(self, resume_id: str) -> bool:
        resume = self.get(resume_id)
        if resume is None:
            return False
        self.redis.delete(_key(resume_id))
        _drop_parse_job(self.redis, resume_id)
        # Only drop the same-file pointer if it still points at this resume.
        if self.redis.get(_hash_key(resume.file_hash)) == resume_id.encode():
            self.redis.delete(_hash_key(resume.file_hash))
        return True


@dataclass(frozen=True)
class BulletEdit:
    """One bullet in a PATCH: id None for a new bullet."""

    id: int | None
    section: SectionKind
    text: str
    entry: str | None = None


class EditError(ValueError):
    pass


def apply_edits(resume: Resume, edits: list[BulletEdit]) -> list[int]:
    """Replace the resume's bullets with `edits` (the full list, in order).

    Bullets missing from the list are deleted; new or changed ones are marked edited.
    Returns the ids whose stored vectors are now stale (changed or deleted). Bumps the
    version when anything changed.
    """
    if len(edits) > MAX_BULLETS:
        raise EditError(f"at most {MAX_BULLETS} bullets")
    existing = {b.id: b for b in resume.bullets}
    seen: set[int] = set()
    next_id = resume.next_bullet_id()
    bullets: list[Bullet] = []
    stale: list[int] = []
    for edit in edits:
        text = " ".join(edit.text.split())
        if not text:
            raise EditError("bullet text can't be empty")
        if len(text) > MAX_BULLET_CHARS:
            raise EditError(f"bullets can be at most {MAX_BULLET_CHARS} characters")
        old = existing.get(edit.id) if edit.id is not None else None
        if edit.id is not None and old is None:
            raise EditError(f"unknown bullet id {edit.id}")
        if edit.id is not None and edit.id in seen:
            raise EditError(f"bullet id {edit.id} appears twice")
        if old is None:
            bullets.append(Bullet(next_id, edit.section, text, edit.entry, edited=True))
            next_id += 1
            continue
        seen.add(old.id)
        if old.text == text and old.section == edit.section:
            bullets.append(Bullet(old.id, old.section, old.text, edit.entry, old.edited))
        else:
            bullets.append(Bullet(old.id, edit.section, text, edit.entry, edited=True))
            stale.append(old.id)
    stale.extend(bid for bid in existing if bid not in seen)

    changed = bool(stale) or [(b.id, b.section, b.text, b.entry) for b in bullets] != [
        (b.id, b.section, b.text, b.entry) for b in resume.bullets
    ]
    resume.bullets = bullets
    if changed:
        resume.version += 1
    return stale


# RQ jobs, enqueued by dotted path so the api never imports the worker (or torch).
PARSE_JOB = "worker.resumes.jobs.parse_resume"
REEMBED_JOB = "worker.resumes.jobs.reembed_resume"


def resume_queue(redis: Redis) -> Queue:
    return Queue(QUEUE_NAME, connection=redis)


# Seconds; an idle worker checks in every WORKER_TTL - 15. RQ forgets one that died
# without saying so WORKER_TTL + 60 after its last check-in (its default is 8 minutes).
WORKER_TTL = 75


def has_live_worker(redis: Redis) -> bool:
    return bool(Worker.all(queue=resume_queue(redis)))


def _parse_job_id(resume_id: str) -> str:
    # RQ logs job ids, and a resume's id is what grants access to it, so only a hash.
    return "parse-" + hashlib.sha256(resume_id.encode()).hexdigest()[:32]


def _drop_parse_job(redis: Redis, resume_id: str) -> None:
    """Remove a parse job that is still queued: its payload is the resume file."""
    try:
        Job.fetch(_parse_job_id(resume_id), connection=redis).delete()
    except NoSuchJobError:
        pass


def enqueue_parse(queue: Queue, resume_id: str, data: bytes) -> None:
    # The file rides in the job payload. result_ttl=0 and failure_ttl=0 drop the job, and
    # the file with it, as soon as it has run; a failure's traceback is in the worker's log.
    # RQ logs the description, which defaults to the call with its arguments: the resume's
    # id and the start of the file.
    queue.enqueue(
        PARSE_JOB,
        resume_id,
        data,
        job_id=_parse_job_id(resume_id),
        description="parse a resume",
        job_timeout=PARSE_TIMEOUT,
        result_ttl=0,
        failure_ttl=0,
        ttl=RESUME_TTL,
    )


def enqueue_reembed(queue: Queue, resume_id: str, version: int) -> None:
    queue.enqueue(
        REEMBED_JOB,
        resume_id,
        version,
        description="re-embed a resume",
        job_timeout=PARSE_TIMEOUT,
        result_ttl=0,
        failure_ttl=0,
        ttl=RESUME_TTL,
    )
