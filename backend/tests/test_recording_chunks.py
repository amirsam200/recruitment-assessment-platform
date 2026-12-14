from uuid import uuid4

import pytest

from app.services.recording_chunks import (
    RecordingChunkConflict,
    assemble_recording_chunks,
    cleanup_recording_chunks,
    cleanup_stale_recording_temp_files,
    recording_chunk_bytes,
    recording_chunk_matches,
    store_recording_chunk,
)


def test_same_chunk_retry_is_idempotent(tmp_path):
    recording_id, chunk_id = uuid4(), uuid4()
    first = store_recording_chunk(tmp_path, recording_id, 0, chunk_id, b"first")
    retry = store_recording_chunk(tmp_path, recording_id, 0, chunk_id, b"first")

    assert first == retry
    assert recording_chunk_bytes(tmp_path, recording_id) == 5
    assert recording_chunk_matches(tmp_path, recording_id, 0, chunk_id, b"first")


def test_reused_chunk_id_with_different_content_is_rejected(tmp_path):
    recording_id, chunk_id = uuid4(), uuid4()
    store_recording_chunk(tmp_path, recording_id, 0, chunk_id, b"first")

    with pytest.raises(RecordingChunkConflict, match="different content"):
        store_recording_chunk(tmp_path, recording_id, 0, chunk_id, b"changed")


def test_reused_sequence_with_different_id_is_rejected(tmp_path):
    recording_id = uuid4()
    store_recording_chunk(tmp_path, recording_id, 0, uuid4(), b"first")

    with pytest.raises(RecordingChunkConflict, match="already used"):
        store_recording_chunk(tmp_path, recording_id, 0, uuid4(), b"second")


def test_chunks_are_assembled_in_sequence_order(tmp_path):
    recording_id = uuid4()
    store_recording_chunk(tmp_path, recording_id, 2, uuid4(), b"C")
    store_recording_chunk(tmp_path, recording_id, 0, uuid4(), b"A")
    store_recording_chunk(tmp_path, recording_id, 1, uuid4(), b"B")
    target = tmp_path / "final.webm"

    assert assemble_recording_chunks(tmp_path, recording_id, target) == 3
    assert target.read_bytes() == b"ABC"
    assert recording_chunk_bytes(tmp_path, recording_id) == 3
    assert assemble_recording_chunks(tmp_path, recording_id, target) == 3
    assert target.read_bytes() == b"ABC"
    cleanup_recording_chunks(tmp_path, recording_id)
    assert recording_chunk_bytes(tmp_path, recording_id) == 0


def test_empty_assembly_does_not_create_recording(tmp_path):
    assert assemble_recording_chunks(tmp_path, uuid4(), tmp_path / "empty.webm") == 0
    assert not (tmp_path / "empty.webm").exists()


def test_assembly_rejects_missing_sequence(tmp_path):
    recording_id = uuid4()
    store_recording_chunk(tmp_path, recording_id, 0, uuid4(), b"A")
    store_recording_chunk(tmp_path, recording_id, 2, uuid4(), b"C")

    with pytest.raises(RecordingChunkConflict, match="incomplete"):
        assemble_recording_chunks(tmp_path, recording_id, tmp_path / "final.webm")


def test_concurrent_different_chunks_cannot_claim_same_sequence(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    recording_id = uuid4()
    barrier = Barrier(2)

    def upload(chunk_id, payload):
        barrier.wait()
        try:
            store_recording_chunk(tmp_path, recording_id, 0, chunk_id, payload)
            return "stored"
        except RecordingChunkConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(
            lambda item: upload(*item),
            [(uuid4(), b"first"), (uuid4(), b"second")],
        ))

    assert sorted(results) == ["conflict", "stored"]
    assert recording_chunk_bytes(tmp_path, recording_id) in (5, 6)


def test_cleanup_recording_chunks_removes_temporary_claim_and_upload_files(tmp_path):
    recording_id = uuid4()
    directory = tmp_path / ".recording-chunks" / str(recording_id)
    directory.mkdir(parents=True)
    (directory / "0000000000.part").write_bytes(b"part")
    (directory / "0000000000.claim").write_text("claim")
    (directory / ".upload-leftover").write_bytes(b"upload")
    (directory / ".claim-leftover").write_bytes(b"claim-temp")

    cleanup_recording_chunks(tmp_path, recording_id)

    assert not directory.exists()


def test_cleanup_stale_temp_files_removes_only_old_known_temp_files(tmp_path):
    import os

    now = 2_000_000_000.0
    old = tmp_path / ".recording-old.tmp"
    old.write_bytes(b"old")
    os.utime(old, (now - 1000, now - 1000))
    fresh = tmp_path / ".upload-fresh.tmp"
    fresh.write_bytes(b"fresh")
    os.utime(fresh, (now - 10, now - 10))
    stable_claim = tmp_path / ".recording-chunks" / str(uuid4()) / "0000000000.claim"
    stable_claim.parent.mkdir(parents=True)
    stable_claim.write_text("stable")

    report = cleanup_stale_recording_temp_files(
        tmp_path, older_than_seconds=100, now=now
    )

    assert report == {"files_removed": 1, "bytes_removed": 3, "files_retained": 1}
    assert not old.exists()
    assert fresh.exists()
    assert stable_claim.exists()
