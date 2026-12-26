"""Opaque keyset cursor for GET /jobs: base64url-encoded JSON of the last row's sort key.

The list is ordered by (posted_at DESC NULLS LAST, id DESC), so the cursor carries both
values; posted_at may be None for undated postings.
"""

import base64
import binascii
import json
from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException

from api.schemas import MAX_BIGINT


@dataclass(frozen=True)
class Cursor:
    posted_at: datetime | None
    id: int


def encode_cursor(cursor: Cursor) -> str:
    # isoformat keeps microseconds and the UTC offset, so the next query's
    # `posted_at = :p` comparison matches the row exactly.
    p = cursor.posted_at.isoformat() if cursor.posted_at is not None else None
    raw = json.dumps({"p": p, "i": cursor.id}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(token: str) -> Cursor:
    """Raise ValueError for anything that isn't a cursor we made."""
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        data = json.loads(raw)
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("not a cursor") from exc
    if not isinstance(data, dict) or set(data) != {"p", "i"}:
        raise ValueError("wrong keys")
    i, p = data["i"], data["p"]
    # bool is a subclass of int in Python, so reject it explicitly.
    if not isinstance(i, int) or isinstance(i, bool) or not 1 <= i <= MAX_BIGINT:
        raise ValueError("bad id")
    if p is None:
        return Cursor(posted_at=None, id=i)
    if not isinstance(p, str):
        raise ValueError("bad posted_at")
    posted_at = datetime.fromisoformat(p)  # raises ValueError on garbage
    if posted_at.tzinfo is None:
        raise ValueError("posted_at must carry a UTC offset")
    return Cursor(posted_at=posted_at, id=i)


def parse_cursor(cursor: str | None = None) -> Cursor | None:
    """FastAPI dependency: the ?cursor= query parameter, decoded, or a 400."""
    if cursor is None:
        return None
    try:
        return decode_cursor(cursor)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid cursor") from None
