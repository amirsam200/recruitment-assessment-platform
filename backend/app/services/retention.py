from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import secrets

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Answer, Attempt, AttemptQuestion, Candidate, CandidateLink, CandidateProfile, Event, Exam, Recording
from .storage import LocalFilesystemStorage, get_storage, run_storage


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


def delete_recording_artifacts(storage_root: Path, recording: Recording) -> int:
    """Compatibility wrapper for local retention tests and maintenance scripts."""
    return LocalFilesystemStorage(storage_root, storage_root).delete_recording_artifacts(recording)


async def cleanup_expired_data(
    db: AsyncSession,
    *,
    now: datetime | None = None,
    apply: bool = False,
) -> dict[str, int | bool | list[str]]:
    """Apply DD-14 retention by exam link_end_at; safe to rerun after partial failure.

    Files are removed before their rows. If the DB transaction later fails, a
    retry tolerates already-missing files and completes the database cleanup.
    Only the attempt identity/status/scores, anonymous candidate linkage, and
    latest HR decision remain. Answers, events, recordings, question-order
    snapshots, transient timing/session/consent/preflight metadata, and
    candidate contact details are removed. Candidate names are replaced with
    generic anonymous labels.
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
        "attempt_questions": 0,
        "events": 0,
        "candidates": 0,
        "candidate_links": 0,
        "deleted_files": 0,
        "anonymized_candidates": 0,
        "eligible_candidate_profiles": 0,
        "anonymized_candidate_profiles": 0,
    }
    storage = get_storage()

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

        answer_count = question_snapshot_count = event_count = 0
        if attempt_ids:
            answer_count = len((await db.scalars(
                select(Answer.id).where(Answer.attempt_id.in_(attempt_ids))
            )).all())
            question_snapshot_count = len((await db.scalars(
                select(AttemptQuestion.id).where(AttemptQuestion.attempt_id.in_(attempt_ids))
            )).all())
            event_count = len((await db.scalars(
                select(Event.id).where(Event.attempt_id.in_(attempt_ids))
            )).all())

        totals["attempts"] = int(totals["attempts"]) + len(attempts)
        totals["recordings"] = int(totals["recordings"]) + len(recordings)
        totals["answers"] = int(totals["answers"]) + answer_count
        totals["attempt_questions"] = int(totals["attempt_questions"]) + question_snapshot_count
        totals["events"] = int(totals["events"]) + event_count
        totals["candidates"] = int(totals["candidates"]) + len(candidates)
        totals["candidate_links"] = int(totals["candidate_links"]) + len(links)

        if not apply:
            continue

        for recording in recordings:
            removed = await run_storage(storage.delete_recording_artifacts, recording)
            totals["deleted_files"] = int(totals["deleted_files"]) + removed

        if attempt_ids:
            await db.execute(delete(Answer).where(Answer.attempt_id.in_(attempt_ids)))
            await db.execute(delete(AttemptQuestion).where(AttemptQuestion.attempt_id.in_(attempt_ids)))
            await db.execute(delete(Event).where(Event.attempt_id.in_(attempt_ids)))
            await db.execute(delete(Recording).where(Recording.attempt_id.in_(attempt_ids)))
            # NFR-09 retains only attempt ID, status, score/max score and the
            # latest HR decision. Clear transient and identifying attempt data.
            await db.execute(
                update(Attempt)
                .where(Attempt.id.in_(attempt_ids))
                .values(
                    started_at=None,
                    deadline_at=None,
                    paused_at=None,
                    active_session_id=None,
                    session_seen_at=None,
                    finished_at=None,
                    current_question_index=0,
                    consent_accepted=False,
                    consent_version=None,
                    consent_accepted_at=None,
                    preflight=None,
                    recording_status=None,
                )
            )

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

    # Retain a reusable profile until 90 days after the latest linked exam
    # expires. Profiles never assigned to an exam age from their last update.
    latest_exam_end = (
        select(func.max(Exam.link_end_at))
        .select_from(Candidate)
        .join(Exam, Exam.id == Candidate.exam_id)
        .where(Candidate.profile_id == CandidateProfile.id)
        .scalar_subquery()
    )
    eligible_profile_ids = list((await db.scalars(
        select(CandidateProfile.id).where(
            CandidateProfile.anonymized_at.is_(None),
            or_(
                and_(latest_exam_end.is_not(None), latest_exam_end <= cutoff),
                and_(latest_exam_end.is_(None), CandidateProfile.updated_at <= cutoff),
            ),
        )
    )).all())
    totals["eligible_candidate_profiles"] = len(eligible_profile_ids)
    if apply and eligible_profile_ids:
        await db.execute(
            update(CandidateProfile)
            .where(CandidateProfile.id.in_(eligible_profile_ids))
            .values(
                first_name=ANONYMIZED_FIRST_NAME,
                last_name=ANONYMIZED_LAST_NAME,
                email=None,
                phone=None,
                is_active=False,
                anonymized_at=func.now(),
            )
        )
        totals["anonymized_candidate_profiles"] = len(eligible_profile_ids)
        await db.commit()

    if not apply:
        await db.rollback()
    return totals
