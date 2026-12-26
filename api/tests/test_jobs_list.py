import base64
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from api.cursor import Cursor, encode_cursor

T1 = datetime(2026, 12, 1, tzinfo=UTC)
T2 = datetime(2026, 11, 20, 14, 3, 7, 123456, tzinfo=UTC)
T3 = datetime(2026, 11, 10, tzinfo=UTC)
T4 = datetime(2026, 11, 1, tzinfo=UTC)


def walk(client: TestClient, params: str = "", limit: int = 2) -> list[list[int]]:
    """Follow next_cursor to the end; return the ids on each page."""
    pages, cursor = [], None
    while True:
        query = f"/api/v1/jobs?limit={limit}{params}" + (f"&cursor={cursor}" if cursor else "")
        body = client.get(query).json()
        pages.append([item["id"] for item in body["items"]])
        cursor = body["next_cursor"]
        if cursor is None:
            return pages


def test_pagination_never_skips_or_repeats(client, make_job) -> None:
    # Inserted out of order, so ids don't follow posting order. With limit=2 the pages
    # are [A, B] [C, D] [E, F] [G]: the B/C tie and the F/G NULLs straddle page boundaries.
    g = make_job(None)
    e = make_job(T4)
    c = make_job(T2)
    a = make_job(T1)
    f = make_job(None)  # higher id than G, so F sorts first among the NULLs
    b = make_job(T2)  # same posted_at as C, higher id, so B comes first
    d = make_job(T3)
    make_job(T1, status="closed")
    make_job(T1, is_canada=False)

    pages = walk(client)

    assert pages == [[a.id, b.id], [c.id, d.id], [e.id, f.id], [g.id]]


def test_item_fields(client, make_company, make_job) -> None:
    job = make_job(T2, company=make_company("Shopify"))
    [item] = client.get("/api/v1/jobs").json()["items"]
    assert item == {
        "id": job.id,
        "title": "Software Engineer",
        "company_name": "Shopify",
        "location_raw": "Toronto, ON",
        "posted_at": "2026-11-20T14:03:07.123456Z",
        "url": job.url,
    }


def test_location_filter_is_a_literal_substring(client, make_job) -> None:
    toronto = make_job(T1, location_raw="Toronto, Ontario, Canada")
    make_job(T2, location_raw="Montreal, QC")
    percent = make_job(T3, location_raw="100% remote")
    assert walk(client, "&location=toronto") == [[toronto.id]]
    assert walk(client, "&location=%25") == [[percent.id]]  # %25 is "%" in a URL


def test_company_and_posted_after_filters(client, make_company, make_job) -> None:
    acme, other = make_company("Acme"), make_company("Other")
    new = make_job(T1, company=acme)
    make_job(T4, company=acme)  # too old
    make_job(None, company=acme)  # undated: can't prove it's recent
    make_job(T1, company=other)
    assert walk(client, f"&company={acme.id}&posted_after=2026-11-15") == [[new.id]]


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "company=abc", "posted_after=soon"])
def test_bad_params_are_422(client, query: str) -> None:
    assert client.get(f"/api/v1/jobs?{query}").status_code == 422


def test_bad_cursor_is_400(client) -> None:
    response = client.get("/api/v1/jobs?cursor=hello")
    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid cursor"}


HUGE = 10**20  # more than Postgres's bigint holds


@pytest.mark.parametrize(
    ("path", "status"),
    [
        (f"/jobs/{HUGE}", 422),
        (f"/jobs?company={HUGE}", 422),
        ("/jobs?location=%00", 422),
        (f"/jobs?cursor={encode_cursor(Cursor(posted_at=None, id=HUGE))}", 400),
        ("/jobs?cursor=" + base64.urlsafe_b64encode(b"[" * 30_000).decode(), 400),
    ],
    ids=["job id", "company", "location", "cursor id", "nested cursor"],
)
def test_values_postgres_or_json_cannot_take_are_refused(client, path: str, status: int) -> None:
    assert client.get(f"/api/v1{path}").status_code == status
