import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.routes import candidate as candidate_routes
from app.enums import AttemptStatus, EventType, RecordingType
from app.models import Attempt
from app.schemas import EventCreate


class _ScalarRows:
    def __init__(self, values):
        self._values = values

    def all(self):
        return self._values


class _ResumeGuardDB:
    def __init__(self, attempt, active_types):
        self.attempt = attempt
        self.active_types = active_types
        self.added = []
        self.committed = False
        self.refreshed = []

    async def scalar(self, _statement):
        return self.attempt

    async def scalars(self, _statement):
        return _ScalarRows(self.active_types)

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.committed = True

    async def refresh(self, value):
        # Simulate the database assigning a UUID primary key on persistence.
        if getattr(value, "id", None) is None:
            value.id = uuid4()
        self.refreshed.append(value)


@pytest.mark.parametrize(
    "active_types",
    [
        set(),
        {RecordingType.CAMERA},
        {RecordingType.SCREEN},
    ],
    ids=["neither-stream-active", "camera-only", "screen-only"],
)
def test_recording_resume_rejected_until_both_streams_are_active(monkeypatch, active_types):
    async def scenario():
        now = datetime.now(timezone.utc)
        attempt = Attempt(
            id=uuid4(),
            status=AttemptStatus.IN_PROGRESS,
            paused_at=now,
        )
        db = _ResumeGuardDB(attempt, active_types)

        async def no_expiry(_db, _attempt):
            return None

        monkeypatch.setattr(candidate_routes, "expire_if_needed", no_expiry)

        with pytest.raises(HTTPException) as error:
            await candidate_routes.create_event(
                EventCreate(type=EventType.RECORDING_RESUMED),
                attempt,
                db,
            )

        assert error.value.status_code == 409
        assert error.value.detail["code"] == "RECORDING_NOT_RESTORED"
        assert attempt.paused_at == now
        assert db.added == []
        assert db.committed is False

    asyncio.run(scenario())


def test_recording_resume_without_active_pause_is_rejected(monkeypatch):
    async def scenario():
        attempt = Attempt(id=uuid4(), status=AttemptStatus.IN_PROGRESS)
        db = _ResumeGuardDB(
            attempt,
            {RecordingType.CAMERA, RecordingType.SCREEN},
        )

        async def no_expiry(_db, _attempt):
            return None

        monkeypatch.setattr(candidate_routes, "expire_if_needed", no_expiry)

        with pytest.raises(HTTPException) as error:
            await candidate_routes.create_event(
                EventCreate(type=EventType.RECORDING_RESUMED, duration_ms=120_000),
                attempt,
                db,
            )

        assert error.value.status_code == 409
        assert error.value.detail["code"] == "RECORDING_NOT_PAUSED"
        assert attempt.paused_at is None
        assert db.added == []
        assert db.committed is False

    asyncio.run(scenario())


def test_successful_recording_resume_uses_server_gap_not_client_duration(monkeypatch):
    async def scenario():
        pause_started_at = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
        now = pause_started_at + timedelta(seconds=40)
        deadline = pause_started_at + timedelta(minutes=25)
        attempt = Attempt(
            id=uuid4(),
            status=AttemptStatus.IN_PROGRESS,
            paused_at=pause_started_at,
            deadline_at=deadline,
        )
        db = _ResumeGuardDB(
            attempt,
            {RecordingType.CAMERA, RecordingType.SCREEN},
        )

        async def no_expiry(_db, _attempt):
            return None

        monkeypatch.setattr(candidate_routes, "expire_if_needed", no_expiry)
        monkeypatch.setattr(candidate_routes, "utcnow", lambda: now)

        result = await candidate_routes.create_event(
            EventCreate(type=EventType.RECORDING_RESUMED, duration_ms=999_999),
            attempt,
            db,
        )

        assert result.type == EventType.RECORDING_RESUMED
        assert result.started_at == now
        assert result.duration_ms == 40_000
        assert attempt.paused_at is None
        assert attempt.deadline_at == deadline + timedelta(seconds=40)
        assert len(db.added) == 1
        assert db.added[0].duration_ms == 40_000
        assert db.committed is True
        assert db.refreshed == db.added

    asyncio.run(scenario())
