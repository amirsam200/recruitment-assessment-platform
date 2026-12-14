from __future__ import annotations

from pathlib import Path
import mimetypes
from typing import Protocol
from uuid import UUID

from fastapi.responses import FileResponse
from starlette.responses import Response

from ..config import get_settings, resolve_storage_dir
from ..models import Recording
from .recording_chunks import (
    assemble_recording_chunks,
    cleanup_recording_chunks,
    recording_chunk_bytes,
    recording_chunk_matches,
    store_recording_chunk,
)
import shutil


class StorageBackend(Protocol):
    """Application-facing contract for recording and exam-image storage."""

    def ensure_directories(self) -> None: ...
    def recording_chunk_bytes(self, recording_id: UUID) -> int: ...
    def recording_chunk_matches(
        self, recording_id: UUID, sequence: int, chunk_id: UUID, content: bytes
    ) -> bool: ...
    def store_recording_chunk(
        self, recording_id: UUID, sequence: int, chunk_id: UUID, content: bytes
    ) -> None: ...
    def assemble_recording_chunks(self, recording_id: UUID, storage_key: str) -> int: ...
    def cleanup_recording_chunks(self, recording_id: UUID) -> None: ...
    def recording_size(self, storage_key: str | None) -> int: ...
    def recording_storage_bytes(self, recordings: list[Recording]) -> int: ...
    def recording_exists(self, storage_key: str | None) -> bool: ...
    def delete_recording_artifacts(self, recording: Recording) -> int: ...
    def recording_response(self, storage_key: str) -> Response: ...
    def save_image(self, filename: str, content: bytes) -> None: ...
    def image_response(self, filename: str) -> Response: ...


class LocalFilesystemStorage:
    """Local adapter preserving the existing atomic chunk and file semantics."""

    def __init__(self, recordings_dir: str | Path, images_dir: str | Path):
        self.recordings_root = resolve_storage_dir(str(recordings_dir))
        self.images_root = resolve_storage_dir(str(images_dir))

    def ensure_directories(self) -> None:
        self.recordings_root.mkdir(parents=True, exist_ok=True)
        self.images_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _safe_filename(value: str) -> str:
        if not value or value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError("Storage key must be a single relative filename.")
        return value

    def _recording_path(self, storage_key: str | None) -> Path | None:
        if not storage_key:
            return None
        filename = self._safe_filename(storage_key)
        candidate = self.recordings_root / filename
        if candidate.is_symlink():
            raise ValueError("Recording storage key must not reference a symbolic link.")
        path = candidate.resolve()
        if self.recordings_root not in path.parents:
            raise ValueError("Recording storage key escapes the configured storage root.")
        return path

    def _image_path(self, filename: str) -> Path:
        safe_name = self._safe_filename(filename)
        candidate = self.images_root / safe_name
        if candidate.is_symlink():
            raise ValueError("Image filename must not reference a symbolic link.")
        path = candidate.resolve()
        if self.images_root not in path.parents:
            raise ValueError("Image filename escapes the configured image root.")
        return path

    def recording_chunk_bytes(self, recording_id: UUID) -> int:
        return recording_chunk_bytes(self.recordings_root, recording_id)

    def recording_chunk_matches(
        self, recording_id: UUID, sequence: int, chunk_id: UUID, content: bytes
    ) -> bool:
        return recording_chunk_matches(
            self.recordings_root, recording_id, sequence, chunk_id, content
        )

    def store_recording_chunk(
        self, recording_id: UUID, sequence: int, chunk_id: UUID, content: bytes
    ) -> None:
        self.recordings_root.mkdir(parents=True, exist_ok=True)
        store_recording_chunk(
            self.recordings_root, recording_id, sequence, chunk_id, content
        )

    def assemble_recording_chunks(self, recording_id: UUID, storage_key: str) -> int:
        target = self._recording_path(storage_key)
        assert target is not None
        return assemble_recording_chunks(self.recordings_root, recording_id, target)

    def cleanup_recording_chunks(self, recording_id: UUID) -> None:
        cleanup_recording_chunks(self.recordings_root, recording_id)

    def recording_size(self, storage_key: str | None) -> int:
        path = self._recording_path(storage_key)
        return path.stat().st_size if path is not None and path.is_file() else 0

    def recording_exists(self, storage_key: str | None) -> bool:
        path = self._recording_path(storage_key)
        return bool(path is not None and path.is_file() and not path.is_symlink())

    def recording_storage_bytes(self, recordings: list[Recording]) -> int:
        total = 0
        for item in recordings:
            stored_bytes = self.recording_size(item.storage_key)
            pending_bytes = self.recording_chunk_bytes(item.id)
            # After assembly but before the DB commit, both the final file and
            # source chunks exist. Count that recording once, not twice.
            total += max(stored_bytes, pending_bytes)
        return total

    def delete_recording_artifacts(self, recording: Recording) -> int:
        deleted_files = 0
        path = self._recording_path(recording.storage_key)
        if path is not None and path.is_file() and not path.is_symlink():
            path.unlink()
            deleted_files += 1

        chunk_root = (self.recordings_root / ".recording-chunks").resolve()
        chunk_dir = (chunk_root / str(recording.id)).resolve()
        if self.recordings_root not in chunk_root.parents or chunk_root not in chunk_dir.parents:
            raise ValueError("Recording chunk path escapes the configured storage root.")
        if chunk_dir.exists() and not chunk_dir.is_symlink():
            deleted_files += sum(
                1 for item in chunk_dir.rglob("*")
                if item.is_file() and not item.is_symlink()
            )
            shutil.rmtree(chunk_dir)
        return deleted_files

    def recording_response(self, storage_key: str) -> Response:
        path = self._recording_path(storage_key)
        if path is None or not path.is_file() or path.is_symlink():
            raise FileNotFoundError(storage_key)
        return FileResponse(
            path, media_type="video/webm", content_disposition_type="inline"
        )

    def save_image(self, filename: str, content: bytes) -> None:
        self.images_root.mkdir(parents=True, exist_ok=True)
        self._image_path(filename).write_bytes(content)

    def image_response(self, filename: str) -> Response:
        path = self._image_path(filename)
        if not path.is_file() or path.is_symlink():
            raise FileNotFoundError(filename)
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return FileResponse(
            path, media_type=media_type, content_disposition_type="inline"
        )


def get_storage() -> StorageBackend:
    """Return the configured storage adapter.

    Local filesystem remains the only configured adapter in this release.
    Future adapters must implement StorageBackend and preserve its semantics.
    """
    settings = get_settings()
    return LocalFilesystemStorage(settings.RECORDINGS_DIR, settings.IMAGE_UPLOAD_DIR)
