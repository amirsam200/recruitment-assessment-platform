from types import SimpleNamespace
from pathlib import Path
import subprocess
import sys

from scripts.migrate_local_storage_to_s3 import (
    collect_migration_files,
    validate_local_references,
)


def test_migration_file_collection_includes_final_recordings_chunks_claims_and_images(tmp_path):
    recordings = tmp_path / "recordings"
    images = tmp_path / "uploads"
    chunks = recordings / ".recording-chunks" / "attempt-recording"
    chunks.mkdir(parents=True)
    images.mkdir(parents=True)
    (recordings / "camera.webm").write_bytes(b"video")
    (chunks / "0000000000-uuid.part").write_bytes(b"chunk")
    (chunks / "0000000000.claim").write_bytes(b"claim")
    (chunks / ".upload-abandoned.part").write_bytes(b"temp")
    (images / "question.png").write_bytes(b"image")

    entries, skipped = collect_migration_files(recordings, images)

    keys = {key for _, key, _ in entries}
    assert keys == {
        "recordings/camera.webm",
        "recordings/.recording-chunks/attempt-recording/0000000000-uuid.part",
        "recordings/.recording-chunks/attempt-recording/0000000000.claim",
        "images/question.png",
    }
    assert any(item["reason"] == "temporary_file" for item in skipped)


def test_migration_preflight_checks_local_database_references(tmp_path):
    recordings_root = tmp_path / "recordings"
    images_root = tmp_path / "uploads"
    recordings_root.mkdir()
    images_root.mkdir()
    (recordings_root / "camera.webm").write_bytes(b"video")
    (images_root / "question.png").write_bytes(b"image")
    entries, _ = collect_migration_files(recordings_root, images_root)

    recording = SimpleNamespace(
        id="recording-1",
        storage_key="camera.webm",
        status=SimpleNamespace(value="COMPLETE"),
        is_complete=True,
    )
    questions = [SimpleNamespace(id="q1", image_url="/uploads/question.png")]
    options = [
        SimpleNamespace(id="o1", image_url="https://cdn.example.test/external.png")
    ]

    errors = validate_local_references(
        recordings_root, images_root, entries, [recording], questions, options
    )

    assert errors == []


def test_migration_preflight_allows_noncomplete_recordings_without_final_webm(tmp_path):
    recordings_root = tmp_path / "recordings"
    images_root = tmp_path / "uploads"
    chunks = recordings_root / ".recording-chunks" / "attempt-recording"
    chunks.mkdir(parents=True)
    images_root.mkdir()
    (chunks / "0000000000-uuid.part").write_bytes(b"partial")
    (chunks / "0000000000.claim").write_bytes(b"claim")
    entries, _ = collect_migration_files(recordings_root, images_root)

    recordings = [
        SimpleNamespace(
            id="recording-open",
            storage_key="open.webm",
            status=SimpleNamespace(value="RECORDING"),
            is_complete=False,
        ),
        SimpleNamespace(
            id="recording-incomplete",
            storage_key="incomplete.webm",
            status=SimpleNamespace(value="INCOMPLETE"),
            is_complete=False,
        ),
    ]

    errors = validate_local_references(
        recordings_root, images_root, entries, recordings, [], []
    )

    assert errors == []


def test_migration_preflight_fails_when_database_references_are_missing(tmp_path):
    recordings_root = tmp_path / "recordings"
    images_root = tmp_path / "uploads"
    recordings_root.mkdir()
    images_root.mkdir()
    entries, _ = collect_migration_files(recordings_root, images_root)

    recording = SimpleNamespace(
        id="recording-1",
        storage_key="missing.webm",
        status=SimpleNamespace(value="COMPLETE"),
        is_complete=True,
    )
    questions = [SimpleNamespace(id="q1", image_url="/uploads/missing.png")]

    errors = validate_local_references(
        recordings_root, images_root, entries, [recording], questions, []
    )

    assert {item["error"] for item in errors} == {
        "referenced_local_recording_missing",
        "referenced_local_image_missing",
    }


def test_migration_apply_requires_explicit_quiesced_confirmation():
    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "scripts.migrate_local_storage_to_s3", "--apply"],
        cwd=backend_dir,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "--confirm-quiesced" in result.stderr
