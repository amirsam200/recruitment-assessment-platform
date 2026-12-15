from dataclasses import fields, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from app.enums import AttemptStatus, EventType, HRDecisionValue, RecordingStatus
from app.models import Attempt, Candidate, Event, HRDecision
from app.services.agent import tools
from app.services.agent.snapshot import AttemptSnap, EventSnap, ExamSnapshot, snapshot_attempt
from tests.agent_fixtures import demo_snapshot

FORBIDDEN_FIELD_WORDS = ("question", "answer", "option", "correct", "key", "text", "email", "phone")


def test_snapshot_dataclasses_have_no_text_fields():  # AC6
    for cls in (AttemptSnap, EventSnap, ExamSnapshot):
        for f in fields(cls):
            assert not any(w in f.name.lower() for w in FORBIDDEN_FIELD_WORDS), (cls.__name__, f.name)


def test_snapshot_attempt_from_orm_rows():
    started = datetime(2026, 12, 13, 6, 0, tzinfo=timezone.utc)
    attempt = Attempt(
        id=uuid4(), status=AttemptStatus.SUBMITTED, score=Decimal("7.00"), max_score=Decimal("10.00"),
        recording_status=RecordingStatus.INCOMPLETE, started_at=started, finished_at=started + timedelta(minutes=20),
    )
    attempt.candidate = Candidate(first_name="نمونه", last_name="یک")
    attempt.events = [
        Event(type=EventType.TAB_HIDDEN, started_at=started + timedelta(minutes=1)),
        Event(type=EventType.TAB_HIDDEN, started_at=started + timedelta(minutes=2)),
        Event(type=EventType.RECORDING_RESUMED, started_at=started + timedelta(minutes=5), duration_ms=4000),
    ]
    attempt.decision = HRDecision(decision=HRDecisionValue.NEEDS_REVIEW)

    snap = snapshot_attempt(attempt, Decimal("10"))

    assert snap.status == "Submitted"
    assert snap.score_pct == 70.0
    assert snap.recording == "ناقص"
    assert snap.event_counts == {"TabHidden": 2, "RecordingGap": 1}
    assert snap.event_total == 3
    assert snap.gap_ms == 4000
    assert snap.decision == "NEEDS_REVIEW"
    assert snap.candidate_name == "نمونه یک"


def test_unscored_attempt_has_no_pct():
    attempt = Attempt(id=uuid4(), status=AttemptStatus.IN_PROGRESS, score=Decimal("3"), recording_status=None)
    attempt.candidate = Candidate(first_name="a", last_name="b")
    attempt.events = []
    attempt.decision = None
    snap = snapshot_attempt(attempt, Decimal("10"))
    assert snap.score_pct is None
    assert snap.recording == "ندارد"


def test_filter_attempts_by_score_recording_status_and_decision():
    snap = demo_snapshot()
    assert tools.filter_attempts(snap, min_score_pct=80).ids == ["a1", "a2", "a8"]
    assert tools.filter_attempts(snap, recording="ناقص").ids == ["a3", "a4", "a5"]
    assert tools.filter_attempts(snap, statuses=["Interrupted"]).ids == ["a5"]
    pending = tools.filter_attempts(snap, statuses=["Submitted", "Timed Out", "Interrupted"], decision=tools.NO_DECISION)
    assert "a8" not in pending.ids and "a9" not in pending.ids
    assert tools.filter_attempts(snap, decision="ACCEPT").ids == ["a8"]
    assert tools.filter_attempts(snap, max_score_pct=40).ids == ["a5", "a7"]


def test_top_by_events_counts_and_type_filter():
    snap = demo_snapshot()
    top = tools.top_by_events(snap, limit=2)
    assert [r["attempt_id"] for r in top.rows] == ["a2", "a6"]
    assert top.rows[0]["event_count"] == 6
    tab = tools.top_by_events(snap, event_types=["TabHidden"])
    assert tab.ids == ["a2", "a6"]
    assert tools.top_by_events(snap, event_types=["PasteAttempt"]).rows == []


def test_score_stats_and_intersect_and_timeline():
    snap = demo_snapshot()
    stats = tools.score_stats(snap).rows[0]
    assert stats["count"] == 8 and stats["max_pct"] == 95.0 and stats["min_pct"] == 30.0
    assert tools.intersect(["a1", "a2", "a3"], ["a3", "a1"]).ids == ["a1", "a3"]
    timeline = tools.attempt_timeline(snap, "a3")
    assert [r["type"] for r in timeline.rows] == ["CameraStopped", "RecordingGap"]
    assert set(timeline.rows[0]) == {"type", "label_fa", "time_tehran", "duration_ms"}
    assert timeline.rows[0]["time_tehran"] == "2026-12-13 09:30:00"  # UTC+03:30

 
def test_timeline_uses_persian_labels_for_camera_presence_events():
    snap = demo_snapshot()
    attempt = snap.attempts[0]
    started = datetime(2026, 12, 13, 6, 0, tzinfo=timezone.utc)
    updated = replace(
        attempt,
        events=(
            EventSnap("PersonNotDetected", started, 12000),
            EventSnap("PersonDetected", started + timedelta(seconds=12), None),
        ),
    )
    timeline = tools.attempt_timeline(ExamSnapshot(snap.exam_id, (updated,)), attempt.attempt_id)
    assert [row["label_fa"] for row in timeline.rows] == [
        "عدم تشخیص انسان در تصویر",
        "تشخیص مجدد حضور انسان",
    ]
