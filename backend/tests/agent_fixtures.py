"""Hand-built ExamSnapshots for the pure agent tests (Spec 08 AC2)."""

from datetime import datetime, timedelta, timezone

from app.services.agent.snapshot import AttemptSnap, EventSnap, ExamSnapshot

T0 = datetime(2026, 12, 13, 6, 0, tzinfo=timezone.utc)


def attempt(attempt_id, pct, status="Submitted", recording="کامل", events=None, decision=None, name=None):
    events = events or {}
    snaps = []
    for i, (kind, n) in enumerate(events.items()):
        snaps += [EventSnap(kind, T0 + timedelta(minutes=i, seconds=s), None) for s in range(n)]
    return AttemptSnap(
        attempt_id=attempt_id,
        candidate_name=name or f"نمونه {attempt_id}",
        status=status,
        score=None if pct is None else pct / 10,
        max_score=10.0,
        score_pct=pct,
        recording=recording,
        event_counts=dict(events),
        event_total=sum(events.values()),
        gap_ms=0,
        decision=decision,
        events=tuple(snaps),
    )


def snapshot(*attempts):
    return ExamSnapshot("exam-1", tuple(attempts))


def demo_snapshot():
    """Every scenario returns something; scenario 1 needs its 70% replan."""
    return snapshot(
        attempt("a1", 90.0),
        attempt("a2", 85.0, events={"TabHidden": 6}),
        attempt("a3", 75.0, recording="ناقص", events={"CameraStopped": 1, "RecordingGap": 1}),
        attempt("a4", 70.0, recording="ناقص", events={"ScreenShareStopped": 1}),
        attempt("a5", 40.0, status="Interrupted", recording="ناقص", events={"CameraStopped": 2}),
        attempt("a6", 50.0, events={"TabHidden": 3, "CopyAttempt": 1}),
        attempt("a7", 30.0, status="Timed Out"),
        attempt("a8", 95.0, decision="ACCEPT"),
        attempt("a9", None, status="In Progress"),
    )
