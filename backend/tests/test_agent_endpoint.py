from types import SimpleNamespace
from uuid import UUID

import pytest

from app.config import get_settings
from app.db import get_db
from app.dependencies import get_current_hr
from app.main import app
from app.models import DEFAULT_ORGANIZATION_ID, Exam

EXAM_ID = UUID("00000000-0000-0000-0000-000000000008")
URL = "/api/v1/hr/agent/investigate"
HEADERS = {"Origin": "http://localhost:3000"}
BODY = {"exam_id": str(EXAM_ID), "question": "کدام تلاش‌ها هنوز تصمیم ندارند؟"}


@pytest.fixture(autouse=True)
def _rules_engine(monkeypatch):
    # The local .env may enable a provider; these tests must never reach the network.
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "rules")


class _EmptyResult:
    def scalars(self):
        return self

    def all(self):
        return []


class _Session:
    """Owner check returns `exam`; the snapshot sees no attempts."""

    def __init__(self, exam):
        self.exam = exam
        self.writes = 0

    async def scalar(self, statement):
        return self.exam if "FROM exams" in str(statement) else None

    async def execute(self, statement):
        return _EmptyResult()

    def add(self, *_):
        self.writes += 1

    async def commit(self):
        self.writes += 1


def _override(session):
    async def _db():
        yield session
    app.dependency_overrides[get_db] = _db


def test_investigate_without_session_returns_401(client):  # AC7
    _override(_Session(None))
    response = client.post(URL, json=BODY, headers=HEADERS)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_investigate_for_non_owner_returns_404(client):  # AC7
    _override(_Session(None))
    app.dependency_overrides[get_current_hr] = lambda: SimpleNamespace(id=UUID(int=9), organization_id=DEFAULT_ORGANIZATION_ID)
    response = client.post(URL, json=BODY, headers=HEADERS)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "EXAM_NOT_FOUND"


def test_investigate_for_owner_returns_rules_trace_without_writes(client):  # AC5 via API
    session = _Session(Exam(id=EXAM_ID))
    _override(session)
    app.dependency_overrides[get_current_hr] = lambda: SimpleNamespace(id=UUID(int=7), organization_id=DEFAULT_ORGANIZATION_ID)
    response = client.post(URL, json=BODY, headers=HEADERS)
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"planner", "model", "fallback_reason", "usage_run_id", "goal", "supported", "steps", "answer_fa", "evidence", "disclaimer_fa"}
    assert data["planner"] == "rules"
    assert data["model"] is None and data["fallback_reason"] is None and data["usage_run_id"] is None
    assert data["goal"] == "PENDING_DECISIONS"
    assert data["supported"] is True
    assert [s["kind"] for s in data["steps"]] == ["plan", "act", "observe", "finish"]
    assert data["disclaimer_fa"]
    assert session.writes == 0


def test_investigate_rejects_question_over_500_characters(client):
    _override(_Session(Exam(id=EXAM_ID)))
    app.dependency_overrides[get_current_hr] = lambda: SimpleNamespace(id=UUID(int=7))
    response = client.post(URL, json={**BODY, "question": "x" * 501}, headers=HEADERS)
    assert response.status_code == 422
