from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import status

from ..enums import AttemptStatus
from ..errors import api_error
from ..models import Attempt

PAUSE_LIMIT = timedelta(seconds=120)


def pause_attempt(attempt: Attempt, now: datetime) -> bool:
    """Start a pause using server time. Preserve the first interruption timestamp."""
    if attempt.status != AttemptStatus.IN_PROGRESS or attempt.paused_at is not None:
        return False
    attempt.paused_at = now
    return True


def ensure_not_paused(attempt: Attempt) -> None:
    if attempt.paused_at is not None:
        raise api_error(
            "RECORDING_PAUSED",
            "Answers are paused until recording resumes.",
            status.HTTP_409_CONFLICT,
        )


def resume_attempt(attempt: Attempt, now: datetime) -> timedelta | None:
    if attempt.status != AttemptStatus.IN_PROGRESS or attempt.paused_at is None:
        return None
    gap = max(now - attempt.paused_at, timedelta(0))
    if attempt.deadline_at is not None:
        attempt.deadline_at += gap
    attempt.paused_at = None
    return gap


def effective_deadline(attempt: Attempt, now: datetime) -> datetime | None:
    if attempt.deadline_at is None:
        return None
    if attempt.paused_at is None:
        return attempt.deadline_at
    return attempt.deadline_at + max(now - attempt.paused_at, timedelta(0))


def expiry_status(attempt: Attempt, now: datetime) -> tuple[AttemptStatus, datetime] | None:
    if attempt.status != AttemptStatus.IN_PROGRESS:
        return None
    if attempt.paused_at is not None:
        pause_deadline = attempt.paused_at + PAUSE_LIMIT
        if now >= pause_deadline:
            return AttemptStatus.INTERRUPTED, pause_deadline
    deadline = effective_deadline(attempt, now)
    if deadline is not None and now >= deadline:
        return AttemptStatus.TIMED_OUT, now
    return None
