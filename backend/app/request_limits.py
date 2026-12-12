from __future__ import annotations

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


# Recording chunks are limited to 20 MiB and image uploads to 5 MiB.
# Leave room for multipart boundaries and part headers.
MAX_REQUEST_BODY_BYTES = 22 * 1024 * 1024
_BODY_METHODS = {"POST", "PUT", "PATCH"}


class RequestBodyLimitMiddleware:
    """Reject oversized request bodies before multipart parsing can spool them."""

    def __init__(self, app: ASGIApp, max_body_size: int = MAX_REQUEST_BODY_BYTES) -> None:
        self.app = app
        self.max_body_size = max_body_size

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": "REQUEST_BODY_TOO_LARGE",
                    "message": "The request body exceeds the allowed size.",
                }
            },
        )
        await response(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"].upper() not in _BODY_METHODS:
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        content_length = headers.get(b"content-length")
        if content_length:
            try:
                declared_length = int(content_length)
            except ValueError:
                declared_length = None
            if declared_length is not None and declared_length > self.max_body_size:
                await self._reject(scope, receive, send)
                return

        # Do not trust Content-Length: HTTP/2 and streamed requests may omit it.
        # Retain at most the configured cap and reject before invoking FastAPI,
        # so Starlette's multipart parser cannot spool an oversized upload first.
        body_chunks: list[bytes] = []
        body_size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue

            chunk = message.get("body", b"")
            if body_size + len(chunk) > self.max_body_size:
                await self._reject(scope, receive, send)
                return
            body_chunks.append(chunk)
            body_size += len(chunk)
            if not message.get("more_body", False):
                break

        replay_index = 0

        async def replay_receive() -> Message:
            nonlocal replay_index
            if replay_index < len(body_chunks):
                chunk = body_chunks[replay_index]
                replay_index += 1
                return {
                    "type": "http.request",
                    "body": chunk,
                    "more_body": replay_index < len(body_chunks),
                }
            if replay_index == 0:
                replay_index = 1
                return {"type": "http.request", "body": b"", "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)
