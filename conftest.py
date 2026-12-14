"""Shared pytest fixtures: a real Postgres test database, migrated once per run.
Redis tests use database 15 of the Compose Redis (or TEST_REDIS_URL), flushed per test.

The test DB is TEST_DATABASE_URL if set, otherwise DATABASE_URL's database with a
`_test` suffix (e.g. resume_matcher_test on the Compose Postgres). It is wiped and
migrated to head at the start of each run; each test runs in a rolled-back transaction.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import Engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from core.db import make_engine, sqlalchemy_url
from core.migrate import alembic_config
from core.settings import get_settings


def test_database_url() -> URL:
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        return sqlalchemy_url(explicit)
    url = sqlalchemy_url(get_settings().database_url)
    return url.set(database=f"{url.database}_test")


def _ensure_database(url: URL) -> None:
    admin = make_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
            )
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    except OperationalError as exc:
        pytest.fail(
            f"Can't reach Postgres at {url.render_as_string(hide_password=True)} "
            f"(start it with `docker compose up -d postgres`): {exc.orig}",
            pytrace=False,
        )
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def db_url() -> URL:
    return test_database_url()


@pytest.fixture(scope="session")
def db_engine(db_url: URL) -> Iterator[Engine]:
    _ensure_database(db_url)
    engine = make_engine(db_url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(alembic_config(db_url.render_as_string(hide_password=False)), "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back after the test (commits become savepoints)."""
    with db_engine.connect() as conn:
        outer = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


def test_redis_url() -> str:
    """TEST_REDIS_URL, else the configured Redis on database 15 (flushed around each test)."""
    explicit = os.environ.get("TEST_REDIS_URL")
    if explicit:
        return explicit
    base = get_settings().redis_url.rsplit("/", 1)[0]
    return f"{base}/15"


@pytest.fixture
def redis_conn() -> Iterator[Redis]:
    conn = Redis.from_url(test_redis_url())
    try:
        conn.ping()
    except RedisConnectionError as exc:
        pytest.fail(
            f"Can't reach Redis at {test_redis_url()} "
            f"(start it with `docker compose up -d redis`): {exc}",
            pytrace=False,
        )
    conn.flushdb()
    yield conn
    conn.flushdb()
    conn.close()
