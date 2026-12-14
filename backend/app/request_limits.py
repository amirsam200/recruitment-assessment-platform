from __future__ import annotations

import tempfile

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


# Recording chunks are limited to 20 MiB and image uploads to 5 MiB.
# Leave room for multipart boundaries and part headers.
MAX_REQUEST_BODY_BYTES = 22 * 1024 * 1024
# Keep only a small prefix of each in-flight upload in RAM. Larger bodies
# spill to the operating system's temporary directory.
REQUEST_BODY_SPOOL_MEMORY_BYTES = 1024 * 1024
REPLAY_CHUNK_BYTES = 64 * 1024
_BODY_METHODS = {"POST", "PUT", "PATCH"}


class RequestBodyLimitMiddleware:
    """Bound request size while spooling the body instead of retaining it in RAM."""

    def __init__(
        self,
        app: ASGIApp,
        max_body_size: int = MAX_REQUEST_BODY_BYTES,
        spool_memory_size: int = REQUEST_BODY_SPOOL_MEMORY_BYTES,
    ) -> None:
        self.app = app
        self.max_body_size = max_body_size
        self.spool_memory_size = spool_memory_size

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

        # Do not trust Content-Length: streamed requests may omit it. Read no
        # more than the configured cap and spill large bodies to a temp file.
        # FastAPI/Starlette is invoked only after the complete body is bounded.
        with tempfile.SpooledTemporaryFile(
            max_size=self.spool_memory_size,
            mode="w+b",
        ) as body_file:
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
                if chunk:
                    body_file.write(chunk)
                    body_size += len(chunk)
                if not message.get("more_body", False):
                    break

            body_file.seek(0)
            body_finished = False

            async def replay_receive() -> Message:
                nonlocal body_finished
                if not body_finished:
                    chunk = body_file.read(REPLAY_CHUNK_BYTES)
                    if len(chunk) < REPLAY_CHUNK_BYTES:
                        body_finished = True
                    return {
                        "type": "http.request",
                        "body": chunk,
                        "more_body": not body_finished,
                    }
                return await receive()

            await self.app(scope, replay_receive, send)
