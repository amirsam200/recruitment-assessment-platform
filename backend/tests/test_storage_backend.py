from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.storage import LocalFilesystemStorage


def test_local_adapter_persists_chunks_and_assembles_recording(tmp_path):
    storage = LocalFilesystemStorage(tmp_path / "recordings", tmp_path / "uploads")
    recording_id = uuid4()
    chunk_id = uuid4()

    storage.store_recording_chunk(recording_id, 0, chunk_id, b"recording-data")
    assert storage.recording_chunk_bytes(recording_id) == len(b"recording-data")
    assert storage.recording_chunk_matches(
        recording_id, 0, chunk_id, b"recording-data"
    )

    recording = SimpleNamespace(id=recording_id, storage_key="camera.webm")
    assert storage.recording_storage_bytes([recording]) == len(b"recording-data")
    assert storage.assemble_recording_chunks(recording_id, "camera.webm") == len(
        b"recording-data"
    )
    assert storage.recording_exists("camera.webm")
    assert storage.recording_size("camera.webm") == len(b"recording-data")
    assert storage.recording_storage_bytes([recording]) == len(b"recording-data")

    storage.cleanup_recording_chunks(recording_id)
    assert storage.recording_chunk_bytes(recording_id) == 0
    assert str(storage.recording_response("camera.webm").path).endswith("camera.webm")


def test_local_adapter_deletes_recording_and_chunks(tmp_path):
    storage = LocalFilesystemStorage(tmp_path / "recordings", tmp_path / "uploads")
    recording_id = uuid4()
    storage.store_recording_chunk(recording_id, 0, uuid4(), b"chunk")
    storage.assemble_recording_chunks(recording_id, "camera.webm")
    recording = SimpleNamespace(id=recording_id, storage_key="camera.webm")

    assert storage.delete_recording_artifacts(recording) == 3
    assert not storage.recording_exists("camera.webm")
    assert storage.recording_chunk_bytes(recording_id) == 0


def test_local_adapter_saves_and_serves_exam_images(tmp_path):
    storage = LocalFilesystemStorage(tmp_path / "recordings", tmp_path / "uploads")
    storage.save_image("question.png", b"image-bytes")

    response = storage.image_response("question.png")

    assert str(response.path).endswith("question.png")
    assert response.media_type == "image/png"
    assert (tmp_path / "uploads" / "question.png").read_bytes() == b"image-bytes"


@pytest.mark.parametrize("filename", ["../outside.png", "nested/image.png", r"nested\\image.png", ".."])
def test_local_adapter_rejects_unsafe_storage_filenames(tmp_path, filename):
    storage = LocalFilesystemStorage(tmp_path / "recordings", tmp_path / "uploads")

    with pytest.raises(ValueError, match="single relative filename"):
        storage.save_image(filename, b"image")


def test_local_adapter_rejects_recording_keys_that_escape_root(tmp_path):
    storage = LocalFilesystemStorage(tmp_path / "recordings", tmp_path / "uploads")

    with pytest.raises(ValueError, match="single relative filename"):
        storage.recording_size("../outside.webm")
