import asyncio
import json

from app.request_limits import REPLAY_CHUNK_BYTES, RequestBodyLimitMiddleware


def make_scope(method="POST", headers=None):
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": "/upload",
        "raw_path": b"/upload",
        "query_string": b"",
        "headers": headers or [],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }


def test_content_length_rejects_before_reading_request_body():
    async def scenario():
        receive_called = False
        sent = []

        async def receive():
            nonlocal receive_called
            receive_called = True
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        async def app(scope, receive, send):
            raise AssertionError("Downstream app must not be called")

        middleware = RequestBodyLimitMiddleware(app, max_body_size=4)
        await middleware(
            make_scope(headers=[(b"content-length", b"5")]),
            receive,
            send,
        )

        assert not receive_called
        assert sent[0]["status"] == 413
        payload = json.loads(sent[1]["body"])
        assert payload["error"]["code"] == "REQUEST_BODY_TOO_LARGE"

    asyncio.run(scenario())


def test_streamed_body_without_content_length_is_rejected_at_limit():
    async def scenario():
        chunks = iter(
            [
                {"type": "http.request", "body": b"123", "more_body": True},
                {"type": "http.request", "body": b"45", "more_body": False},
            ]
        )
        sent = []
        downstream_called = False

        async def receive():
            return next(chunks)

        async def send(message):
            sent.append(message)

        async def app(scope, receive, send):
            nonlocal downstream_called
            downstream_called = True

        middleware = RequestBodyLimitMiddleware(app, max_body_size=4)
        await middleware(make_scope(), receive, send)

        assert not downstream_called
        assert sent[0]["status"] == 413
        payload = json.loads(sent[1]["body"])
        assert payload["error"]["code"] == "REQUEST_BODY_TOO_LARGE"

    asyncio.run(scenario())


def test_body_within_limit_is_replayed_in_bounded_chunks():
    async def scenario():
        original = b"0123456789" * 10000
        incoming = iter(
            [
                {"type": "http.request", "body": original[:17000], "more_body": True},
                {"type": "http.request", "body": original[17000:], "more_body": False},
            ]
        )
        received = []
        sent = []

        async def receive():
            return next(incoming)

        async def send(message):
            sent.append(message)

        async def app(scope, receive, send):
            while True:
                message = await receive()
                received.append(message)
                if not message.get("more_body", False):
                    break
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        middleware = RequestBodyLimitMiddleware(app, max_body_size=len(original))
        await middleware(make_scope(), receive, send)

        assert b"".join(message["body"] for message in received) == original
        assert all(len(message["body"]) <= REPLAY_CHUNK_BYTES for message in received)
        assert received[-1]["more_body"] is False
        assert sent[0]["status"] == 200

    asyncio.run(scenario())


def test_large_body_spills_to_temporary_file(monkeypatch):
    import app.request_limits as request_limits

    async def scenario():
        original = b"x" * (2 * 1024 * 1024)
        incoming = iter(
            [
                {"type": "http.request", "body": original[:512 * 1024], "more_body": True},
                {"type": "http.request", "body": original[512 * 1024:], "more_body": False},
            ]
        )
        sent = []
        received_size = 0
        created_files = []
        real_factory = request_limits.tempfile.SpooledTemporaryFile

        def tracked_factory(*args, **kwargs):
            spool = real_factory(*args, **kwargs)
            created_files.append(spool)
            return spool

        monkeypatch.setattr(request_limits.tempfile, "SpooledTemporaryFile", tracked_factory)

        async def receive():
            return next(incoming)

        async def send(message):
            sent.append(message)

        async def app(scope, receive, send):
            nonlocal received_size
            while True:
                message = await receive()
                received_size += len(message.get("body", b""))
                if not message.get("more_body", False):
                    break
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        middleware = RequestBodyLimitMiddleware(
            app,
            max_body_size=len(original),
            spool_memory_size=64 * 1024,
        )
        await middleware(make_scope(), receive, send)

        assert received_size == len(original)
        assert len(created_files) == 1
        assert created_files[0]._rolled is True
        assert sent[0]["status"] == 200
        assert created_files[0].closed

    asyncio.run(scenario())


def test_cors_and_csrf_run_before_request_body_buffering():
    from app.main import app

    middleware_names = [middleware.cls.__name__ for middleware in app.user_middleware]
    assert middleware_names.index("CORSMiddleware") < middleware_names.index("BaseHTTPMiddleware")
    assert middleware_names.index("BaseHTTPMiddleware") < middleware_names.index("RequestBodyLimitMiddleware")
