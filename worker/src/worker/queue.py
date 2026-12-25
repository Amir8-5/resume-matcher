"""The RQ worker for the resume queue."""

from redis import Redis
from redis.client import Pipeline
from rq import SimpleWorker, worker_registration

from core.resumes import WORKER_TTL, resume_queue


class ResumeWorker(SimpleWorker):
    """Runs jobs in-process, and stays on RQ's list of workers across a Redis restart.

    RQ adds a worker to that list only when it starts. Redis is memory-only here, so a
    restart empties the list while the worker reconnects and carries on, and the
    readiness check (core.resumes.has_live_worker) would report it missing for good.
    """

    def heartbeat(self, timeout: int | None = None, pipeline: Pipeline | None = None) -> None:
        super().heartbeat(timeout, pipeline)
        worker_registration.register(self, pipeline)


def make_worker(redis: Redis) -> ResumeWorker:
    return ResumeWorker([resume_queue(redis)], connection=redis, worker_ttl=WORKER_TTL)
