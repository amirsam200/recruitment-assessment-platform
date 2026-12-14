def test_operations_api_does_not_accept_hr_session_cookie(client):
    response = client.get(
        "/api/v1/ops/organizations",
        cookies={"okala_hr_session": "not-a-valid-operations-session"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "OPS_AUTH_REQUIRED"


def test_hr_api_does_not_accept_operations_session_cookie(client):
    response = client.get(
        "/api/v1/auth/me",
        cookies={"okala_ops_session": "not-a-valid-hr-session"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_technical_support_cannot_access_operations_management(client):
    from uuid import uuid4

    from app.dependencies import get_current_ops_user
    from app.main import app
    from app.models import SystemAdmin

    support_user = SystemAdmin(
        id=uuid4(),
        username="support-reader",
        password_hash="not-used",
        name="Support Reader",
        role="TECH_SUPPORT",
        is_active=True,
    )
    app.dependency_overrides[get_current_ops_user] = lambda: support_user
    try:
        response = client.get("/api/v1/ops/organizations")
    finally:
        app.dependency_overrides.pop(get_current_ops_user, None)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "OPS_FORBIDDEN"


def test_operations_admin_cannot_read_support_diagnostics(client):
    from uuid import uuid4

    from app.dependencies import get_current_ops_user
    from app.main import app
    from app.models import SystemAdmin

    admin_user = SystemAdmin(
        id=uuid4(),
        username="ops-admin",
        password_hash="not-used",
        name="Operations Admin",
        role="OPS_ADMIN",
        is_active=True,
    )
    app.dependency_overrides[get_current_ops_user] = lambda: admin_user
    try:
        response = client.get("/api/v1/ops/support/events")
    finally:
        app.dependency_overrides.pop(get_current_ops_user, None)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "SUPPORT_FORBIDDEN"


def test_technical_support_can_read_content_blind_operational_events(client):
    from uuid import uuid4

    from app.dependencies import get_current_ops_user
    from app.main import app
    from app.models import SystemAdmin

    support_user = SystemAdmin(
        id=uuid4(),
        username="support-reader",
        password_hash="not-used",
        name="Support Reader",
        role="TECH_SUPPORT",
        is_active=True,
    )
    app.dependency_overrides[get_current_ops_user] = lambda: support_user
    try:
        response = client.get("/api/v1/ops/support/events?limit=10")
    finally:
        app.dependency_overrides.pop(get_current_ops_user, None)

    assert response.status_code == 200
    assert isinstance(response.json(), list)
    for event in response.json():
        assert set(event) == {"error_id", "occurred_at", "method", "route", "exception_type"}


def test_technical_support_health_response_does_not_expose_storage_paths(client):
    from app.db import get_db
    from app.dependencies import get_current_ops_user
    from app.main import app
    from app.models import SystemAdmin
    from uuid import uuid4

    class FakeDB:
        async def execute(self, statement):
            return 1

    async def override_db():
        yield FakeDB()

    support_user = SystemAdmin(
        id=uuid4(),
        username="support-reader",
        password_hash="not-used",
        name="Support Reader",
        role="TECH_SUPPORT",
        is_active=True,
    )
    app.dependency_overrides[get_current_ops_user] = lambda: support_user
    app.dependency_overrides[get_db] = override_db
    try:
        response = client.get("/api/v1/ops/support/health")
    finally:
        app.dependency_overrides.pop(get_current_ops_user, None)
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    payload = response.json()
    assert payload["application"] == "healthy"
    assert payload["database"] == "healthy"
    assert "RECORDINGS_DIR" not in repr(payload)
    assert "IMAGE_UPLOAD_DIR" not in repr(payload)
