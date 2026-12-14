from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..enums import AttemptStatus, RecordingStatus
from ..errors import api_error
from ..models import Answer, Attempt, AttemptQuestion, Question, Recording
from .recording_pause import expiry_status


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_attempt_active(attempt: Attempt, now: datetime | None = None) -> None:
    if attempt.status != AttemptStatus.IN_PROGRESS:
        raise api_error("ATTEMPT_NOT_ACTIVE", "The attempt is not in progress.")
    if attempt.deadline_at and (now or utcnow()) >= attempt.deadline_at:
        raise api_error("ATTEMPT_TIMED_OUT", "The attempt deadline has passed.")


async def load_attempt_graph(db: AsyncSession, attempt_id: UUID) -> Attempt | None:
    result = await db.execute(
        select(Attempt)
        .where(Attempt.id == attempt_id)
        .options(
            selectinload(Attempt.attempt_questions).selectinload(AttemptQuestion.question).selectinload(Question.options),
            selectinload(Attempt.answers),
            selectinload(Attempt.recordings),
            selectinload(Attempt.events),
            selectinload(Attempt.decision),
            selectinload(Attempt.candidate),
            selectinload(Attempt.exam),
        )
    )
    return result.scalar_one_or_none()


async def calculate_score(db: AsyncSession, attempt: Attempt) -> tuple[Decimal, Decimal]:
    result = await db.execute(
        select(AttemptQuestion, Question)
        .join(Question, Question.id == AttemptQuestion.question_id)
        .where(AttemptQuestion.attempt_id == attempt.id)
        .order_by(AttemptQuestion.position)
    )
    rows = result.all()
    answer_result = await db.execute(select(Answer).where(Answer.attempt_id == attempt.id))
    answers = {a.question_id: a for a in answer_result.scalars().all()}

    score = Decimal("0")
    max_score = Decimal("0")
    for aq, question in rows:
        max_score += question.score
        answer = answers.get(question.id)
        if answer and answer.option_id == question.correct_option_id:
            score += question.score
    return score, max_score


def close_open_recordings(recordings: list[Recording], ended_at: datetime) -> None:
    """Close abandoned recording sessions without claiming their files are complete."""
    for recording in recordings:
        if recording.status == RecordingStatus.RECORDING:
            recording.status = RecordingStatus.INCOMPLETE
            recording.is_complete = False
            recording.ended_at = ended_at


async def finalize_attempt(
    db: AsyncSession, attempt: Attempt, status: AttemptStatus, now: datetime | None = None
) -> Attempt:
    now = now or utcnow()
    score, max_score = await calculate_score(db, attempt)
    attempt.score = score
    attempt.max_score = max_score
    attempt.status = status
    attempt.finished_at = now

    recordings = list((await db.scalars(
        select(Recording).where(Recording.attempt_id == attempt.id).with_for_update()
    )).all())
    close_open_recordings(recordings, now)
    if recordings:
        incomplete = any(r.status != RecordingStatus.COMPLETE or not r.is_complete for r in recordings)
        attempt.recording_status = RecordingStatus.INCOMPLETE if incomplete else RecordingStatus.COMPLETE
    await db.flush()
    return attempt


async def expire_if_needed(
    db: AsyncSession, attempt: Attempt, now: datetime | None = None
) -> Attempt:
    # Serialize lazy expiry against answer, pause/resume and submit transitions.
    locked = await db.scalar(
        select(Attempt)
        .where(Attempt.id == attempt.id)
        .options(
            selectinload(Attempt.attempt_questions).selectinload(AttemptQuestion.question).selectinload(Question.options),
            selectinload(Attempt.answers),
            selectinload(Attempt.recordings),
            selectinload(Attempt.events),
            selectinload(Attempt.decision),
            selectinload(Attempt.candidate),
            selectinload(Attempt.exam),
        )
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    attempt = locked or attempt
    expired = expiry_status(attempt, now or utcnow())
    if expired:
        final_status, finished_at = expired
        await finalize_attempt(db, attempt, final_status, now=finished_at)
        if final_status == AttemptStatus.INTERRUPTED:
            attempt.recording_status = RecordingStatus.INCOMPLETE
        await db.commit()
    return attempt
