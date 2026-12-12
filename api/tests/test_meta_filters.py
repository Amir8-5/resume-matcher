from datetime import UTC, datetime

T = datetime(2026, 11, 20, tzinfo=UTC)


def test_only_companies_with_listed_jobs(client, make_company, make_job) -> None:
    shopify, acme = make_company("Shopify"), make_company("Acme")
    make_company("Empty")  # no jobs at all
    us_only, closed_only = make_company("US Only"), make_company("Closed Only")
    make_job(T, company=shopify)
    make_job(None, company=shopify)
    make_job(T, company=shopify, status="closed")  # not counted
    make_job(T, company=acme)
    make_job(T, company=us_only, is_canada=False)
    make_job(T, company=closed_only, status="closed")

    body = client.get("/api/v1/meta/filters").json()

    assert body == {
        "companies": [
            {"id": acme.id, "name": "Acme", "job_count": 1},
            {"id": shopify.id, "name": "Shopify", "job_count": 2},
        ]
    }
