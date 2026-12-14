from __future__ import annotations

from pathlib import Path
import time
from typing import Iterable
from urllib.parse import urlsplit

from .recording_chunks import TEMP_FILE_MAX_AGE_SECONDS, TEMP_FILE_PREFIXES


def audit_image_storage(
    root: Path,
    references: Iterable[tuple[str, str, str | None]],
) -> dict:
    """Read-only consistency report for question/option image references and files."""
    root = Path(root).resolve()
    missing_files: list[dict] = []
    invalid_references: list[dict] = []
    referenced_names: set[str] = set()

    for entity_type, entity_id, image_url in references:
        if not image_url:
            continue
        parsed = urlsplit(str(image_url))
        # The API schema also permits externally hosted images. Audit only the
        # local /uploads namespace; absolute external URLs are outside this root.
        if parsed.scheme or parsed.netloc:
            continue
        path = parsed.path
        prefix = "/uploads/"
        filename = path[len(prefix):] if path.startswith(prefix) else ""
        if (
            not filename
            or "/" in filename
            or "\\" in filename
            or filename in {".", ".."}
        ):
            invalid_references.append({
                "entity_type": entity_type,
                "entity_id": str(entity_id),
                "image_url": str(image_url),
            })
            continue

        referenced_names.add(filename)
        target = root / filename
        if not target.is_file() or target.is_symlink():
            missing_files.append({
                "entity_type": entity_type,
                "entity_id": str(entity_id),
                "image_url": str(image_url),
            })

    files = sorted(
        (
            item for item in root.iterdir()
            if item.is_file() and not item.is_symlink()
        ),
        key=lambda item: item.name,
    ) if root.is_dir() else []
    orphan_files = [
        {"file": item.name, "bytes": item.stat().st_size}
        for item in files
        if item.name not in referenced_names
    ]
    return {
        "root": str(root),
        "referenced_image_count": len(referenced_names),
        "referenced_images_missing": missing_files,
        "invalid_image_references": invalid_references,
        "orphan_image_files": orphan_files,
        "image_file_count": len(files),
        "image_file_bytes": sum(item.stat().st_size for item in files),
        "has_issues": bool(missing_files or invalid_references or orphan_files),
    }


def audit_recording_storage(
    root: Path,
    recordings: Iterable[object],
    older_than_seconds: int = TEMP_FILE_MAX_AGE_SECONDS,
) -> dict:
    """Read-only consistency report for recording metadata and local files."""
    root = Path(root).resolve()
    rows = list(recordings)
    by_id = {str(row.id): row for row in rows}
    referenced_names: set[str] = set()
    missing_files: list[dict] = []
    missing_storage_keys: list[dict] = []
    invalid_storage_keys: list[dict] = []

    for row in rows:
        status = getattr(row.status, "value", str(row.status))
        key = row.storage_key
        if not key:
            if status == "COMPLETE" or bool(getattr(row, "is_complete", False)):
                missing_storage_keys.append(
                    {"recording_id": str(row.id), "status": status}
                )
            continue

        target = (root / key).resolve()
        if target.parent != root:
            invalid_storage_keys.append(
                {"recording_id": str(row.id), "storage_key": str(key)}
            )
            continue
        referenced_names.add(target.name)
        if status != "RECORDING" and not target.is_file():
            missing_files.append(
                {
                    "recording_id": str(row.id),
                    "storage_key": str(key),
                    "status": status,
                }
            )

    final_files = sorted(
        (
            path for path in root.glob("*.webm")
            if path.is_file() and not path.is_symlink()
        ),
        key=lambda path: path.name,
    ) if root.is_dir() else []
    orphan_final_files = [
        {"file": path.name, "bytes": path.stat().st_size}
        for path in final_files
        if path.name not in referenced_names
    ]

    chunk_root = root / ".recording-chunks"
    pending_chunk_dirs: list[dict] = []
    orphan_chunk_dirs: list[dict] = []
    stale_chunk_dirs: list[dict] = []
    chunk_bytes_total = 0

    if chunk_root.is_dir() and not chunk_root.is_symlink():
        for directory in sorted(
            path for path in chunk_root.iterdir()
            if path.is_dir() and not path.is_symlink()
        ):
            files = [
                path for path in directory.rglob("*")
                if path.is_file() and not path.is_symlink()
            ]
            if not files:
                continue
            size = sum(path.stat().st_size for path in files)
            chunk_bytes_total += size
            recording_id = directory.name
            row = by_id.get(recording_id)
            status = (
                getattr(row.status, "value", str(row.status)) if row is not None else None
            )
            entry = {
                "recording_id": recording_id,
                "file_count": len(files),
                "bytes": size,
                "files": [path.relative_to(directory).as_posix() for path in files],
                "status": status,
            }
            pending_chunk_dirs.append(entry)
            if row is None:
                orphan_chunk_dirs.append(entry)
            elif status != "RECORDING":
                stale_chunk_dirs.append(entry)

    stale_temporary_files: list[dict] = []
    temporary_files: list[dict] = []
    cutoff = time.time() - max(0, older_than_seconds)
    if root.is_dir():
        for item in root.rglob("*"):
            if not item.is_file() or item.is_symlink() or not item.name.startswith(TEMP_FILE_PREFIXES):
                continue
            try:
                age_seconds = max(0, int(time.time() - item.stat().st_mtime))
                entry = {
                    "file": item.relative_to(root).as_posix(),
                    "bytes": item.stat().st_size,
                    "age_seconds": age_seconds,
                }
                temporary_files.append(entry)
                if item.stat().st_mtime <= cutoff:
                    stale_temporary_files.append(entry)
            except OSError:
                continue

    final_bytes = sum(path.stat().st_size for path in final_files)
    has_issues = bool(
        missing_files or missing_storage_keys or invalid_storage_keys
        or orphan_final_files or orphan_chunk_dirs or stale_chunk_dirs
        or stale_temporary_files
    )
    return {
        "root": str(root),
        "recording_rows": len(rows),
        "referenced_files_missing": missing_files,
        "recordings_missing_storage_keys": missing_storage_keys,
        "invalid_storage_keys": invalid_storage_keys,
        "orphan_final_files": orphan_final_files,
        "orphan_noncurrent_recording_versions": [],
        "pending_chunk_directories": pending_chunk_dirs,
        "orphan_chunk_directories": orphan_chunk_dirs,
        "stale_chunk_directories": stale_chunk_dirs,
        "temporary_files": temporary_files,
        "stale_temporary_files": stale_temporary_files,
        "final_file_count": len(final_files),
        "final_file_bytes": final_bytes,
        "pending_chunk_bytes": chunk_bytes_total,
        "has_issues": has_issues,
    }
