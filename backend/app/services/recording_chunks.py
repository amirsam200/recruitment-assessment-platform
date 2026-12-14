from __future__ import annotations

import hashlib
import os
import tempfile
import time
from pathlib import Path
from uuid import UUID


class RecordingChunkConflict(ValueError):
    """A chunk sequence or id was reused with different content."""


TEMP_FILE_PREFIXES = (".upload-", ".claim-", ".recording-")
TEMP_FILE_MAX_AGE_SECONDS = 24 * 60 * 60


def _chunk_directory(root: Path, recording_id: UUID) -> Path:
    return root / ".recording-chunks" / str(recording_id)


def _digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def recording_chunk_bytes(root: Path, recording_id: UUID) -> int:
    directory = _chunk_directory(root, recording_id)
    if not directory.exists():
        return 0
    return sum(path.stat().st_size for path in directory.glob("*.part") if path.is_file())


def recording_chunk_matches(root: Path, recording_id: UUID, sequence: int, chunk_id: UUID, content: bytes) -> bool:
    target = _chunk_directory(root, recording_id) / f"{sequence:010d}-{chunk_id}.part"
    return target.is_file() and _digest(target) == hashlib.sha256(content).hexdigest()


def _claim_sequence(directory: Path, sequence: int, chunk_id: UUID, content_digest: str) -> None:
    """Atomically reserve a sequence for one immutable chunk identity."""
    claim = directory / f"{sequence:010d}.claim"
    expected = f"{chunk_id}\n{content_digest}\n"
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="ascii", dir=directory, prefix=".claim-", delete=False) as temp:
            temp_path = Path(temp.name)
            temp.write(expected)
            temp.flush()
            os.fsync(temp.fileno())
        try:
            # The claim is the serialization point: only one identity can own a sequence.
            os.link(temp_path, claim)
        except FileExistsError:
            existing = claim.read_text(encoding="ascii")
            if existing == expected:
                # An exact retry is idempotent and may continue to verify/store the chunk.
                return
            existing_id = existing.splitlines()[0] if existing.splitlines() else ""
            if existing_id == str(chunk_id):
                raise RecordingChunkConflict("Chunk id was reused with different content.")
            raise RecordingChunkConflict("Chunk sequence was already used by another chunk.")
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def store_recording_chunk(
    root: Path, recording_id: UUID, sequence: int, chunk_id: UUID, content: bytes
) -> Path:
    """Atomically persist one chunk; retries with the same id are idempotent."""
    if sequence < 0:
        raise ValueError("Chunk sequence must be non-negative.")
    directory = _chunk_directory(root, recording_id)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{sequence:010d}-{chunk_id}.part"
    content_digest = hashlib.sha256(content).hexdigest()

    # Unlike a scan of existing chunk files, this atomic per-sequence claim
    # also serializes two uploads that arrive before either .part file exists.
    _claim_sequence(directory, sequence, chunk_id, content_digest)

    if target.is_file():
        if _digest(target) == content_digest:
            return target
        raise RecordingChunkConflict("Chunk id was reused with different content.")

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".upload-", delete=False) as temp:
            temp_path = Path(temp.name)
            temp.write(content)
            temp.flush()
            os.fsync(temp.fileno())
        try:
            # Hard-link creation is atomic and refuses to overwrite an existing chunk.
            os.link(temp_path, target)
        except FileExistsError:
            if _digest(target) != content_digest:
                raise RecordingChunkConflict("Chunk id was reused with different content.")
        return target
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def assemble_recording_chunks(root: Path, recording_id: UUID, target: Path) -> int:
    """Assemble ordered immutable chunks into the playback file atomically."""
    directory = _chunk_directory(root, recording_id)
    chunks = sorted(directory.glob("*.part")) if directory.exists() else []
    if not chunks:
        return 0
    sequences = [int(path.name.split("-", 1)[0]) for path in chunks]
    if sequences != list(range(len(sequences))):
        raise RecordingChunkConflict("Recording chunks are incomplete or out of order.")

    target.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    total = 0
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".recording-", delete=False) as temp:
            temp_path = Path(temp.name)
            for chunk in chunks:
                with chunk.open("rb") as source:
                    while block := source.read(1024 * 1024):
                        temp.write(block)
                        total += len(block)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp_path, target)
        temp_path = None
        # Keep source chunks until the database marks the recording COMPLETE.
        # A crash between file assembly and DB commit can then safely retry.
        return total
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def cleanup_recording_chunks(root: Path, recording_id: UUID) -> None:
    """Remove chunks and all known temporary files after a recording is committed."""
    directory = _chunk_directory(root, recording_id)
    if not directory.exists():
        return
    try:
        for pattern in ("*.part", "*.claim", ".upload-*", ".claim-*"):
            for item in directory.glob(pattern):
                if item.is_file() and not item.is_symlink():
                    item.unlink(missing_ok=True)
        directory.rmdir()
    except OSError:
        # Best-effort cleanup; never invalidate a successfully completed recording.
        pass


def cleanup_stale_recording_temp_files(
    root: Path,
    *,
    older_than_seconds: int = TEMP_FILE_MAX_AGE_SECONDS,
    now: float | None = None,
) -> dict[str, int]:
    """Remove only known temporary files older than the safety window.

    Fresh temporary files are retained because an upload or assembly may still
    be active. Stable per-sequence .claim files are never considered temporary.
    """
    storage_root = Path(root).resolve()
    if not storage_root.is_dir():
        return {"files_removed": 0, "bytes_removed": 0, "files_retained": 0}
    cutoff = (time.time() if now is None else now) - max(0, older_than_seconds)
    files_removed = bytes_removed = files_retained = 0

    for item in storage_root.rglob("*"):
        if not item.is_file() or item.is_symlink() or not item.name.startswith(TEMP_FILE_PREFIXES):
            continue
        try:
            resolved = item.resolve()
            if storage_root not in resolved.parents:
                continue
            stat = item.stat()
            if stat.st_mtime <= cutoff:
                size = stat.st_size
                item.unlink()
                files_removed += 1
                bytes_removed += size
            else:
                files_retained += 1
        except FileNotFoundError:
            # Another completed upload may have removed it concurrently.
            continue
        except OSError:
            files_retained += 1

    return {
        "files_removed": files_removed,
        "bytes_removed": bytes_removed,
        "files_retained": files_retained,
    }
