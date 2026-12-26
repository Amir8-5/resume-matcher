"""Limits on JSON bodies, and 422 answers that don't repeat what was sent."""

import pytest
from fastapi.testclient import TestClient

from api.body_limit import MAX_JSON_BYTES
from api.main import app
from api.resumes import get_redis
from core.resumes import MAX_BULLET_CHARS, MAX_BULLETS, Bullet, ResumeStore

JSON = {"content-type": "application/json"}


@pytest.fixture
def client(redis_conn):
    app.dependency_overrides[get_redis] = lambda: redis_conn
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def url(redis_conn) -> str:
    store = ResumeStore(redis_conn)
    resume = store.create("h")
    resume.status = "ready"
    resume.bullets = [Bullet(1, "skills", "Languages: Go")]
    store.save(resume)
    return f"/api/v1/resumes/{resume.id}/bullets"


def in_chunks(total: int):
    """A body sent without a Content-Length."""
    for _ in range(0, total, 64 * 1024):
        yield b" " * (64 * 1024)


@pytest.mark.parametrize("send_length", [True, False])
def test_a_huge_body_is_refused(client, url, send_length):
    size = MAX_JSON_BYTES + 64 * 1024
    r = client.patch(url, content=b" " * size if send_length else in_chunks(size), headers=JSON)
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "too_large"


def test_the_largest_valid_edit_fits(client, url):
    # A character outside the basic plane is 12 bytes when JSON-escaped, as here.
    bullets = [
        {"section": "projects", "text": "🚀" * MAX_BULLET_CHARS, "entry": "x" * 200}
        for _ in range(MAX_BULLETS)
    ]
    r = client.patch(url, json={"bullets": bullets})
    assert r.status_code == 202
    assert len(r.json()["bullets"]) == MAX_BULLETS


def test_a_422_does_not_repeat_the_resume_text(client, url):
    private = "Call me at 416-555-0100. " * 100
    r = client.patch(url, json={"bullets": [{"section": "skills", "text": private}]})
    assert r.status_code == 422
    assert "416-555-0100" not in r.text
    assert r.json()["detail"][0]["loc"] == ["body", "bullets", 0, "text"]


def test_half_a_surrogate_pair_is_a_422_not_a_crash(client, url):
    body = b'{"bullets": [{"section": "skills", "text": "bad \\ud800 text"}]}'
    assert client.patch(url, content=body, headers=JSON).status_code == 422
