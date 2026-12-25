"""Liveness and readiness.

/healthz only says the API process answers (Compose restarts and start order use it).
/readyz says whether the site works: database, Redis, and a worker to read resumes.
"""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.resumes import get_redis
from core.db import iter_session
from core.resumes import has_live_worker

log = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class Readiness(BaseModel):
    status: Literal["ok", "unavailable"]
    database: bool
    redis: bool
    worker: bool


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


def _database_ok(session: Session) -> bool:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        session.rollback()
        log.warning("readyz: database check failed: %s", exc)
        return False
    return True


@router.get(
    "/readyz",
    response_model=Readiness,
    responses={503: {"model": Readiness, "description": "Something the site needs is down"}},
)
def readyz(
    response: Response,
    session: Annotated[Session, Depends(iter_session)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> Readiness:
    database = _database_ok(session)
    try:
        redis.ping()
        redis_ok, worker = True, has_live_worker(redis)
    except RedisError as exc:
        log.warning("readyz: redis check failed: %s", exc)
        redis_ok = worker = False
    ok = database and redis_ok and worker
    if not ok:
        response.status_code = 503
    return Readiness(
        status="ok" if ok else "unavailable", database=database, redis=redis_ok, worker=worker
    )
