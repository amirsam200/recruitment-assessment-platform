import logging
import secrets

from fastapi.responses import JSONResponse
from fastapi.routing import iter_route_contexts
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .logging_setup import ERROR_LOGGER_NAME

logger = logging.getLogger(ERROR_LOGGER_NAME)


def route_template(scope: Scope) -> str:
    """Return the route template, never the raw path that may contain a link token."""
    route = scope.get("route")
    if route is None:
        return "<unmatched>"
    app = scope.get("app")
    if app is not None:
        for context in iter_route_contexts(app.routes):
            if context.original_route is route:
                return context.path_format or "<unknown>"
    return getattr(route, "path_format", None) or "<unknown>"


class UnhandledErrorMiddleware:
    """Log unexpected errors with an error_id and return a generic 500."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            error_id = secrets.token_hex(4)
            logger.error(
                "Unhandled error error_id=%s method=%s route=%s type=%s",
                error_id,
                scope["method"],
                route_template(scope),
                type(exc).__name__,
                exc_info=exc,
                extra={
                    "error_id": error_id,
                    "method": scope["method"],
                    "route_template": route_template(scope),
                    "exception_type": type(exc).__name__,
                },
            )
            if response_started:
                raise
            response = JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "Internal server error.",
                        "error_id": error_id,
                    }
                },
            )
            await response(scope, receive, send)
