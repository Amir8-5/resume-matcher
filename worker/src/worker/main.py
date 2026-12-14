"""Worker entrypoint.

    worker                                   # long-running process (the Compose service)
    worker ingest-greenhouse                 # fetch every seeded board once, then exit
    worker ingest-greenhouse --token faire   # just these boards
    worker ingest-greenhouse --force         # ignore stored ETags (re-process everything)
    worker ingest-greenhouse --token faire --from-file board.json   # no network
    worker embed-jobs                        # split + embed open Canadian jobs that changed
    worker embed-jobs --force --limit 50     # rebuild (the first 50) regardless of hash

The long-running process is a placeholder until build step 3 picks a queue library: it
only stays alive so the container runs in Compose, and exits cleanly on SIGTERM.
"""

import argparse
import logging
import signal
import sys
import threading
from pathlib import Path

from core.db import session_scope
from core.settings import get_settings
from worker.greenhouse.client import GreenhouseClient
from worker.greenhouse.ingest import ingest_boards, ingest_file
from worker.greenhouse.seeds import DEFAULT_SEED_PATH, Board, load_boards
from worker.requirements.embed import embed_jobs

log = logging.getLogger("worker")


def run_forever() -> None:
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    settings = get_settings()
    log.info("worker started (redis=%s); no jobs yet", settings.redis_url)
    while not stop.wait(timeout=60):
        log.info("worker idle")
    log.info("worker stopping")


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
        "%d non-English skipped",
        stats.embedded,
        stats.chunks,
        stats.no_requirements,
        stats.cleared,
        stats.skipped_language,
    )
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
    return parser


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    args = build_parser().parse_args(argv)
    if args.cmd == "ingest-greenhouse":
        sys.exit(ingest_greenhouse(args))
    if args.cmd == "embed-jobs":
        sys.exit(embed_jobs_cmd(args))
    run_forever()


if __name__ == "__main__":
    main()
