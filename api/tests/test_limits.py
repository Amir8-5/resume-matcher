from functools import cache

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request
from test_resumes_api import make_pdf, ready_resume, upload

from api.limits import format_wait, visitor_id
from api.main import app
from api.resumes import get_redis
from core.db import iter_session
from core.resumes import Bullet, ResumeStore, resume_queue
from core.settings import get_settings


@pytest.fixture
def client(redis_conn, db_session):
    app.dependency_overrides[get_redis] = lambda: redis_conn
    app.dependency_overrides[iter_session] = lambda: db_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def limits(monkeypatch):
    """Change limits for one test: limits(rate_resumes_per_hour=2)."""

    def change(**values: int) -> None:
        for name, value in values.items():
            monkeypatch.setattr(get_settings(), name, value)

    return change


@cache  # a PDF carries its creation time, so making it twice gives two different files
def pdf(n: int) -> bytes:
    return make_pdf(lines=("Experience", f"- Built service number {n}"))


def as_visitor(client: TestClient, ip: str) -> TestClient:
    client.headers["X-Client-IP"] = ip
    return client


def request_from(peer: str, header: str | None) -> Request:
    headers = [(b"x-client-ip", header.encode())] if header is not None else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


@pytest.mark.parametrize(
    ("peer", "header", "expected"),
    [
        ("172.18.0.5", "203.0.113.7", "203.0.113.7"),
        ("172.18.0.5", None, "172.18.0.5"),
        ("172.18.0.5", "not an address", "172.18.0.5"),
        ("172.18.0.5", "2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("172.18.0.5", "2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("172.18.0.5", "2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("172.18.0.5", "::ffff:203.0.113.7", "203.0.113.7"),
    ],
)
def test_visitor_id(peer, header, expected):
    assert visitor_id(request_from(peer, header)) == expected


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (1, "1 second"),
        (45, "45 seconds"),
        (60, "1 minute"),
        (61, "2 minutes"),
        (3600, "60 minutes"),
        (3601, "2 hours"),
        (86400, "24 hours"),
    ],
)
def test_format_wait(seconds, text):
    assert format_wait(seconds) == text


def test_sixth_new_resume_in_an_hour_is_refused(client, redis_conn):
    as_visitor(client, "203.0.113.7")
    for n in range(5):
        assert upload(client, pdf(n)).status_code == 202

    r = upload(client, pdf(5))

    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert r.json()["error"]["message"] == (
        "Too many new resumes from your network. Try again in 60 minutes."
    )
    assert 0 < int(r.headers["retry-after"]) <= 3600
    assert len(resume_queue(redis_conn)) == 5
    # A file that was already read is still answered, and other visitors aren't affected.
    assert upload(client, pdf(0)).status_code == 202
    assert upload(as_visitor(client, "203.0.113.8"), pdf(5)).status_code == 202


def test_same_file_and_refused_files_are_not_new_resumes(client, limits):
    limits(rate_resumes_per_hour=2)
    for _ in range(4):
        assert upload(client, pdf(1)).status_code == 202
        assert upload(client, b"just text").status_code == 415
    assert upload(client, pdf(2)).status_code == 202
    assert upload(client, pdf(3)).status_code == 429


def test_daily_limit(client, limits):
    limits(rate_resumes_per_day=1)
    assert upload(client, pdf(1)).status_code == 202
    r = upload(client, pdf(2))
    assert r.status_code == 429
    assert r.json()["error"]["message"].endswith("Try again in 24 hours.")


def test_site_limit_covers_everyone(client, limits):
    limits(rate_resumes_site_per_hour=2)
    assert upload(as_visitor(client, "203.0.113.1"), pdf(1)).status_code == 202
    assert upload(as_visitor(client, "203.0.113.2"), pdf(2)).status_code == 202
    r = upload(as_visitor(client, "203.0.113.3"), pdf(3))
    assert r.status_code == 429
    assert "The site is getting more resumes" in r.json()["error"]["message"]


def test_upload_attempts_count_refused_files(client, limits):
    limits(rate_upload_attempts_per_hour=2)
    for _ in range(2):
        assert upload(client, b"just text").status_code == 415
    r = upload(client, pdf(1))
    assert r.status_code == 429
    assert "Too many uploads" in r.json()["error"]["message"]


def test_bullet_saves(client, redis_conn, limits):
    limits(rate_bullet_saves_per_hour=1)
    store = ResumeStore(redis_conn)
    resume = ready_resume(store)
    url = f"/api/v1/resumes/{resume.id}/bullets"

    def save(text: str):
        return client.patch(url, json={"bullets": [{"section": "skills", "text": text}]})

    first = save("Go")
    assert first.status_code == 202
    before = store.get(resume.id)
    assert save("Rust").status_code == 429
    assert store.get(resume.id) == before
    # Saving without a change costs nothing, so it isn't counted or refused.
    unchanged = [
        {k: b[k] for k in ("id", "section", "text", "entry")} for b in first.json()["bullets"]
    ]
    assert client.patch(url, json={"bullets": unchanged}).status_code == 202


def test_match_searches_and_details(client, redis_conn, limits):
    limits(rate_match_searches_per_minute=1, rate_match_details_per_minute=1)
    resume = ready_resume(ResumeStore(redis_conn))
    url = f"/api/v1/resumes/{resume.id}/matches"

    assert client.get(url).status_code == 200
    r = client.get(url)
    assert r.status_code == 429
    assert 0 < int(r.headers["retry-after"]) <= 60
    # Opening a job has its own counter (404: no such job, but the request was let in).
    assert client.get(f"{url}/1").status_code == 404
    assert client.get(f"{url}/1").status_code == 429


ALICE, BOB = "203.0.113.7", "203.0.113.8"


def test_two_visitors_with_the_same_file_get_separate_resumes(client, redis_conn):
    alices = upload(as_visitor(client, ALICE), pdf(1)).json()["id"]
    bobs = upload(as_visitor(client, BOB), pdf(1)).json()["id"]

    assert alices != bobs
    assert len(resume_queue(redis_conn)) == 2
    # Each still gets their own back.
    assert upload(as_visitor(client, ALICE), pdf(1)).json()["id"] == alices
    assert upload(as_visitor(client, BOB), pdf(1)).json()["id"] == bobs
    assert len(resume_queue(redis_conn)) == 2


def test_edits_and_deletes_do_not_reach_the_other_visitor(client, redis_conn):
    store = ResumeStore(redis_conn)
    ids = {ip: upload(as_visitor(client, ip), pdf(1)).json()["id"] for ip in (ALICE, BOB)}
    for resume_id in ids.values():
        resume = store.get(resume_id)
        resume.status = "ready"
        resume.bullets = [Bullet(1, "skills", "Languages: Go")]
        store.save(resume)

    edit = {"bullets": [{"id": 1, "section": "skills", "text": "Alice's private note"}]}
    assert client.patch(f"/api/v1/resumes/{ids[ALICE]}/bullets", json=edit).status_code == 202
    assert "Alice" not in client.get(f"/api/v1/resumes/{ids[BOB]}").text

    assert client.delete(f"/api/v1/resumes/{ids[ALICE]}").status_code == 204
    assert client.get(f"/api/v1/resumes/{ids[BOB]}").status_code == 200
    # Bob's reuse survives Alice's delete, and Alice starts over with a new resume.
    assert upload(as_visitor(client, BOB), pdf(1)).json()["id"] == ids[BOB]
    assert upload(as_visitor(client, ALICE), pdf(1)).json()["id"] not in ids.values()


def test_one_home_network_is_one_visitor_for_reuse_too(client):
    first = upload(as_visitor(client, "2001:db8:1:2:aaaa::1"), pdf(1)).json()["id"]
    assert upload(as_visitor(client, "2001:db8:1:2:bbbb::9"), pdf(1)).json()["id"] == first
    assert upload(as_visitor(client, "2001:db8:1:3::1"), pdf(1)).json()["id"] != first


def test_a_file_someone_else_uploaded_counts_as_new_for_you(client, limits):
    limits(rate_resumes_per_hour=1)
    assert upload(as_visitor(client, ALICE), pdf(1)).status_code == 202
    as_visitor(client, BOB)
    assert upload(client, pdf(1)).status_code == 202
    assert upload(client, pdf(2)).status_code == 429
