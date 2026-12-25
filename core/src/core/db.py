"""Database engine and sessions (sync SQLAlchemy + psycopg 3)."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session, sessionmaker

from core.settings import get_settings

CONNECT_TIMEOUT = 3  # seconds


def sqlalchemy_url(url: str | URL) -> URL:
    """Point a plain postgresql:// URL at the psycopg 3 driver."""
    parsed = make_url(url)
    if parsed.drivername in ("postgresql", "postgres"):
        parsed = parsed.set(drivername="postgresql+psycopg")
    return parsed


def make_engine(url: str | URL | None = None, **kwargs: Any) -> Engine:
    kwargs.setdefault("pool_pre_ping", True)
    # psycopg otherwise tries for two minutes, holding requests while Postgres is down.
    kwargs.setdefault("connect_args", {"connect_timeout": CONNECT_TIMEOUT})
    return create_engine(sqlalchemy_url(url or get_settings().database_url), **kwargs)


@lru_cache
def get_engine() -> Engine:
    return make_engine()


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def iter_session() -> Iterator[Session]:
    """Yield a session; commit on success, roll back on error.

    Usable directly as a FastAPI dependency; use session_scope() in plain code.
    """
    session = get_sessionmaker()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


session_scope = contextmanager(iter_session)
