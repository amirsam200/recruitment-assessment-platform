"""Read-once, text-free view of an exam's attempts for the investigator agent (Spec 08 §3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...models import Attempt, Question
from ..excel_export import EVENT_NAMES, NO_SCORE, RECORDING_LABELS, STATUS_LABELS, gap_intervals, merge_intervals


@dataclass(frozen=True)
class EventSnap:
    type: str  # section 8 name, e.g. "TabHidden"
    started_at: datetime
    duration_ms: int | None


@dataclass(frozen=True)
class AttemptSnap:
    # AC6: no question, answer, option or answer-key text lives here.
    attempt_id: str
    candidate_name: str  # shown to HR only
    status: str  # section 6.2 label, e.g. "Submitted"
    score: float | None
    max_score: float | None
    score_pct: float | None
    recording: str  # "کامل" / "ناقص" / "ندارد"
    event_counts: dict[str, int]
    event_total: int
    gap_ms: int
    decision: str | None  # HRDecisionValue value, None = not recorded
    events: tuple[EventSnap, ...] = ()


@dataclass(frozen=True)
class ExamSnapshot:
    exam_id: str
    attempts: tuple[AttemptSnap, ...]

    def get(self, attempt_id: str) -> AttemptSnap | None:
        return next((a for a in self.attempts if a.attempt_id == attempt_id), None)


def _num(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def snapshot_attempt(attempt: Attempt, exam_max: Decimal | None) -> AttemptSnap:
    scored = attempt.status not in NO_SCORE
    score = _num(attempt.score) if scored else None
    max_score = _num(attempt.max_score if attempt.max_score is not None else exam_max)
    pct = round(score / max_score * 100, 1) if score is not None and max_score else None
    events = tuple(
        EventSnap(EVENT_NAMES[e.type], e.started_at, e.duration_ms)
        for e in sorted(attempt.events, key=lambda e: e.started_at)
    )
    counts: dict[str, int] = {}
    for e in events:
        counts[e.type] = counts.get(e.type, 0) + 1
    gap = sum(((end - start).total_seconds() for start, end in merge_intervals(gap_intervals(attempt))), 0.0)
    candidate = attempt.candidate
    return AttemptSnap(
        attempt_id=str(attempt.id),
        candidate_name=f"{candidate.first_name} {candidate.last_name}".strip() if candidate else "",
        status=STATUS_LABELS[attempt.status],
        score=score,
        max_score=max_score,
        score_pct=pct,
        recording=RECORDING_LABELS[attempt.recording_status],
        event_counts=counts,
        event_total=len(events),
        gap_ms=int(gap * 1000),
        decision=attempt.decision.decision.value if attempt.decision else None,
        events=events,
    )


async def load_exam_snapshot(db: AsyncSession, exam_id: UUID) -> ExamSnapshot:
    exam_max = await db.scalar(select(func.sum(Question.score)).where(Question.exam_id == exam_id))
    result = await db.execute(
        select(Attempt)
        .where(Attempt.exam_id == exam_id)
        .options(selectinload(Attempt.candidate), selectinload(Attempt.events), selectinload(Attempt.decision))
    )
    attempts = result.scalars().all()
    return ExamSnapshot(str(exam_id), tuple(snapshot_attempt(a, exam_max) for a in attempts))
