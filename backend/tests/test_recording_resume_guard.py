import asyncio
from datetime import datetime, timezone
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

    async def scalar(self, _statement):
        return self.attempt

    async def scalars(self, _statement):
        return _ScalarRows(self.active_types)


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

    asyncio.run(scenario())
