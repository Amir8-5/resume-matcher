"""Per-visitor rate limits: who is asking, how much they may do, and the 429 they get.

The API is only called by the web server, so the connection's address is the web
container's. The web server passes the visitor's address on in X-Client-IP. Trusting that
header is safe only while nothing else can reach the API (production publishes no ports).
"""

import ipaddress
import math
from collections.abc import Sequence
from typing import Annotated

from fastapi import Depends, Request
from redis import Redis

from api.errors import ApiError
from core.rate_limit import DAY, HOUR, MINUTE, Limit, hit
from core.settings import get_settings

CLIENT_IP_HEADER = "x-client-ip"
EVERYONE = "all"


def visitor_id(request: Request) -> str:
    """The visitor's address; IPv6 by /64, since one home or phone gets a whole /64."""
    peer = request.client.host if request.client else "unknown"
    for candidate in (request.headers.get(CLIENT_IP_HEADER), peer):
        try:
            address = ipaddress.ip_address((candidate or "").strip())
        except ValueError:
            continue
        if isinstance(address, ipaddress.IPv6Address):
            if address.ipv4_mapped is None:
                return str(ipaddress.ip_network((int(address), 64), strict=False))
            address = address.ipv4_mapped
        return str(address)
    return peer


VisitorDep = Annotated[str, Depends(visitor_id)]


def format_wait(seconds: int) -> str:
    if seconds < MINUTE:
        return "1 second" if seconds == 1 else f"{seconds} seconds"
    if seconds <= HOUR:
        n, unit = math.ceil(seconds / MINUTE), "minute"
    else:
        n, unit = math.ceil(seconds / HOUR), "hour"
    return f"{n} {unit}" if n == 1 else f"{n} {unit}s"


def _enforce(redis: Redis, limits: Sequence[tuple[Limit, str]], messages: dict[str, str]) -> None:
    blocked = hit(redis, limits)
    if blocked is None:
        return
    raise ApiError(
        429,
        "rate_limited",
        f"{messages[blocked.limit.name]} Try again in {format_wait(blocked.retry_after)}.",
        headers={"Retry-After": str(blocked.retry_after)},
    )


def check_upload_attempt(redis: Redis, visitor: str) -> None:
    """Counts every upload, including files that are then refused."""
    limit = Limit("upload-attempt", get_settings().rate_upload_attempts_per_hour, HOUR)
    _enforce(redis, [(limit, visitor)], {limit.name: "Too many uploads from your network."})


def check_new_resume(redis: Redis, visitor: str) -> None:
    """Counts resumes that will be parsed: per visitor, and across the whole site."""
    settings = get_settings()
    hourly = Limit("resume-hour", settings.rate_resumes_per_hour, HOUR)
    daily = Limit("resume-day", settings.rate_resumes_per_day, DAY)
    site = Limit("resume-site", settings.rate_resumes_site_per_hour, HOUR)
    personal = "Too many new resumes from your network."
    _enforce(
        redis,
        [(hourly, visitor), (daily, visitor), (site, EVERYONE)],
        {
            hourly.name: personal,
            daily.name: personal,
            site.name: "The site is getting more resumes than it can read right now.",
        },
    )


def check_bullet_save(redis: Redis, visitor: str) -> None:
    limit = Limit("bullet-save", get_settings().rate_bullet_saves_per_hour, HOUR)
    _enforce(redis, [(limit, visitor)], {limit.name: "Too many edits in a short time."})


def check_match_search(redis: Redis, visitor: str) -> None:
    limit = Limit("match-search", get_settings().rate_match_searches_per_minute, MINUTE)
    _enforce(redis, [(limit, visitor)], {limit.name: "Too many searches in a short time."})


def check_match_detail(redis: Redis, visitor: str) -> None:
    limit = Limit("match-detail", get_settings().rate_match_details_per_minute, MINUTE)
    _enforce(redis, [(limit, visitor)], {limit.name: "Too many jobs opened in a short time."})
