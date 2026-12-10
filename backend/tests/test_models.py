from datetime import datetime, timezone
from types import SimpleNamespace

from app.enums import RecordingStatus
from app.models import Recording
from app.services.core import close_open_recordings


def test_recording_has_segment_number_and_composite_uniqueness():
    table = Recording.__table__
    assert "segment_no" in table.c
    names = {constraint.name for constraint in table.constraints if constraint.name}
    assert "uq_recording_attempt_type_segment" in names


def test_close_open_recordings_marks_only_active_segments_incomplete():
    now = datetime.now(timezone.utc)
    active = SimpleNamespace(status=RecordingStatus.RECORDING, is_complete=False, ended_at=None)
    complete = SimpleNamespace(status=RecordingStatus.COMPLETE, is_complete=True, ended_at=now)
    close_open_recordings([active, complete], now)

    assert active.status == RecordingStatus.INCOMPLETE
    assert active.is_complete is False
    assert active.ended_at == now
    assert complete.status == RecordingStatus.COMPLETE
    assert complete.is_complete is True
