"""`export-openapi` command: write the API's OpenAPI spec to a file for the web client.

export-openapi                # write web/openapi.json (run from the repo root)
export-openapi --check        # exit 1 if web/openapi.json is out of date (CI)
export-openapi --out spec.json

After changing a route or schema, run it and then `pnpm gen:api` in web/ to regenerate
the TypeScript types.
"""

import argparse
import json
import sys
from pathlib import Path

from api.main import app

DEFAULT_OUT = Path("web/openapi.json")


def render_spec() -> str:
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="export-openapi", description=__doc__.split("\n")[0])
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help=f"output path (default: {DEFAULT_OUT})"
    )
    parser.add_argument(
        "--check", action="store_true", help="don't write; exit 1 if the file is out of date"
    )
    args = parser.parse_args(argv)

    spec = render_spec()
    if args.check:
        # read_text() turns CRLF into LF, so a Windows checkout compares equal.
        current = args.out.read_text(encoding="utf-8") if args.out.exists() else None
        if current != spec:
            print(
                f"{args.out} is out of date: run `uv run export-openapi`, "
                "then `pnpm gen:api` in web/",
                file=sys.stderr,
            )
            sys.exit(1)
        print(f"{args.out} is up to date")
        return

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(spec, encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")
