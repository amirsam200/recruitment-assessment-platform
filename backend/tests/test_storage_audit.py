import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from app.services.storage_audit import audit_recording_storage


def row(recording_id, storage_key=None, status="RECORDING", is_complete=False):
    return SimpleNamespace(
        id=recording_id,
        storage_key=storage_key,
        status=SimpleNamespace(value=status),
        is_complete=is_complete,
    )


def test_audit_reports_missing_and_unreferenced_final_files(tmp_path):
    recording_id = uuid4()
    (tmp_path / "orphan.webm").write_bytes(b"orphan")

    report = audit_recording_storage(
        tmp_path, [row(recording_id, "missing.webm", "COMPLETE", True)]
    )

    assert report["referenced_files_missing"][0]["recording_id"] == str(recording_id)
    assert report["orphan_final_files"] == [{"file": "orphan.webm", "bytes": 6}]
    assert report["has_issues"] is True


def test_audit_does_not_flag_missing_final_file_for_active_recording(tmp_path):
    recording_id = uuid4()

    report = audit_recording_storage(
        tmp_path, [row(recording_id, "camera.webm", "RECORDING")]
    )

    assert report["referenced_files_missing"] == []
    assert report["has_issues"] is False


def test_audit_reports_complete_recording_without_storage_key(tmp_path):
    recording_id = uuid4()

    report = audit_recording_storage(
        tmp_path, [row(recording_id, status="COMPLETE", is_complete=True)]
    )

    assert report["recordings_missing_storage_keys"] == [
        {"recording_id": str(recording_id), "status": "COMPLETE"}
    ]
    assert report["has_issues"] is True


def test_audit_reports_pending_and_stale_chunks_without_deleting(tmp_path):
    recording_id = uuid4()
    directory = tmp_path / ".recording-chunks" / str(recording_id)
    directory.mkdir(parents=True)
    (directory / "0000000000-chunk.part").write_bytes(b"chunk")

    report = audit_recording_storage(
        tmp_path, [row(recording_id, status="COMPLETE")]
    )

    assert report["stale_chunk_directories"][0]["recording_id"] == str(recording_id)
    assert report["pending_chunk_bytes"] == 5
    assert (directory / "0000000000-chunk.part").read_bytes() == b"chunk"


def test_audit_reports_orphan_chunk_directory(tmp_path):
    recording_id = uuid4()
    directory = tmp_path / ".recording-chunks" / str(recording_id)
    directory.mkdir(parents=True)
    (directory / "0000000000.claim").write_text("claim")

    report = audit_recording_storage(tmp_path, [])

    assert report["orphan_chunk_directories"][0]["recording_id"] == str(recording_id)
    assert report["has_issues"] is True


def test_audit_accepts_valid_referenced_file_and_active_chunks(tmp_path):
    recording_id = uuid4()
    (tmp_path / "camera.webm").write_bytes(b"video")
    directory = tmp_path / ".recording-chunks" / str(recording_id)
    directory.mkdir(parents=True)
    (directory / "0000000000.part").write_bytes(b"chunk")

    report = audit_recording_storage(
        tmp_path, [row(recording_id, "camera.webm", "RECORDING")]
    )

    assert report["referenced_files_missing"] == []
    assert report["orphan_final_files"] == []
    assert report["stale_chunk_directories"] == []
    assert report["pending_chunk_bytes"] == 5
    assert report["has_issues"] is False


def test_audit_rejects_storage_key_escaping_root(tmp_path):
    recording_id = uuid4()

    report = audit_recording_storage(
        tmp_path, [row(recording_id, "../outside.webm", "COMPLETE", True)]
    )

    assert report["invalid_storage_keys"][0]["recording_id"] == str(recording_id)
    assert report["has_issues"] is True


def test_storage_audit_cli_module_help_is_importable():
    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "scripts.storage_audit", "--help"],
        cwd=backend_dir,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "Read-only audit" in result.stdout
