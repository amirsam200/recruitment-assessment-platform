from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..enums import RecordingStatus
from ..models import Recording
from .storage import get_storage, run_storage


async def cleanup_completed_recording_chunks(
    db: AsyncSession,
    *,
    apply: bool = False,
    batch_size: int = 200,
) -> dict:
    """Remove only resumable chunks whose COMPLETE recording has a durable final object.

    The operation is safe to retry. It never deletes final recording objects or
    chunks for RECORDING/INCOMPLETE/INTERRUPTED rows, and skips COMPLETE rows
    whose final object is missing.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    storage = get_storage()
    report = {
        "mode": "APPLIED" if apply else "DRY RUN",
        "recordings_scanned": 0,
        "recordings_with_chunks": 0,
        "recordings_would_be_cleaned": 0,
        "recordings_cleaned": 0,
        "recordings_skipped_missing_final": 0,
        "chunk_bytes_would_be_removed": 0,
        "chunk_bytes_removed": 0,
    }

    offset = 0
    while True:
        statement = (
            select(Recording)
            .where(
                Recording.status == RecordingStatus.COMPLETE,
                Recording.storage_key.is_not(None),
            )
            .order_by(Recording.id)
            .offset(offset)
            .limit(batch_size)
        )
        result = await db.scalars(statement)
        rows = result.all()
        report["recordings_scanned"] += len(rows)

        for recording in rows:
            pending_bytes = await run_storage(
                storage.recording_chunk_bytes, recording.id
            )
            if pending_bytes <= 0:
                continue

            report["recordings_with_chunks"] += 1
            exists = await run_storage(
                storage.recording_exists, recording.storage_key
            )
            if not exists:
                report["recordings_skipped_missing_final"] += 1
                continue

            report["recordings_would_be_cleaned"] += 1
            report["chunk_bytes_would_be_removed"] += pending_bytes
            if apply:
                await run_storage(storage.cleanup_recording_chunks, recording.id)
                remaining = await run_storage(
                    storage.recording_chunk_bytes, recording.id
                )
                if remaining:
                    raise RuntimeError(
                        f"Chunk cleanup incomplete for recording {recording.id}: "
                        f"{remaining} bytes remain"
                    )
                report["recordings_cleaned"] += 1
                report["chunk_bytes_removed"] += pending_bytes

        if len(rows) < batch_size:
            break
        offset += len(rows)

    return report
