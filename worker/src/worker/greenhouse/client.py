"""HTTP client for the public Greenhouse Job Board API.

One GET per board returns every open job (no pagination). Requests are spaced out,
gzip is on (boards can be ~10 MB uncompressed), and the board's ETag is sent back so an
unchanged board answers 304 with no body.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

log = logging.getLogger(__name__)

BASE_URL = "https://boards-api.greenhouse.io/v1/boards"
USER_AGENT = "resume-matcher/0.1"
RETRY_STATUSES = {429, 500, 502, 503, 504}
# The longest we let a server's Retry-After hold up the run, in seconds.
MAX_RETRY_AFTER = 60.0


@dataclass
class BoardFetch:
    status: Literal["ok", "not_modified", "not_found"]
    jobs: list[dict[str, Any]] = field(default_factory=list)
    etag: str | None = None


class GreenhouseClient:
    def __init__(
        self,
        http: httpx.Client | None = None,
        min_interval: float = 1.0,
        max_attempts: int = 3,
        backoff: float = 2.0,
        sleep=time.sleep,
        clock=time.monotonic,
    ) -> None:
        self._http = http or httpx.Client(
            timeout=60, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )
        self._min_interval = min_interval
        self._max_attempts = max_attempts
        self._backoff = backoff
        self._sleep = sleep
        self._clock = clock
        self._last_request: float | None = None

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "GreenhouseClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def fetch_board(self, token: str, etag: str | None = None) -> BoardFetch:
        """GET every job on a board, with full content, departments and offices."""
        headers = {"If-None-Match": etag} if etag else {}
        url = f"{BASE_URL}/{token}/jobs"
        for attempt in range(1, self._max_attempts + 1):
            self._wait_turn()
            response = self._http.get(url, params={"content": "true"}, headers=headers)
            if response.status_code not in RETRY_STATUSES or attempt == self._max_attempts:
                break
            delay = _retry_after(response) or self._backoff * attempt
            log.warning("%s: HTTP %s, retrying in %.0fs", token, response.status_code, delay)
            self._sleep(delay)

        if response.status_code == 304:
            return BoardFetch(status="not_modified", etag=etag)
        if response.status_code == 404:
            return BoardFetch(status="not_found")
        response.raise_for_status()
        return BoardFetch(
            status="ok",
            jobs=board_jobs(response.json()),
            etag=response.headers.get("etag"),
        )

    def _wait_turn(self) -> None:
        now = self._clock()
        if self._last_request is not None:
            wait = self._min_interval - (now - self._last_request)
            if wait > 0:
                self._sleep(wait)
                now += wait
        self._last_request = now


def board_jobs(body: Any) -> list[dict[str, Any]]:
    """The job list of a board response. Ingestion closes every job that isn't in it, so a
    body without a list must fail instead of reading as an empty board."""
    jobs = body.get("jobs") if isinstance(body, dict) else None
    if not isinstance(jobs, list):
        raise ValueError("board response has no job list")
    return jobs


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after", "")
    # Digits only: the header can also be a date, and float() would accept "nan" or "-5".
    return min(float(value), MAX_RETRY_AFTER) if value.isascii() and value.isdigit() else None
