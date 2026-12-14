from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..enums import AttemptStatus
from ..models import Attempt, Exam
from .core import expire_if_needed, utcnow
from .recording_pause import PAUSE_LIMIT


async def expire_due_attempts(
    db: AsyncSession,
    *,
    now: datetime | None = None,
    owner_id: UUID | None = None,
    organization_id: UUID | None = None,
    exam_id: UUID | None = None,
    apply: bool = False,
) -> dict:
    """Preview or finalize server-deadline attempts, including abandoned recording pauses.

    The query deliberately selects only attempts whose server deadline has passed
    or whose recording-recovery window has elapsed. Each transition is rechecked
    under the attempt row lock by expire_if_needed, so a concurrent resume/submit
    cannot be overwritten by a stale scheduler observation.
    """
    now = now or utcnow()
    due_condition = or_(
        and_(
            Attempt.paused_at.is_(None),
            Attempt.deadline_at.is_not(None),
            Attempt.deadline_at <= now,
        ),
        and_(
            Attempt.paused_at.is_not(None),
            Attempt.paused_at <= now - PAUSE_LIMIT,
        ),
    )
    stmt = select(Attempt).where(
        Attempt.status == AttemptStatus.IN_PROGRESS,
        due_condition,
    )
    if owner_id is not None or organization_id is not None:
        stmt = stmt.join(Exam, Exam.id == Attempt.exam_id)
        if organization_id is not None:
            stmt = stmt.where(Exam.organization_id == organization_id)
        else:
            stmt = stmt.where(Exam.created_by == owner_id)
    if exam_id is not None:
        stmt = stmt.where(Attempt.exam_id == exam_id)

    due = list((await db.scalars(stmt.order_by(Attempt.deadline_at, Attempt.id))).all())
    due_ids = [str(item.id) for item in due]
    transitioned: list[str] = []

    if apply:
        for attempt in due:
            refreshed = await expire_if_needed(db, attempt, now=now)
            if refreshed.status != AttemptStatus.IN_PROGRESS:
                transitioned.append(str(refreshed.id))

    return {
        "mode": "APPLIED" if apply else "DRY RUN",
        "checked_at": now.isoformat(),
        "due_count": len(due_ids),
        "due_attempt_ids": due_ids,
        "expired_count": len(transitioned),
        "expired_attempt_ids": transitioned,
    }
