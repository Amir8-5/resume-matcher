"""Fixed-window rate limits in Redis.

A window opens at the first hit and closes `seconds` later, so "5 per hour" means at most
5 hits before the counter resets. (A burst across a reset can fit up to twice that in an
hour; good enough for keeping one visitor from using up a small server.)
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from redis import Redis

HOUR = 3600
DAY = 24 * HOUR
MINUTE = 60


@dataclass(frozen=True)
class Limit:
    # Names the counter, e.g. "upload-hour". Two limits must not share one.
    name: str
    count: int
    seconds: int


@dataclass(frozen=True)
class Blocked:
    limit: Limit
    retry_after: int


# Check every counter first and count only if all have room, so a request refused by one
# limit doesn't use up the others. KEYS: counters; ARGV: count, seconds per counter.
# Returns {index of the blocking counter, seconds left}, or {0, 0} when allowed. When
# several block, the one that takes longest to reset is reported.
_HIT = """
local blocked, wait = 0, 0
for i, key in ipairs(KEYS) do
  if tonumber(redis.call('GET', key) or '0') >= tonumber(ARGV[2 * i - 1]) then
    local left = redis.call('TTL', key)
    if left < 1 then left = 1 end
    if left > wait then blocked, wait = i, left end
  end
end
if blocked > 0 then return {blocked, wait} end
for i, key in ipairs(KEYS) do
  if redis.call('INCR', key) == 1 then redis.call('EXPIRE', key, ARGV[2 * i]) end
end
return {0, 0}
"""


def hit(redis: Redis, limits: Sequence[tuple[Limit, str]]) -> Blocked | None:
    """Count one request against each (limit, who), or say which limit refuses it."""
    keys = [f"rate:{limit.name}:{who}" for limit, who in limits]
    args = [value for limit, _ in limits for value in (limit.count, limit.seconds)]
    index, retry_after = redis.register_script(_HIT)(keys=keys, args=args)
    if index == 0:
        return None
    return Blocked(limits[index - 1][0], retry_after)
