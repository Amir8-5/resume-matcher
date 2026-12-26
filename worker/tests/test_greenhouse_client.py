import httpx
import pytest

from worker.greenhouse.client import GreenhouseClient


def make_client(handler, sleeps: list[float] | None = None) -> GreenhouseClient:
    sleeps = sleeps if sleeps is not None else []
    clock = iter(range(1000))
    return GreenhouseClient(
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=sleeps.append,
        clock=lambda: float(next(clock)) * 0.1,
    )


def test_ok_returns_jobs_and_etag() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/boards/faire/jobs"
        assert request.url.params["content"] == "true"
        return httpx.Response(200, json={"jobs": [{"id": 1}]}, headers={"ETag": 'W/"abc"'})

    fetch = make_client(handler).fetch_board("faire")
    assert fetch.status == "ok"
    assert fetch.jobs == [{"id": 1}]
    assert fetch.etag == 'W/"abc"'


def test_sends_etag_and_handles_304() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["If-None-Match"] == 'W/"abc"'
        return httpx.Response(304)

    fetch = make_client(handler).fetch_board("faire", etag='W/"abc"')
    assert fetch.status == "not_modified"
    assert fetch.etag == 'W/"abc"'


def test_404_is_not_found() -> None:
    fetch = make_client(lambda r: httpx.Response(404)).fetch_board("nope")
    assert fetch.status == "not_found"


def test_retries_503_honouring_retry_after() -> None:
    responses = iter(
        [httpx.Response(503, headers={"Retry-After": "7"}), httpx.Response(200, json={"jobs": []})]
    )
    sleeps: list[float] = []
    fetch = make_client(lambda r: next(responses), sleeps).fetch_board("faire")
    assert fetch.status == "ok"
    assert 7.0 in sleeps


def test_gives_up_after_max_attempts() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        make_client(lambda r: httpx.Response(500)).fetch_board("faire")


def test_spaces_requests_out() -> None:
    sleeps: list[float] = []
    client = make_client(lambda r: httpx.Response(200, json={"jobs": []}), sleeps)
    client.fetch_board("a")
    client.fetch_board("b")
    # The fake clock advances 0.1s per call, so the second request waits ~0.9s.
    assert sleeps and 0.8 <= sleeps[0] <= 1.0


@pytest.mark.parametrize("body", [{}, {"error": "maintenance"}, {"jobs": None}, []])
def test_a_200_without_a_job_list_is_an_error_not_an_empty_board(body) -> None:
    with pytest.raises(ValueError, match="no job list"):
        make_client(lambda r: httpx.Response(200, json=body)).fetch_board("faire")


@pytest.mark.parametrize(
    ("header", "waits"), [("7", 7), ("86400", 60), ("-5", 2), ("nan", 2), ("Wed, 21 Oct", 2)]
)
def test_retry_after_is_capped_and_ignored_when_odd(header: str, waits: float) -> None:
    responses = iter(
        [
            httpx.Response(503, headers={"Retry-After": header}),
            httpx.Response(200, json={"jobs": []}),
        ]
    )
    sleeps: list[float] = []
    make_client(lambda r: next(responses), sleeps).fetch_board("faire")
    assert waits in sleeps
