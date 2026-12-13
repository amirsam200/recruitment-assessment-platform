from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import secrets
import shutil

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import Answer, Attempt, Candidate, CandidateLink, Event, Exam, Recording


RETENTION_DAYS = 90
ANONYMIZED_FIRST_NAME = "داوطلب"
ANONYMIZED_LAST_NAME = "ناشناس"


def retention_cutoff(now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return current - timedelta(days=RETENTION_DAYS)


def recording_file_path(storage_root: Path, storage_key: str | None) -> Path | None:
    if not storage_key:
        return None
    root = storage_root.resolve()
    key = Path(storage_key)
    if key.is_absolute():
        raise ValueError("Recording storage key must be relative")
    path = (root / key).resolve()
    if root not in path.parents:
        raise ValueError("Recording storage key escapes the configured storage root")
    return path


def delete_recording_artifacts(storage_root: Path, recording: Recording) -> None:
    """Delete one recording and its resumable chunks, safely beneath storage_root."""
    path = recording_file_path(storage_root, recording.storage_key)
    if path is not None:
        path.unlink(missing_ok=True)

    root = storage_root.resolve()
    chunk_dir = (root / ".recording-chunks" / str(recording.id)).resolve()
    chunk_root = (root / ".recording-chunks").resolve()
    if root not in chunk_root.parents or chunk_root not in chunk_dir.parents:
        raise ValueError("Recording chunk path escapes the configured storage root")
    if chunk_dir.exists():
        shutil.rmtree(chunk_dir)


async def cleanup_expired_data(
    db: AsyncSession,
    *,
    now: datetime | None = None,
    apply: bool = False,
) -> dict[str, int | bool | list[str]]:
    """Apply DD-14 retention by exam link_end_at; safe to rerun after partial failure.

    Files are removed before their rows. If the DB transaction later fails, a
    retry tolerates already-missing files and completes the database cleanup.
    Scores, max scores, attempt history, question snapshots, and HR decisions
    are deliberately preserved. Candidate names are replaced with generic
    anonymous labels; email and phone are removed.
    """
    cutoff = retention_cutoff(now)
    exam_ids = list((await db.scalars(
        select(Exam.id).where(Exam.link_end_at <= cutoff).order_by(Exam.link_end_at)
    )).all())

    totals: dict[str, int | bool | list[str]] = {
        "dry_run": not apply,
        "eligible_exams": len(exam_ids),
        "eligible_exam_ids": [str(item) for item in exam_ids],
        "attempts": 0,
        "recordings": 0,
        "answers": 0,
        "events": 0,
        "candidates": 0,
        "candidate_links": 0,
        "deleted_files": 0,
        "anonymized_candidates": 0,
    }
    storage_root = Path(get_settings().RECORDINGS_DIR)

    for exam_id in exam_ids:
        attempts = list((await db.scalars(
            select(Attempt).where(Attempt.exam_id == exam_id).with_for_update()
        )).all())
        attempt_ids = [item.id for item in attempts]
        recordings = []
        if attempt_ids:
            recordings = list((await db.scalars(
                select(Recording).where(Recording.attempt_id.in_(attempt_ids)).with_for_update()
            )).all())

        candidates = list((await db.scalars(
            select(Candidate).where(Candidate.exam_id == exam_id).with_for_update()
        )).all())
        links = list((await db.scalars(
            select(CandidateLink).where(CandidateLink.exam_id == exam_id).with_for_update()
        )).all())

        answer_count = event_count = 0
        if attempt_ids:
            answer_count = len((await db.scalars(
                select(Answer.id).where(Answer.attempt_id.in_(attempt_ids))
            )).all())
            event_count = len((await db.scalars(
                select(Event.id).where(Event.attempt_id.in_(attempt_ids))
            )).all())

        totals["attempts"] = int(totals["attempts"]) + len(attempts)
        totals["recordings"] = int(totals["recordings"]) + len(recordings)
        totals["answers"] = int(totals["answers"]) + answer_count
        totals["events"] = int(totals["events"]) + event_count
        totals["candidates"] = int(totals["candidates"]) + len(candidates)

        if not apply:
            continue

        for recording in recordings:
            delete_recording_artifacts(storage_root, recording)
            totals["deleted_files"] = int(totals["deleted_files"]) + 1

        if attempt_ids:
            await db.execute(delete(Answer).where(Answer.attempt_id.in_(attempt_ids)))
            await db.execute(delete(Event).where(Event.attempt_id.in_(attempt_ids)))
            await db.execute(delete(Recording).where(Recording.attempt_id.in_(attempt_ids)))

        await db.execute(
            update(Candidate)
            .where(Candidate.exam_id == exam_id)
            .values(
                first_name=ANONYMIZED_FIRST_NAME,
                last_name=ANONYMIZED_LAST_NAME,
                email=None,
                phone=None,
            )
        )
        totals["anonymized_candidates"] = int(totals["anonymized_candidates"]) + len(candidates)

        for link in links:
            # Remove the recoverable invitation secret and invalidate any old URL.
            link.token_encrypted = None
            link.token_hash = secrets.token_hex(32)
            link.failed_attempts = 0
            link.locked_until = None

        await db.commit()

    if not apply:
        await db.rollback()
    return totals
