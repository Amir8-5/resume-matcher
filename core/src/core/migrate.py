"""`migrate` command: thin wrapper around Alembic so no alembic.ini is needed.

migrate                      # upgrade to head (what the Compose migrate service runs)
migrate downgrade -1
migrate revision -m "add x"  # autogenerate from core.models (needs a migrated DB)
migrate current
"""

import argparse
import logging

from alembic import command
from alembic.config import Config

from core.settings import get_settings


def alembic_config(database_url: str | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", "core:migrations")
    cfg.set_main_option("sqlalchemy.url", database_url or get_settings().database_url)
    return cfg


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="migrate", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd")
    up = sub.add_parser("upgrade", help="upgrade to a revision (default: head)")
    up.add_argument("revision", nargs="?", default="head")
    down = sub.add_parser("downgrade", help="downgrade to a revision, e.g. -1 or base")
    down.add_argument("revision")
    rev = sub.add_parser("revision", help="autogenerate a new migration")
    rev.add_argument("-m", "--message", required=True)
    sub.add_parser("current", help="show the current revision")
    args = parser.parse_args(argv)

    # No alembic.ini means no logging config; show Alembic's "Running upgrade ..." lines.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("alembic").setLevel(logging.INFO)

    cfg = alembic_config()
    match args.cmd:
        case None | "upgrade":
            command.upgrade(cfg, getattr(args, "revision", "head"))
        case "downgrade":
            command.downgrade(cfg, args.revision)
        case "revision":
            command.revision(cfg, message=args.message, autogenerate=True)
        case "current":
            command.current(cfg, verbose=True)


if __name__ == "__main__":
    main()
