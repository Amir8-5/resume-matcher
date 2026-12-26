"""Refuse large request bodies before anything parses them.

FastAPI reads and parses a whole JSON body before validation or rate limits run, so
without this any visitor could make the api hold as much memory as they cared to send.
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api.errors import ApiError, api_error_handler

# 80 bullets of 500 characters plus entry labels, escaped as \uXXXX, is under 700 KB.
MAX_JSON_BYTES = 1024 * 1024


class BodyLimitMiddleware:
    """Reads the body (up to the limit) and hands it on; past the limit, answers 413.

    `skip` is the upload path, which has its own limit and error messages.
    """

    def __init__(self, app: ASGIApp, skip: str, limit: int = MAX_JSON_BYTES) -> None:
        self.app = app
        self.skip = skip
        self.limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] in ("GET", "HEAD", "OPTIONS")
            or scope["path"] == self.skip
        ):
            await self.app(scope, receive, send)
            return

        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] != "http.request":
                return  # the client went away
            body += message.get("body", b"")
            if len(body) > self.limit:
                error = ApiError(413, "too_large", "That request is too large.")
                response = await api_error_handler(None, error)  # type: ignore[arg-type]
                await response(scope, receive, send)
                return
            more = message.get("more_body", False)

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)
