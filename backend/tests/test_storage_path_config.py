from pathlib import Path

from app.config import resolve_storage_dir


def test_relative_recording_path_is_anchored_to_backend_not_cwd(tmp_path):
    backend_dir = tmp_path / "checkout" / "backend"
    expected = (backend_dir / "recordings").resolve()

    actual = resolve_storage_dir("./recordings", backend_dir=backend_dir)

    assert actual == expected
    assert actual.is_absolute()


def test_absolute_recording_path_is_preserved_as_canonical_path(tmp_path):
    configured = tmp_path / "shared-storage" / "recordings"

    actual = resolve_storage_dir(str(configured), backend_dir=tmp_path / "backend")

    assert actual == configured.resolve()


def test_relative_image_path_is_anchored_to_backend_not_cwd(tmp_path):
    backend_dir = tmp_path / "checkout" / "backend"
    expected = (backend_dir / "uploads").resolve()

    actual = resolve_storage_dir("./uploads", backend_dir=backend_dir)

    assert actual == expected
    assert actual.is_absolute()


def test_image_and_recording_paths_can_share_a_canonical_parent(tmp_path):
    shared = tmp_path / "shared-storage"
    recordings = resolve_storage_dir(str(shared / "recordings"), backend_dir=tmp_path)
    images = resolve_storage_dir(str(shared / "uploads"), backend_dir=tmp_path)

    assert recordings.parent == images.parent
    assert recordings.is_absolute()
    assert images.is_absolute()
