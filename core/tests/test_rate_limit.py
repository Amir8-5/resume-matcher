from core.rate_limit import Limit, hit

HOURLY = Limit("test-hour", 2, 3600)
DAILY = Limit("test-day", 3, 86400)


def test_blocks_after_the_count_and_says_how_long(redis_conn):
    assert hit(redis_conn, [(HOURLY, "a")]) is None
    assert hit(redis_conn, [(HOURLY, "a")]) is None

    blocked = hit(redis_conn, [(HOURLY, "a")])

    assert blocked is not None
    assert blocked.limit == HOURLY
    assert 3590 <= blocked.retry_after <= 3600


def test_visitors_are_counted_separately(redis_conn):
    for _ in range(3):
        hit(redis_conn, [(HOURLY, "a")])
    assert hit(redis_conn, [(HOURLY, "b")]) is None


def test_window_resets(redis_conn):
    for _ in range(2):
        hit(redis_conn, [(HOURLY, "a")])
    assert hit(redis_conn, [(HOURLY, "a")]) is not None
    # Later hits, allowed or not, must not push the reset back.
    assert redis_conn.expire("rate:test-hour:a", 5)
    blocked = hit(redis_conn, [(HOURLY, "a")])
    assert blocked is not None and blocked.retry_after <= 5
    redis_conn.delete("rate:test-hour:a")  # what expiry does
    assert hit(redis_conn, [(HOURLY, "a")]) is None


def test_a_refused_request_uses_up_no_other_limit(redis_conn):
    for _ in range(2):
        assert hit(redis_conn, [(HOURLY, "a"), (DAILY, "a")]) is None
    for _ in range(5):
        blocked = hit(redis_conn, [(HOURLY, "a"), (DAILY, "a")])
        assert blocked is not None and blocked.limit == HOURLY
    assert redis_conn.get("rate:test-day:a") == b"2"


def test_reports_the_longest_wait(redis_conn):
    short, long = Limit("s", 1, 60), Limit("l", 1, 3600)
    hit(redis_conn, [(short, "a"), (long, "a")])
    blocked = hit(redis_conn, [(short, "a"), (long, "a")])
    assert blocked is not None and blocked.limit == long
