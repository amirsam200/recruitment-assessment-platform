import os

# Must run before app is imported: Settings reads env vars at class definition.
# Existing process environment variables take precedence; .env only fills missing values.
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:1/test_unused")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
def client():
    # Do not enter TestClient as a context manager: the lifespan would connect to a real DB.
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()
