"""Content-blind operational activity for technical support (Spec 10, NFR-08).

Counts only: attempt status changes, incomplete/interrupted recordings and the seven
operational event types. No organization, exam, candidate, score, decision, content,
token, recording path or event metadata is read into the response.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..enums import AttemptStatus, EventType, RecordingStatus
from ..models import Attempt, Event, Recording

ACTIVITY_ATTEMPT_STATUSES = (
    AttemptStatus.IN_PROGRESS,
    AttemptStatus.SUBMITTED,
    AttemptStatus.TIMED_OUT,
    AttemptStatus.INTERRUPTED,
    AttemptStatus.CANCELLED,
)
ACTIVITY_RECORDING_STATUSES = (RecordingStatus.INCOMPLETE, RecordingStatus.INTERRUPTED)
OPERATIONAL_EVENT_TYPES = (
    EventType.CAMERA_INTERRUPTED,
    EventType.SCREEN_INTERRUPTED,
    EventType.RECORDING_RESUMED,
    EventType.NETWORK_OFFLINE,
    EventType.NETWORK_ONLINE,
    EventType.REENTERED,
    EventType.CONCURRENT_SESSION_BLOCKED,
)
RECENT_LIMIT = 50


def _changed_in_window(since: datetime):
    """Raw DB status; the status changed at finished_at (terminal) or started_at (in progress)."""
    return or_(
        and_(Attempt.status == AttemptStatus.IN_PROGRESS, Attempt.started_at >= since),
        and_(Attempt.status != AttemptStatus.IN_PROGRESS, Attempt.finished_at >= since),
    )


async def support_activity(db: AsyncSession, hours: int, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(hours=hours)
    in_window = _changed_in_window(since)

    attempt_rows = await db.execute(
        select(Attempt.status, func.count())
        .where(Attempt.status.in_(ACTIVITY_ATTEMPT_STATUSES), in_window)
        .group_by(Attempt.status)
    )
    attempts = {s.value: 0 for s in ACTIVITY_ATTEMPT_STATUSES}
    for status, count in attempt_rows.all():
        attempts[AttemptStatus(status).value] = count

    recording_rows = await db.execute(
        select(Recording.status, func.count())
        .join(Attempt, Attempt.id == Recording.attempt_id)
        .where(Recording.status.in_(ACTIVITY_RECORDING_STATUSES), in_window)
        .group_by(Recording.status)
    )
    recordings = {s.value: 0 for s in ACTIVITY_RECORDING_STATUSES}
    for status, count in recording_rows.all():
        recordings[RecordingStatus(status).value] = count

    event_window = and_(Event.type.in_(OPERATIONAL_EVENT_TYPES), Event.started_at >= since)
    event_rows = await db.execute(select(Event.type, func.count()).where(event_window).group_by(Event.type))
    events = {t.value: 0 for t in OPERATIONAL_EVENT_TYPES}
    for event_type, count in event_rows.all():
        events[EventType(event_type).value] = count

    recent_rows = await db.execute(
        select(Event.started_at, Event.type, Event.attempt_id)
        .where(event_window)
        .order_by(Event.started_at.desc(), Event.id)
        .limit(RECENT_LIMIT)
    )
    recent = [
        {"occurred_at": started_at, "type": EventType(event_type).value, "attempt_ref": str(attempt_id)[:8]}
        for started_at, event_type, attempt_id in recent_rows.all()
    ]
    return {
        "window_hours": hours,
        "checked_at": now,
        "attempts_by_status": attempts,
        "recordings_by_status": recordings,
        "operational_event_counts": events,
        "recent": recent,
    }
