from datetime import UTC, datetime

from api.jobs import make_snippet

T = datetime(2026, 11, 20, tzinfo=UTC)


def test_open_job(client, make_job) -> None:
    job = make_job(T, description_text="Build things.\n\n  Ship them.")
    body = client.get(f"/api/v1/jobs/{job.id}").json()
    assert body["status"] == "open"
    assert body["snippet"] == "Build things. Ship them."
    assert body["url"] == job.url


def test_closed_job_is_still_returned(client, make_job) -> None:
    job = make_job(T, status="closed")
    response = client.get(f"/api/v1/jobs/{job.id}")
    assert response.status_code == 200
    assert response.json()["status"] == "closed"


def test_missing_and_non_canadian_are_404(client, make_job) -> None:
    us_job = make_job(T, is_canada=False)
    for job_id in (us_job.id, 999_999):
        response = client.get(f"/api/v1/jobs/{job_id}")
        assert response.status_code == 404
        assert response.json() == {"detail": "Job not found"}


def test_snippet_cuts_at_a_sentence_or_word() -> None:
    assert make_snippet(None) is None
    assert make_snippet("Short.") == "Short."
    sentence = "a" * 150 + ". " + "b" * 200
    assert make_snippet(sentence) == "a" * 150 + "."
    words = "word " * 100
    snippet = make_snippet(words)
    assert snippet.endswith("word…") and len(snippet) <= 251
