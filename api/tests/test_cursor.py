import base64
import json
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException

from api.cursor import Cursor, decode_cursor, encode_cursor, parse_cursor


def _token(data: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()


@pytest.mark.parametrize(
    "cursor",
    [
        Cursor(posted_at=datetime(2026, 11, 20, 14, 3, 7, 123456, tzinfo=UTC), id=812),
        Cursor(posted_at=None, id=5),
    ],
)
def test_round_trip(cursor: Cursor) -> None:
    assert decode_cursor(encode_cursor(cursor)) == cursor


@pytest.mark.parametrize(
    "token",
    [
        "hello",  # not base64 JSON
        _token([1, 2]),  # not an object
        _token({"i": 5}),  # missing key
        _token({"p": None, "i": "drop table"}),
        _token({"p": None, "i": True}),
        _token({"p": None, "i": 0}),
        _token({"p": "yesterday", "i": 5}),
        _token({"p": "2026-11-20T14:03:07", "i": 5}),  # no UTC offset
    ],
)
def test_rejects_tampered(token: str) -> None:
    with pytest.raises(ValueError):
        decode_cursor(token)


def test_parse_cursor_turns_garbage_into_400() -> None:
    assert parse_cursor(None) is None
    with pytest.raises(HTTPException) as exc:
        parse_cursor("hello")
    assert exc.value.status_code == 400
    assert exc.value.detail == "Invalid cursor"
