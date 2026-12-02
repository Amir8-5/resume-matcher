import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from worker.greenhouse.normalize import (
    content_hash,
    html_to_text,
    is_canada,
    location_is_canadian,
    normalize_job,
)

FIXTURE = Path(__file__).parent / "fixtures" / "greenhouse_board.json"


def fixture_jobs() -> list[dict]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["jobs"]


# Location strings seen on real boards (Faire, Stripe, Databricks, Affirm), plus traps.
@pytest.mark.parametrize(
    "location",
    [
        "Toronto, ON",
        "Kitchener-Waterloo, ON; Toronto, ON",
        "Remote Canada",
        "Toronto",
        "Toronto ",
        "Toronto, CA",
        "Toronto, Canada",
        "Toronto Canada, San Francisco, Remote in US, Remote in Canada",
        "SEA, SF, NY, Toronto",
        "Chicago, IL; Atlanta, GA; Toronto, Canada",
        "Calgary, Canada; Montréal, Canada; Toronto, Canada",
        "British Columbia, Canada",
        "Ontario, Canada",
        "Montreal, QC",
        "Bellevue, Washington; Mountain View, California; Vancouver, Canada",
        "Vancouver",
        "London, ON",
        "New York, US, Canada, Remote",
        "Canada",
    ],
)
def test_canadian_locations(location: str) -> None:
    assert location_is_canadian(location)


@pytest.mark.parametrize(
    "location",
    [
        "San Francisco, CA",
        "Remote US",
        "Remote - US",
        "London",
        "London, UK",
        "Tokyo, Japan",
        "Vancouver, Washington",
        "Vancouver, WA",
        "Waterloo, Iowa",
        "SF, NYC, CHI, ATL, SEA",
        "New York, New York, United States; San Francisco, California, United States",
        "Victoria, Australia",
        "Hamilton, New Zealand",
        "",
        None,
    ],
)
def test_non_canadian_locations(location: str | None) -> None:
    assert not location_is_canadian(location)


def test_offices_can_make_a_job_canadian() -> None:
    offices = [{"name": "Toronto, ON", "location": "Toronto, Ontario, Canada"}]
    assert is_canada("USA", offices)
    assert is_canada(None, [{"name": "Canada Locations", "location": None}])
    assert not is_canada("USA", [{"name": "US", "location": None}])


def test_html_to_text_unescapes_once_and_strips_tags() -> None:
    raw = (
        "&lt;p&gt;Build APIs &amp;amp; pipelines.&lt;/p&gt;"
        "&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;/ul&gt;"
    )
    assert html_to_text(raw) == "Build APIs & pipelines.\nPython"
    assert html_to_text(None) == ""


def test_normalize_job_fields() -> None:
    job = normalize_job(fixture_jobs()[0])
    assert job.external_id == "1001"
    assert job.title == "Software Engineer, Backend"
    assert job.location_raw == "Toronto, ON"
    assert job.is_canada is True
    assert job.language == "en"
    assert job.url.endswith("/jobs/1001")
    assert job.posted_at == datetime(2026, 11, 20, 14, 30, tzinfo=UTC)
    assert "3+ years of Python" in job.description_text
    assert "<" not in job.description_text


def test_canada_flags_for_fixture() -> None:
    assert [normalize_job(j).is_canada for j in fixture_jobs()] == [True, False, True]


def test_content_hash_tracks_content_changes() -> None:
    job = fixture_jobs()[0]
    same = dict(job, updated_at="2027-01-01T00:00:00Z", internal_job_id=999)
    changed = dict(job, content=job["content"] + "&lt;p&gt;New line&lt;/p&gt;")
    assert content_hash(job) == content_hash(same)
    assert content_hash(job) != content_hash(changed)
