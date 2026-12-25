import pytest
from fastapi.testclient import TestClient
from rq import SimpleWorker

from api.main import app
from api.resumes import connect_redis, get_redis
from core.db import iter_session, make_engine
from core.resumes import WORKER_TTL, resume_queue


@pytest.fixture
def client(redis_conn, db_session):
    app.dependency_overrides[get_redis] = lambda: redis_conn
    app.dependency_overrides[iter_session] = lambda: db_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def worker(redis_conn):
    worker = SimpleWorker([resume_queue(redis_conn)], connection=redis_conn, worker_ttl=WORKER_TTL)
    worker.register_birth()
    return worker


def test_ready(client, worker):
    r = client.get("/api/v1/readyz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": True, "redis": True, "worker": True}


def test_no_worker(client):
    r = client.get("/api/v1/readyz")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable", "database": True, "redis": True, "worker": False}


def test_worker_that_died_is_forgotten(client, worker, redis_conn):
    # A killed worker stays in RQ's list; its own key is what expires.
    assert 0 < redis_conn.ttl(worker.key) <= WORKER_TTL + 60
    redis_conn.delete(worker.key)
    assert client.get("/api/v1/readyz").json()["worker"] is False


def test_redis_down(client):
    app.dependency_overrides[get_redis] = lambda: connect_redis("redis://127.0.0.1:1/0")
    r = client.get("/api/v1/readyz")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable", "database": True, "redis": False, "worker": False}


def test_database_down(client, worker):
    from sqlalchemy.orm import Session

    engine = make_engine("postgresql://nobody:x@127.0.0.1:1/none")
    with Session(engine) as broken:
        app.dependency_overrides[iter_session] = lambda: broken
        r = client.get("/api/v1/readyz")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable", "database": False, "redis": True, "worker": True}
