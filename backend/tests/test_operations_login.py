import asyncio
from uuid import uuid4

from fastapi import Response
from starlette.requests import Request

from app.api.routes import ops as ops_routes
from app.models import SystemAdmin
from app.schemas import OperationsLoginRequest
from app.security import hash_password


class FakeDatabase:
    def __init__(self, user):
        self.user = user

    async def scalar(self, statement):
        return self.user


def test_operations_login_sets_only_the_operations_session_cookie(monkeypatch):
    user = SystemAdmin(
        id=uuid4(),
        username="ops-root",
        password_hash=hash_password("a-strong-operations-password"),
        name="Operations Admin",
        role="OPS_ADMIN",
        is_active=True,
    )
    monkeypatch.setattr(ops_routes, "login_retry_after", lambda *_: 0)
    monkeypatch.setattr(ops_routes, "clear_login_failures", lambda *_: None)

    request = Request({
        "type": "http",
        "method": "POST",
        "path": "/api/v1/ops/auth/login",
        "headers": [],
        "client": ("127.0.0.1", 12345),
    })
    response = Response()

    result = asyncio.run(
        ops_routes.operations_login(
            OperationsLoginRequest(
                username="ops-root",
                password="a-strong-operations-password",
            ),
            request,
            response,
            FakeDatabase(user),
        )
    )

    cookie = response.headers["set-cookie"]
    assert result.user.id == user.id
    assert "okala_ops_session=" in cookie
    assert "HttpOnly" in cookie
    assert "okala_hr_session" not in cookie
