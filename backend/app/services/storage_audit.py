from __future__ import annotations

from pathlib import Path
from typing import Iterable


def audit_recording_storage(root: Path, recordings: Iterable[object]) -> dict:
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

    final_bytes = sum(path.stat().st_size for path in final_files)
    has_issues = bool(
        missing_files or missing_storage_keys or invalid_storage_keys
        or orphan_final_files or orphan_chunk_dirs or stale_chunk_dirs
    )
    return {
        "root": str(root),
        "recording_rows": len(rows),
        "referenced_files_missing": missing_files,
        "recordings_missing_storage_keys": missing_storage_keys,
        "invalid_storage_keys": invalid_storage_keys,
        "orphan_final_files": orphan_final_files,
        "pending_chunk_directories": pending_chunk_dirs,
        "orphan_chunk_directories": orphan_chunk_dirs,
        "stale_chunk_directories": stale_chunk_dirs,
        "final_file_count": len(final_files),
        "final_file_bytes": final_bytes,
        "pending_chunk_bytes": chunk_bytes_total,
        "has_issues": has_issues,
    }
