import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from app.services.storage_audit import audit_image_storage, audit_recording_storage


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


def test_image_audit_reports_missing_invalid_and_orphan_images(tmp_path):
    (tmp_path / "orphan.png").write_bytes(b"orphan")
    report = audit_image_storage(
        tmp_path,
        [
            ("question", "q1", "/uploads/missing.png"),
            ("option", "o1", "relative/path.png"),
            ("question", "q2", "/uploads/../secret.png"),
        ],
    )

    assert report["referenced_images_missing"][0]["entity_id"] == "q1"
    assert len(report["invalid_image_references"]) == 2
    assert report["orphan_image_files"] == [{"file": "orphan.png", "bytes": 6}]
    assert report["has_issues"] is True


def test_image_audit_accepts_valid_question_and_option_images(tmp_path):
    (tmp_path / "question.png").write_bytes(b"question")
    (tmp_path / "option.webp").write_bytes(b"option")

    report = audit_image_storage(
        tmp_path,
        [
            ("question", "q1", "/uploads/question.png"),
            ("option", "o1", "/uploads/option.webp"),
            ("question", "q2", "https://cdn.example.test/exam/diagram.png"),
        ],
    )

    assert report["referenced_images_missing"] == []
    assert report["invalid_image_references"] == []
    assert report["orphan_image_files"] == []
    assert report["has_issues"] is False


def test_storage_audit_reports_stale_temporary_files_without_deleting(tmp_path):
    import os
    import time

    from app.services.recording_chunks import TEMP_FILE_MAX_AGE_SECONDS

    stale = tmp_path / ".recording-abandoned.tmp"
    stale.write_bytes(b"stale")
    os.utime(stale, (time.time() - TEMP_FILE_MAX_AGE_SECONDS - 60,) * 2)

    fresh = tmp_path / ".upload-active.tmp"
    fresh.write_bytes(b"fresh")

    report = audit_recording_storage(tmp_path, [])

    assert len(report["stale_temporary_files"]) == 1
    assert report["stale_temporary_files"][0]["file"] == stale.name
    assert len(report["temporary_files"]) == 2
    assert stale.exists()
    assert fresh.exists()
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
    assert "recording and exam-image" in result.stdout


def test_temp_cleanup_cli_module_help_is_importable():
    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "scripts.cleanup_recording_temp_files", "--help"],
        cwd=backend_dir,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "Dry-run-first cleanup" in result.stdout
