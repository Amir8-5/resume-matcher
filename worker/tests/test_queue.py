from core.resumes import has_live_worker
from worker.queue import make_worker


def test_worker_is_listed_while_it_runs(redis_conn):
    worker = make_worker(redis_conn)
    assert not has_live_worker(redis_conn)
    worker.register_birth()
    assert has_live_worker(redis_conn)
    worker.register_death()
    assert not has_live_worker(redis_conn)


def test_worker_is_listed_again_after_redis_loses_everything(redis_conn):
    worker = make_worker(redis_conn)
    worker.register_birth()
    redis_conn.flushdb()  # what a restart does to a memory-only Redis
    assert not has_live_worker(redis_conn)

    worker.heartbeat()

    assert has_live_worker(redis_conn)
