from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.retention import (
    RETENTION_DAYS,
    delete_recording_artifacts,
    recording_file_path,
    retention_cutoff,
)


def test_retention_cutoff_is_90_days_and_timezone_aware():
    now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    assert retention_cutoff(now) == now - timedelta(days=RETENTION_DAYS)
    assert RETENTION_DAYS == 90


def test_retention_cutoff_rejects_naive_datetime():
    with pytest.raises(ValueError, match="timezone-aware"):
        retention_cutoff(datetime(2026, 12, 13, 12, 0))


def test_recording_path_must_stay_inside_storage_root(tmp_path):
    assert recording_file_path(tmp_path, "attempt_camera_segment_1.webm") == (
        tmp_path / "attempt_camera_segment_1.webm"
    ).resolve()
    with pytest.raises(ValueError, match="escapes"):
        recording_file_path(tmp_path, "../outside.webm")
    with pytest.raises(ValueError, match="relative"):
        recording_file_path(tmp_path, str((tmp_path / "absolute.webm").resolve()))


def test_delete_recording_artifacts_removes_file_and_chunks(tmp_path):
    recording_id = uuid4()
    final_file = tmp_path / "camera.webm"
    final_file.write_bytes(b"recording")
    chunk_dir = tmp_path / ".recording-chunks" / str(recording_id)
    chunk_dir.mkdir(parents=True)
    (chunk_dir / "0000000000-test.part").write_bytes(b"chunk")
    (chunk_dir / "0000000000.claim").write_text("claim")

    delete_recording_artifacts(
        tmp_path,
        SimpleNamespace(id=recording_id, storage_key="camera.webm"),
    )

    assert not final_file.exists()
    assert not chunk_dir.exists()


def test_delete_recording_artifacts_is_idempotent(tmp_path):
    recording_id = uuid4()
    delete_recording_artifacts(
        tmp_path,
        SimpleNamespace(id=recording_id, storage_key=None),
    )
