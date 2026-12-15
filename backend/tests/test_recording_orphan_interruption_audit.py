import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.api.routes import candidate as candidate_routes
from app.enums import AttemptStatus, EventType, RecordingStatus, RecordingType
from app.models import Attempt, Event, Recording
from app.schemas import RecordingStartRequest


class _Rows:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class _StartRecordingDB:
    def __init__(self, attempt, abandoned):
        self.attempt = attempt
        self.abandoned = abandoned
        self.scalar_calls = 0
        self.added = []
        self.committed = False

    async def scalar(self, _statement):
        self.scalar_calls += 1
        if self.scalar_calls == 1:
            return self.attempt
        return 1

    async def scalars(self, _statement):
        return _Rows(self.abandoned)

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.committed = True

    async def refresh(self, value):
        if getattr(value, "id", None) is None:
            value.id = uuid4()


@pytest.mark.parametrize(
    ("recording_type", "expected_event_type"),
    [
        (RecordingType.CAMERA, EventType.CAMERA_INTERRUPTED),
        (RecordingType.SCREEN, EventType.SCREEN_INTERRUPTED),
    ],
)
@pytest.mark.parametrize("existing_pause", [None, datetime(2026, 12, 15, 9, 59, tzinfo=timezone.utc)])
def test_start_recording_logs_orphaned_stream_even_when_pause_already_exists(
    monkeypatch, existing_pause, recording_type, expected_event_type
):
    async def scenario():
        now = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
        attempt = Attempt(
            id=uuid4(),
            status=AttemptStatus.IN_PROGRESS,
            paused_at=existing_pause,
        )
        abandoned = Recording(
            id=uuid4(),
            attempt_id=attempt.id,
            type=recording_type,
            segment_no=1,
            started_at=now - timedelta(minutes=1),
            status=RecordingStatus.RECORDING,
            is_complete=False,
        )
        db = _StartRecordingDB(attempt, [abandoned])

        async def no_expiry(_db, _attempt):
            return None

        monkeypatch.setattr(candidate_routes, "expire_if_needed", no_expiry)
        monkeypatch.setattr(candidate_routes, "utcnow", lambda: now)
        monkeypatch.setattr(
            candidate_routes,
            "get_settings",
            lambda: SimpleNamespace(RECORDING_UPLOAD_BASE_URL="http://localhost/uploads"),
        )

        result = await candidate_routes.start_recording(
            RecordingStartRequest(type=recording_type),
            attempt,
            db,
        )

        events = [value for value in db.added if isinstance(value, Event)]
        new_recordings = [value for value in db.added if isinstance(value, Recording)]

        assert len(events) == 1
        assert events[0].type == expected_event_type
        assert events[0].started_at == now
        assert len(new_recordings) == 1
        assert result.type == recording_type
        assert result.recording_id == new_recordings[0].id
        assert abandoned.status == RecordingStatus.INCOMPLETE
        assert abandoned.is_complete is False
        assert abandoned.ended_at == now
        assert attempt.paused_at == (existing_pause or now)
        assert db.committed is True

    asyncio.run(scenario())
