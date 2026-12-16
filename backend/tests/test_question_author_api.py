"""Spec 11 AC10: feature flag behaviour and request validation of the new routes (no database)."""

import os
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.config import get_settings
from app.db import get_db
from app.dependencies import get_current_hr
from app.main import app

ORIGIN = {"Origin": "http://localhost:3000"}
SID = "00000000-0000-4000-8000-0000000000aa"
NEW_ROUTES = [
    ("post", "/api/v1/hr/knowledge/documents", {"title": "t", "text": "x"}),
    ("get", "/api/v1/hr/knowledge/documents", None),
    ("delete", f"/api/v1/hr/knowledge/documents/{SID}", None),
    ("post", "/api/v1/hr/question-author/suggest", {"brief": "روال انبار", "difficulty": "MEDIUM", "count": 1}),
    ("get", "/api/v1/hr/question-author/suggestions?status=PENDING", None),
    ("post", f"/api/v1/hr/question-author/suggestions/{SID}/accept", {"score": 1}),
    ("post", f"/api/v1/hr/question-author/suggestions/{SID}/reject", None),
]


class NoDB:
    """Any database use fails the test: these requests must be answered before touching the DB."""

    def __getattr__(self, name):
        raise AssertionError(f"unexpected database access: {name}")


@pytest.fixture
def hr_user():
    user = SimpleNamespace(id=uuid4(), organization_id=uuid4(), is_active=True)
    app.dependency_overrides[get_current_hr] = lambda: user

    async def no_db():
        yield NoDB()

    app.dependency_overrides[get_db] = no_db
    return user


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_QUESTION_AGENT_ENABLED", True)


def _call(client, method, path, body):
    kwargs = {"headers": ORIGIN}
    if body is not None:
        kwargs["json"] = body
    return getattr(client, method)(path, **kwargs)


@pytest.fixture
def flag_off(monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_QUESTION_AGENT_ENABLED", False)


def test_flag_is_off_by_default():
    if os.getenv("AI_QUESTION_AGENT_ENABLED") is not None:
        pytest.skip("AI_QUESTION_AGENT_ENABLED is set in this environment")
    assert get_settings().AI_QUESTION_AGENT_ENABLED is False


@pytest.mark.parametrize("method, path, body", NEW_ROUTES)
def test_flag_off_every_new_route_is_404_feature_disabled_even_unauthenticated(client, flag_off, method, path, body):
    response = _call(client, method, path, body)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "FEATURE_DISABLED"


@pytest.mark.parametrize("method, path, body", NEW_ROUTES)
def test_flag_off_every_new_route_is_404_for_hr_too(client, hr_user, flag_off, method, path, body):
    response = _call(client, method, path, body)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "FEATURE_DISABLED"


def test_features_reports_the_flag(client, hr_user, flag_off, monkeypatch):
    assert client.get("/api/v1/hr/features").json() == {"question_agent": False}
    monkeypatch.setattr(get_settings(), "AI_QUESTION_AGENT_ENABLED", True)
    assert client.get("/api/v1/hr/features").json() == {"question_agent": True}


def test_features_requires_hr_authentication(client):
    assert client.get("/api/v1/hr/features").status_code == 401


@pytest.mark.parametrize("method, path, body", NEW_ROUTES)
def test_flag_on_routes_require_hr_authentication(client, flag_on, method, path, body):
    assert _call(client, method, path, body).status_code == 401


@pytest.mark.parametrize("filename, content, code", [
    ("guide.pdf", b"%PDF-1.4", "KNOWLEDGE_FILE_TYPE"),
    ("guide.docx", b"PK", "KNOWLEDGE_FILE_TYPE"),
    ("guide.txt", "متن".encode("utf-16"), "KNOWLEDGE_FILE_ENCODING"),
    ("guide.md", b"a" * (200 * 1024 + 1), "KNOWLEDGE_FILE_TOO_LARGE"),
])
def test_upload_rejects_other_types_sizes_and_encodings_with_422(client, hr_user, flag_on, filename, content, code):
    response = client.post(
        "/api/v1/hr/knowledge/documents", headers=ORIGIN, files={"file": (filename, content, "application/octet-stream")}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize("body", [{"title": "t"}, {"title": " ", "text": "متن"}, {"title": "t", "text": "   "}])
def test_json_document_requires_title_and_text(client, hr_user, flag_on, body):
    response = client.post("/api/v1/hr/knowledge/documents", headers=ORIGIN, json=body)
    assert response.status_code == 422


@pytest.mark.parametrize("body", [
    {"brief": "کوتاه"[:3], "difficulty": "MEDIUM", "count": 1},
    {"brief": "روال انبار", "difficulty": "MEDIUM", "count": 6},
    {"brief": "روال انبار", "difficulty": "MEDIUM", "count": 0},
    {"brief": "روال انبار", "difficulty": "IMPOSSIBLE", "count": 1},
    {"brief": "x" * 501, "difficulty": "MEDIUM", "count": 1},
])
def test_suggest_request_is_validated(client, hr_user, flag_on, body):
    assert client.post("/api/v1/hr/question-author/suggest", headers=ORIGIN, json=body).status_code == 422


def test_accept_requires_a_positive_score(client, hr_user, flag_on):
    path = f"/api/v1/hr/question-author/suggestions/{SID}/accept"
    assert client.post(path, headers=ORIGIN, json={}).status_code == 422
    assert client.post(path, headers=ORIGIN, json={"score": 0}).status_code == 422
