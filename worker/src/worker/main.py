"""Worker entrypoint.

Placeholder until build step 3 picks a queue library: it only stays alive so the
container runs in Compose, and exits cleanly on SIGTERM.
"""

import logging
import signal
import threading

from core.settings import get_settings

log = logging.getLogger("worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    settings = get_settings()
    log.info("worker started (redis=%s); no jobs yet", settings.redis_url)
    while not stop.wait(timeout=60):
        log.info("worker idle")
    log.info("worker stopping")


if __name__ == "__main__":
    main()
