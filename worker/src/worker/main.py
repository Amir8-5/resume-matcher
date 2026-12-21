"""Worker entrypoint.

    worker                                   # long-running RQ worker (the Compose service)
    worker --burst                           # run queued resume jobs, then exit
    worker ingest-greenhouse                 # fetch every seeded board once, then exit
    worker ingest-greenhouse --token faire   # just these boards
    worker ingest-greenhouse --force         # ignore stored ETags (re-process everything)
    worker ingest-greenhouse --token faire --from-file board.json   # no network
    worker embed-jobs                        # split + embed changed jobs, refresh all levels
    worker embed-jobs --force --limit 50     # rebuild (the first 50) regardless of hash
    worker build-centering                   # rebuild core's centering.json (from the repo root)

The long-running process is an RQ worker on the `resumes` queue (parse uploads, re-embed
edits). It runs jobs in-process (SimpleWorker: no fork, so the model loads once and torch
never forks) and stops after the current job on SIGTERM.
"""

import argparse
import logging
import sys
from pathlib import Path

from rq import SimpleWorker

from core.db import session_scope
from core.resumes import redis_client, resume_queue
from worker.coverage.centering import DEFAULT_PATH as CENTERING_PATH
from worker.coverage.centering import build_centering
from worker.greenhouse.client import GreenhouseClient
from worker.greenhouse.ingest import ingest_boards, ingest_file
from worker.greenhouse.seeds import DEFAULT_SEED_PATH, Board, load_boards
from worker.requirements.embed import embed_jobs

log = logging.getLogger("worker")


def run_forever(burst: bool = False) -> None:
    from worker.resumes.jobs import get_embedder

    # Load the model before taking jobs, so the first upload doesn't pay for it.
    get_embedder().embed_queries(["warm up"])
    conn = redis_client()
    worker = SimpleWorker([resume_queue(conn)], connection=conn)
    log.info("worker started on queue %s", worker.queue_names())
    worker.work(burst=burst, logging_level="INFO")


def ingest_greenhouse(args: argparse.Namespace) -> int:
    boards = load_boards(args.seeds)
    if args.token:
        known = {b.token: b for b in boards}
        boards = [known.get(t, Board(token=t, name=t)) for t in args.token]

    if args.from_file:
        if len(boards) != 1:
            log.error("--from-file needs exactly one --token")
            return 2
        stats = ingest_file(boards[0], args.from_file, session_scope)
        log.info(
            "%s from %s: fetched=%d canada=%d inserted=%d updated=%d unchanged=%d closed=%d",
            stats.token,
            args.from_file,
            stats.fetched,
            stats.canada,
            stats.inserted,
            stats.updated,
            stats.unchanged,
            stats.closed,
        )
        return 0

    with GreenhouseClient() as client:
        run = ingest_boards(boards, client, session_scope, force=args.force)
    errors = [b.token for b in run.boards if b.status in ("error", "not_found")]
    log.info(
        "done: %d boards, %d jobs fetched (%d Canadian), %d inserted, %d updated, "
        "%d unchanged, %d closed, %d boards unchanged since last run%s",
        len(run.boards),
        run.total("fetched"),
        run.total("canada"),
        run.total("inserted"),
        run.total("updated"),
        run.total("unchanged"),
        run.total("closed"),
        sum(1 for b in run.boards if b.status == "unchanged"),
        f"; problems: {', '.join(errors)}" if errors else "",
    )
    return 1 if errors else 0


def embed_jobs_cmd(args: argparse.Namespace) -> int:
    from core.embedding import Embedder

    stats = embed_jobs(session_scope, Embedder(), force=args.force, limit=args.limit)
    log.info(
        "done: %d jobs embedded (%d chunks), %d without requirements, %d cleared, "
        "%d non-English skipped, %d levels updated",
        stats.embedded,
        stats.chunks,
        stats.no_requirements,
        stats.cleared,
        stats.skipped_language,
        stats.leveled,
    )
    return 0


def build_centering_cmd(args: argparse.Namespace) -> int:
    from core.embedding import Embedder

    with session_scope() as session:
        count = build_centering(session, Embedder(), args.out)
    log.info("wrote %s from %d distinct requirements", args.out, count)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="worker", description="Resume matcher worker.")
    sub = parser.add_subparsers(dest="cmd")
    gh = sub.add_parser("ingest-greenhouse", help="fetch seeded Greenhouse boards once")
    gh.add_argument(
        "--token",
        action="append",
        help="board token to fetch (repeatable); default: every board in the seed file",
    )
    gh.add_argument(
        "--seeds",
        type=Path,
        default=DEFAULT_SEED_PATH,
        help=f"seed file (default: {DEFAULT_SEED_PATH})",
    )
    gh.add_argument("--force", action="store_true", help="ignore stored ETags")
    gh.add_argument(
        "--from-file",
        type=Path,
        help="load a saved board response instead of calling Greenhouse (needs one --token)",
    )
    em = sub.add_parser("embed-jobs", help="split and embed open Canadian jobs that changed")
    em.add_argument("--force", action="store_true", help="rebuild every eligible job")
    em.add_argument("--limit", type=int, help="process at most this many jobs")
    ce = sub.add_parser("build-centering", help="rebuild the mean vectors used by match scoring")
    ce.add_argument("--out", type=Path, default=CENTERING_PATH, help="file to write")
    parser.add_argument(
        "--burst", action="store_true", help="run queued resume jobs, then exit (no subcommand)"
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    args = build_parser().parse_args(argv)
    if args.cmd == "ingest-greenhouse":
        sys.exit(ingest_greenhouse(args))
    if args.cmd == "embed-jobs":
        sys.exit(embed_jobs_cmd(args))
    if args.cmd == "build-centering":
        sys.exit(build_centering_cmd(args))
    run_forever(burst=args.burst)


if __name__ == "__main__":
    main()
