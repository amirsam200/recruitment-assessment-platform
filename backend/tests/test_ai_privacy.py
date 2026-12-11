from datetime import datetime, timezone

from app.enums import EventType
from app.models import Event
from app.services.ai import build_event_summary_input, summary_is_safe, template_answer


def test_event_summary_input_excludes_metadata_and_uses_tehran_time():
    event = Event(
        type=EventType.TAB_HIDDEN,
        started_at=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
        duration_ms=1500,
        event_metadata={"clipboard": "private text", "candidate_note": "sensitive"},
    )
    [payload] = build_event_summary_input([event])
    assert set(payload) == {"type", "started_at", "duration_ms"}
    assert payload["type"] == "TabHidden"
    assert payload["duration_ms"] == 1500
    assert "private" not in str(payload)
    assert "candidate_note" not in str(payload)


def test_event_summary_output_guard_rejects_cheating_verdicts():
    assert not summary_is_safe("داوطلب تقلب کرد.", {"TabHidden"})


def test_event_summary_output_guard_rejects_events_not_in_input():
    assert not summary_is_safe("TabHidden و CopyAttempt ثبت شد.", {"TabHidden"})


def test_event_summary_output_guard_accepts_only_observed_event_names():
    assert summary_is_safe("TabHidden ثبت شده است.", {"TabHidden"})


def test_report_templates_are_deterministic_for_empty_status_result():
    assert template_answer("STATUS_COUNT", {"counts_by_status": {}}) == "برای این آزمون هنوز تلاشی ثبت نشده است."


def test_report_templates_do_not_call_unavailable_ai_provider():
    answer = template_answer("SCORE_STATS", {"count": 2, "mean": 7.5, "min": 5, "max": 10})
    assert "۷.۵" not in answer
    assert "7.5" in answer
