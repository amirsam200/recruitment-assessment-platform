import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.enums import RecordingStatus
from app.services import completed_recording_chunk_cleanup as cleanup


class FakeScalars:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeDB:
    def __init__(self, rows):
        self.rows = rows

    async def scalars(self, statement):
        eligible = [
            row for row in self.rows
            if row.status == RecordingStatus.COMPLETE and row.storage_key is not None
        ]
        offset = statement._offset_clause.value
        limit = statement._limit_clause.value
        return FakeScalars(eligible[offset:offset + limit])


class FakeStorage:
    def __init__(self, chunk_bytes, existing):
        self.chunk_bytes = chunk_bytes
        self.existing = existing
        self.cleaned = []

    def recording_chunk_bytes(self, recording_id):
        return self.chunk_bytes.get(recording_id, 0)

    def recording_exists(self, storage_key):
        return self.existing.get(storage_key, False)

    def cleanup_recording_chunks(self, recording_id):
        self.cleaned.append(recording_id)
        self.chunk_bytes[recording_id] = 0


@pytest.fixture
def fake_run_storage(monkeypatch):
    async def run(method, *args, **kwargs):
        return method(*args, **kwargs)

    monkeypatch.setattr(cleanup, "run_storage", run)


def test_dry_run_reports_eligible_chunks_without_deleting(monkeypatch, fake_run_storage):
    recording_id = uuid4()
    row = SimpleNamespace(
        id=recording_id,
        status=RecordingStatus.COMPLETE,
        storage_key="attempt_camera_segment_1.webm",
    )
    storage = FakeStorage({recording_id: 128}, {row.storage_key: True})
    monkeypatch.setattr(cleanup, "get_storage", lambda: storage)

    report = asyncio.run(cleanup.cleanup_completed_recording_chunks(
        FakeDB([row]), apply=False
    ))

    assert report["mode"] == "DRY RUN"
    assert report["recordings_scanned"] == 1
    assert report["recordings_would_be_cleaned"] == 1
    assert report["chunk_bytes_would_be_removed"] == 128
    assert report["recordings_cleaned"] == 0
    assert storage.cleaned == []
    assert storage.chunk_bytes[recording_id] == 128


def test_apply_cleans_only_when_complete_final_object_exists(monkeypatch, fake_run_storage):
    eligible_id, missing_final_id = uuid4(), uuid4()
    eligible = SimpleNamespace(
        id=eligible_id,
        status=RecordingStatus.COMPLETE,
        storage_key="complete.webm",
    )
    missing_final = SimpleNamespace(
        id=missing_final_id,
        status=RecordingStatus.COMPLETE,
        storage_key="missing.webm",
    )
    storage = FakeStorage(
        {eligible_id: 100, missing_final_id: 200},
        {"complete.webm": True, "missing.webm": False},
    )
    monkeypatch.setattr(cleanup, "get_storage", lambda: storage)

    report = asyncio.run(cleanup.cleanup_completed_recording_chunks(
        FakeDB([eligible, missing_final]), apply=True
    ))

    assert report["recordings_cleaned"] == 1
    assert report["chunk_bytes_removed"] == 100
    assert report["recordings_skipped_missing_final"] == 1
    assert storage.cleaned == [eligible_id]
    assert storage.chunk_bytes[missing_final_id] == 200


def test_pagination_processes_all_complete_recordings(monkeypatch, fake_run_storage):
    rows = [
        SimpleNamespace(
            id=uuid4(),
            status=RecordingStatus.COMPLETE,
            storage_key=f"{index}.webm",
        )
        for index in range(3)
    ]
    storage = FakeStorage(
        {row.id: 10 for row in rows},
        {row.storage_key: True for row in rows},
    )
    monkeypatch.setattr(cleanup, "get_storage", lambda: storage)

    report = asyncio.run(cleanup.cleanup_completed_recording_chunks(
        FakeDB(rows), apply=True, batch_size=1
    ))

    assert report["recordings_scanned"] == 3
    assert report["recordings_cleaned"] == 3
    assert set(storage.cleaned) == {row.id for row in rows}


def test_apply_fails_if_chunk_cleanup_did_not_remove_all_chunks(monkeypatch, fake_run_storage):
    recording_id = uuid4()
    row = SimpleNamespace(
        id=recording_id,
        status=RecordingStatus.COMPLETE,
        storage_key="complete.webm",
    )

    class IncompleteCleanupStorage(FakeStorage):
        def cleanup_recording_chunks(self, recording_id):
            self.cleaned.append(recording_id)

    storage = IncompleteCleanupStorage({recording_id: 55}, {row.storage_key: True})
    monkeypatch.setattr(cleanup, "get_storage", lambda: storage)

    with pytest.raises(RuntimeError, match="Chunk cleanup incomplete"):
        asyncio.run(cleanup.cleanup_completed_recording_chunks(FakeDB([row]), apply=True))


def test_invalid_batch_size_is_rejected(monkeypatch):
    with pytest.raises(ValueError, match="batch_size"):
        asyncio.run(cleanup.cleanup_completed_recording_chunks(FakeDB([]), batch_size=0))
