import asyncio
import io
import threading
import zipfile

import docx
import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from api import resumes
from api.main import app
from api.resumes import get_redis
from core.resume_files import MAX_DOCX_UNPACKED_BYTES
from core.resumes import QUEUE_MAX, Bullet, ResumeStore, resume_queue


def make_pdf(lines=("Experience", "- Built a billing service in Go"), pages=1) -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=10)
    for _ in range(pages):
        pdf.add_page()
        for line in lines:
            pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def make_docx() -> bytes:
    document = docx.Document()
    document.add_paragraph("Experience")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


@pytest.fixture
def client(redis_conn):
    app.dependency_overrides[get_redis] = lambda: redis_conn
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def store(redis_conn):
    return ResumeStore(redis_conn)


def upload(client, data: bytes, name="resume.pdf"):
    return client.post("/api/v1/resumes", files={"file": (name, data, "application/octet-stream")})


def ready_resume(store: ResumeStore):
    resume = store.create("h")
    resume.bullets = [
        Bullet(1, "experience", "Built APIs", "Acme"),
        Bullet(2, "education", "BSc Computer Science"),
        Bullet(3, "skills", "Languages: Go"),
    ]
    resume.status = "ready"
    v = np.ones(384, dtype=np.float32) / np.sqrt(384)
    store.set_vectors(resume, {1: v, 3: v}, v)
    return resume


def test_upload_queues_a_parse_job(client, store, redis_conn):
    data = make_pdf()

    r = upload(client, data)

    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "queued"
    assert store.get(body["id"]) is not None
    jobs = resume_queue(redis_conn).get_jobs()
    assert [(j.func_name, j.args) for j in jobs] == [
        ("worker.resumes.jobs.parse_resume", (body["id"], data))
    ]
    assert jobs[0].timeout == 20


def test_docx_is_accepted(client):
    assert upload(client, make_docx(), "resume.docx").status_code == 202


def test_same_file_within_the_hour_returns_the_same_resume(client, redis_conn):
    data = make_pdf()
    first = upload(client, data).json()
    second = upload(client, data, "renamed.pdf").json()

    assert second == first
    assert len(resume_queue(redis_conn)) == 1


@pytest.mark.parametrize(
    ("data", "status", "code"),
    [
        (b"", 400, "empty"),
        (b"hello, I am a text file", 415, "unsupported_type"),
        (b"%PDF-1.7 not really", 400, "unreadable"),
        (make_pdf(pages=4), 400, "too_many_pages"),
        (b"%PDF-" + b"0" * (2 * 1024 * 1024), 413, "too_large"),
    ],
)
def test_upload_rejections(client, redis_conn, data, status, code):
    r = upload(client, data)

    assert r.status_code == status
    assert r.json()["error"]["code"] == code
    assert r.json()["error"]["message"]
    assert len(resume_queue(redis_conn)) == 0


def test_upload_without_a_file_field(client):
    r = client.post("/api/v1/resumes", data={"other": "x"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "bad_request"


def test_full_queue_returns_429_with_retry_after(client, redis_conn, store):
    queue = resume_queue(redis_conn)
    for i in range(QUEUE_MAX):
        queue.enqueue("worker.resumes.jobs.parse_resume", f"id{i}", b"")

    r = upload(client, make_pdf())

    assert r.status_code == 429
    assert r.json()["error"]["code"] == "busy"
    assert int(r.headers["retry-after"]) > 0


def test_get_returns_bullets_without_vectors(client, store):
    resume = ready_resume(store)

    r = client.get(f"/api/v1/resumes/{resume.id}")

    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert 0 < body["expires_in"] <= 3600
    assert body["bullets"][0] == {
        "id": 1,
        "section": "experience",
        "text": "Built APIs",
        "entry": "Acme",
        "edited": False,
        "embedded": True,
    }
    assert [b["embedded"] for b in body["bullets"]] == [True, False, True]
    assert "vector" not in r.text


@pytest.mark.parametrize("resume_id", ["0" * 32, "not-an-id"])
def test_unknown_resume_is_404(client, resume_id):
    for r in (
        client.get(f"/api/v1/resumes/{resume_id}"),
        client.patch(f"/api/v1/resumes/{resume_id}/bullets", json={"bullets": []}),
        client.delete(f"/api/v1/resumes/{resume_id}"),
    ):
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "not_found"


def test_patch_saves_edits_drops_stale_vectors_and_queues_a_reembed(client, store, redis_conn):
    resume = ready_resume(store)

    r = client.patch(
        f"/api/v1/resumes/{resume.id}/bullets",
        json={
            "bullets": [
                {"id": 1, "section": "experience", "text": "Built APIs", "entry": "Acme"},
                {"id": 3, "section": "skills", "text": "Languages: Go, Rust"},
                {"section": "projects", "text": "Wrote a parser"},
            ]
        },
    )

    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "embedding"
    assert [(b["id"], b["edited"]) for b in body["bullets"]] == [(1, False), (3, True), (4, True)]
    assert set(store.bullet_vectors(resume.id)) == {1}
    jobs = resume_queue(redis_conn).get_jobs()
    assert [(j.func_name, j.args) for j in jobs] == [
        ("worker.resumes.jobs.reembed_resume", (resume.id, 1))
    ]


def test_patch_with_no_changes_queues_nothing(client, store, redis_conn):
    resume = ready_resume(store)
    bullets = [
        {"id": b.id, "section": b.section, "text": b.text, "entry": b.entry} for b in resume.bullets
    ]

    r = client.patch(f"/api/v1/resumes/{resume.id}/bullets", json={"bullets": bullets})

    assert r.json()["status"] == "ready"
    assert len(resume_queue(redis_conn)) == 0


def test_patch_rejections(client, store):
    resume = ready_resume(store)
    url = f"/api/v1/resumes/{resume.id}/bullets"

    r = client.patch(url, json={"bullets": [{"id": 99, "section": "skills", "text": "x y"}]})
    assert (r.status_code, r.json()["error"]["code"]) == (400, "invalid_edit")

    queued = store.create("other")
    r = client.patch(f"/api/v1/resumes/{queued.id}/bullets", json={"bullets": []})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "not_ready")

    r = client.patch(url, json={"bullets": [{"section": "hobbies", "text": "x y"}]})
    assert r.status_code == 422


def test_delete(client, store):
    resume = ready_resume(store)

    assert client.delete(f"/api/v1/resumes/{resume.id}").status_code == 204
    assert store.get(resume.id) is None
    assert client.get(f"/api/v1/resumes/{resume.id}").status_code == 404


def test_level_can_be_chosen_and_reset(client, store):
    resume = ready_resume(store)
    resume.detected_level = "intern"
    resume.level_note = "graduating May 2028"
    store.save(resume)
    url = f"/api/v1/resumes/{resume.id}"

    body = client.get(url).json()
    assert (body["level"], body["detected_level"]) == ("intern", "intern")
    assert body["level_note"] == "graduating May 2028"

    r = client.patch(f"{url}/level", json={"level": "junior"})
    assert r.status_code == 200
    assert (r.json()["level"], r.json()["detected_level"]) == ("junior", "intern")
    assert client.get(url).json()["level"] == "junior"

    assert client.patch(f"{url}/level", json={"level": None}).json()["level"] == "intern"
    assert client.patch(f"{url}/level", json={"level": "wizard"}).status_code == 422
    assert client.patch(f"{url}/level", json={}).status_code == 422
    missing = client.patch(f"/api/v1/resumes/{'0' * 32}/level", json={"level": "mid"})
    assert missing.status_code == 404


def test_a_docx_that_unpacks_to_too_much_is_refused(client, redis_conn):
    out = io.BytesIO(make_docx())
    with zipfile.ZipFile(out, "a", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/media/padding.bin", b"0" * (MAX_DOCX_UNPACKED_BYTES + 1))

    r = upload(client, out.getvalue(), "resume.docx")

    assert (r.status_code, r.json()["error"]["code"]) == (400, "unreadable")
    assert len(resume_queue(redis_conn)) == 0


def test_checking_a_file_does_not_hold_up_other_requests(redis_conn, monkeypatch):
    """The health check must finish while an upload is still being checked."""
    checking, release = threading.Event(), threading.Event()

    def slow_page_count(data):
        checking.set()
        assert release.wait(10), "the health check never got through"
        return 1

    monkeypatch.setattr(resumes, "pdf_page_count", slow_page_count)
    monkeypatch.setitem(app.dependency_overrides, get_redis, lambda: redis_conn)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            files = {"file": ("resume.pdf", make_pdf())}
            uploading = asyncio.create_task(http.post("/api/v1/resumes", files=files))
            while not checking.is_set():
                await asyncio.sleep(0.01)
            health = await http.get("/api/v1/healthz")
            release.set()
            return health, await uploading

    health, uploaded = asyncio.run(asyncio.wait_for(scenario(), 15))
    assert (health.status_code, uploaded.status_code) == (200, 202)
