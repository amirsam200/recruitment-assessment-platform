"""Spec 10: content-blind operational activity and AI fields for technical support."""

import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import models
from app.config import get_settings
from app.db import Base, get_db
from app.dependencies import get_current_ops_user
from app.enums import AttemptStatus, EventType, ExamStatus, HRDecisionValue, RecordingStatus, RecordingType
from app.main import app
from app.models import SystemAdmin
from app.security import hash_token
from app.services import support_activity as activity_service

URL = "/api/v1/ops/support/activity"
OPERATIONAL = {
    "CAMERA_INTERRUPTED", "SCREEN_INTERRUPTED", "RECORDING_RESUMED", "NETWORK_OFFLINE",
    "NETWORK_ONLINE", "REENTERED", "CONCURRENT_SESSION_BLOCKED",
}
NOW = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
ATTEMPT_ID = UUID("abcdef12-3456-4789-8abc-def012345678")


def _user(role):
    return SystemAdmin(id=uuid4(), username=f"{role.lower()}-user", password_hash="not-used",
                       name="Ops User", role=role, is_active=True)


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _FakeDB:
    """Answers the four activity queries in order and records their SQL."""

    def __init__(self):
        self.sql: list[str] = []
        self.answers = [
            [(AttemptStatus.SUBMITTED, 3), (AttemptStatus.INTERRUPTED, 1)],
            [(RecordingStatus.INCOMPLETE, 2)],
            [(EventType.NETWORK_OFFLINE, 4), (EventType.CAMERA_INTERRUPTED, 1)],
            [(NOW - timedelta(minutes=5), EventType.NETWORK_OFFLINE, ATTEMPT_ID)],
        ]

    async def execute(self, statement):
        self.sql.append(str(statement.compile()).lower())
        return _Rows(self.answers.pop(0) if self.answers else [])


def _as(client_user, db=None):
    app.dependency_overrides[get_current_ops_user] = lambda: client_user
    if db is not None:
        async def _db():
            yield db
        app.dependency_overrides[get_db] = _db


# AC1
def test_tech_support_gets_activity(client):
    db = _FakeDB()
    _as(_user("TECH_SUPPORT"), db)
    response = client.get(URL)
    assert response.status_code == 200
    data = response.json()
    assert data["window_hours"] == 24
    assert data["attempts_by_status"] == {"IN_PROGRESS": 0, "SUBMITTED": 3, "TIMED_OUT": 0, "INTERRUPTED": 1, "CANCELLED": 0}
    assert data["recordings_by_status"] == {"INCOMPLETE": 2, "INTERRUPTED": 0}
    assert set(data["operational_event_counts"]) == OPERATIONAL
    assert data["operational_event_counts"]["NETWORK_OFFLINE"] == 4
    assert data["recent"] == [{"occurred_at": "2026-12-15T09:55:00Z", "type": "NETWORK_OFFLINE", "attempt_ref": "abcdef12"}]


def test_ops_admin_gets_support_forbidden(client):
    _as(_user("OPS_ADMIN"), _FakeDB())
    response = client.get(URL)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "SUPPORT_FORBIDDEN"


def test_anonymous_and_hr_cookie_get_401(client):
    assert client.get(URL).status_code == 401
    response = client.get(URL, cookies={"okala_hr_session": "not-an-ops-session"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "OPS_AUTH_REQUIRED"


@pytest.mark.parametrize("hours", [0, 169])
def test_hours_out_of_range_rejected(client, hours):
    _as(_user("TECH_SUPPORT"), _FakeDB())
    assert client.get(f"{URL}?hours={hours}").status_code == 422


# AC2 / AC3 (query shape): only counts, types, times and attempt ids are selected
def test_queries_never_touch_people_content_or_metadata():
    db = _FakeDB()
    asyncio.run(activity_service.support_activity(db, 24, now=NOW))
    sql = " ".join(db.sql)
    for forbidden in ("candidates", "candidate_profiles", "exams", "questions", "options", "answers",
                      "hr_decisions", "candidate_links", "metadata", "storage_key", "score", "token"):
        assert forbidden not in sql
    assert "events.type in" in sql
    assert {t.value for t in activity_service.OPERATIONAL_EVENT_TYPES} == OPERATIONAL  # AC3: the filter list


# AC4
def test_health_has_no_secrets_and_reports_rules(client, monkeypatch):
    secrets = {"AI_API_KEY": "sk-dummy-SUPPORT-key-123", "AI_BASE_URL": "https://dummy-ai.internal/v1",
               "SECRET_KEY": "dummy-secret-key-xyz", "DATABASE_URL": "postgresql+asyncpg://u:dummy-db-pw@h/db"}
    for key, value in secrets.items():
        monkeypatch.setattr(get_settings(), key, value)
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "rules")

    class _DB:
        async def execute(self, statement):
            return 1

    _as(_user("TECH_SUPPORT"), _DB())
    response = client.get("/api/v1/ops/support/health")
    assert response.status_code == 200
    data = response.json()
    assert data["ai_engine"] == "rules" and data["ai_provider_configured"] is True and data["ai_model"] is None
    for value in secrets.values():
        assert value not in response.text

    monkeypatch.setattr(get_settings(), "AI_ENGINE", "provider")
    monkeypatch.setattr(get_settings(), "AI_MODEL", "dummy-model")
    data = client.get("/api/v1/ops/support/health").json()
    assert data["ai_engine"] == "provider" and data["ai_provider_configured"] is True and data["ai_model"] == "dummy-model"

    monkeypatch.setattr(get_settings(), "AI_API_KEY", None)
    response = client.get("/api/v1/ops/support/health")
    assert response.json()["ai_provider_configured"] is False
    for value in secrets.values():
        assert value not in response.text


# AC2 / AC3 with real PostgreSQL rows (opt-in, like the other PostgreSQL tests)
PG_URL = os.getenv("TEST_POSTGRES_URL")
SEED = {
    "first": "Shirin", "last": "Seedtestova", "email": "shirin.seed@example.com", "phone": "+989121234567",
    "title": "Seed Exam Title For Support", "question": "Seed question text 42?", "option": "Seed option text",
    "token": "seed-link-token-very-secret", "score": "37.25", "decision": HRDecisionValue.REJECT.value,
    "storage_key": "recordings/seed/secret-path.webm",
}


@pytest.mark.skipif(not PG_URL, reason="Set TEST_POSTGRES_URL to run the PostgreSQL support activity test.")
def test_activity_with_seeded_postgres_is_content_blind():
    async def scenario():
        engine = create_async_engine(PG_URL)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)
            now = datetime.now(timezone.utc)
            async with factory() as db:
                db.add(models.Organization(id=models.DEFAULT_ORGANIZATION_ID, name="Org Seed", slug="default", is_active=True))
                await db.flush()
                hr = models.HRUser(username=f"seed-{uuid4()}", password_hash="x", name="HR Seed")
                db.add(hr)
                await db.flush()
                exam = models.Exam(title=SEED["title"], status=ExamStatus.PUBLISHED, duration_minutes=25,
                                   link_start_at=now - timedelta(days=1), link_end_at=now + timedelta(days=1), created_by=hr.id)
                db.add(exam)
                await db.flush()
                question = models.Question(exam_id=exam.id, text=SEED["question"], score=Decimal("1"))
                db.add(question)
                await db.flush()
                option = models.Option(question_id=question.id, text=SEED["option"], display_order=1)
                db.add(option)
                await db.flush()
                question.correct_option_id = option.id
                profile = models.CandidateProfile(organization_id=exam.organization_id, created_by=hr.id,
                                                  first_name=SEED["first"], last_name=SEED["last"],
                                                  email=SEED["email"], phone=SEED["phone"])
                db.add(profile)
                await db.flush()
                person = models.Candidate(exam_id=exam.id, profile_id=profile.id, first_name=SEED["first"],
                                          last_name=SEED["last"], email=SEED["email"], phone=SEED["phone"])
                db.add(person)
                await db.flush()
                link = models.CandidateLink(exam_id=exam.id, candidate_id=person.id, token_hash=hash_token(SEED["token"]))
                db.add(link)
                await db.flush()
                attempt = models.Attempt(exam_id=exam.id, candidate_id=person.id, link_id=link.id,
                                         status=AttemptStatus.INTERRUPTED, started_at=now - timedelta(hours=2),
                                         finished_at=now - timedelta(hours=1), score=Decimal(SEED["score"]),
                                         max_score=Decimal("50"), recording_status=RecordingStatus.INTERRUPTED)
                db.add(attempt)
                await db.flush()
                db.add(models.Recording(attempt_id=attempt.id, type=RecordingType.CAMERA, storage_key=SEED["storage_key"],
                                        status=RecordingStatus.INTERRUPTED))
                for event_type in (EventType.NETWORK_OFFLINE, EventType.TAB_HIDDEN, EventType.COPY, EventType.REENTERED):
                    db.add(models.Event(attempt_id=attempt.id, type=event_type, started_at=now - timedelta(minutes=30),
                                        event_metadata={"note": SEED["question"]}))
                db.add(models.HRDecision(attempt_id=attempt.id, decision=HRDecisionValue.REJECT, decided_by=hr.id))
                await db.commit()
                attempt_id = str(attempt.id)

            async with factory() as db:
                data = await activity_service.support_activity(db, 24)
            return data, attempt_id
        finally:
            await engine.dispose()

    data, attempt_id = asyncio.run(scenario())
    serialized = json.dumps(data, default=str, ensure_ascii=False)
    for value in SEED.values():
        assert value not in serialized
    assert attempt_id not in serialized
    assert data["attempts_by_status"]["INTERRUPTED"] == 1
    assert data["recordings_by_status"]["INTERRUPTED"] == 1
    assert data["operational_event_counts"]["NETWORK_OFFLINE"] == 1
    assert data["operational_event_counts"]["REENTERED"] == 1
    assert {r["type"] for r in data["recent"]} == {"NETWORK_OFFLINE", "REENTERED"}  # AC3: no TAB_HIDDEN/COPY
    assert all(r["attempt_ref"] == attempt_id[:8] for r in data["recent"])
    assert set(data["recent"][0]) == {"occurred_at", "type", "attempt_ref"}
