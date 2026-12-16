import asyncio
import json
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest

from app.config import get_settings
from app.enums import EventType
from app.models import Event
from app.services import ai
from app.services.events import FORBIDDEN_METADATA_TERMS

UTC_10 = datetime(2026, 12, 6, 10, 0, 0, tzinfo=timezone.utc)  # 13:30 Tehran
UTC_9 = datetime(2026, 12, 6, 9, 0, 0, tzinfo=timezone.utc)  # 12:30 Tehran


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def no_provider(monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_BASE_URL", None)
    monkeypatch.setattr(get_settings(), "AI_API_KEY", None)
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "rules")


@pytest.fixture
def provider(monkeypatch):
    """Configured provider whose HTTP calls go to a MockTransport; returns the captured requests."""
    monkeypatch.setattr(get_settings(), "AI_BASE_URL", "http://ai.test/v1")
    monkeypatch.setattr(get_settings(), "AI_API_KEY", "test-key")
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "provider")
    calls: list[dict] = []
    state = {"reply": "خلاصه‌ی آزمایشی.", "status": 200}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        if state["status"] != 200:
            return httpx.Response(state["status"])
        return httpx.Response(200, json={"choices": [{"message": {"content": state["reply"]}}]})

    monkeypatch.setattr(ai, "_transport", httpx.MockTransport(handler))
    return calls, state


def event(t: EventType, at: datetime, ms: int | None = None, meta: dict | None = None) -> Event:
    return Event(id=uuid4(), type=t, started_at=at, duration_ms=ms, event_metadata=meta)


# AC1: only type / Tehran time / duration, sorted
def test_summary_input_has_three_keys_tehran_time_and_order():
    events = [
        event(EventType.COPY, UTC_10, meta={"answer": "secret"}),
        event(EventType.RECORDING_RESUMED, UTC_9, ms=5000),
    ]
    data = ai.build_event_summary_input(events)
    assert data == [
        {"type": "RecordingGap", "started_at": "2026-12-06 12:30:00", "duration_ms": 5000},
        {"type": "CopyAttempt", "started_at": "2026-12-06 13:30:00", "duration_ms": None},
    ]


# AC2: no events -> fixed sentence, no network
def test_no_events_needs_no_model(provider):
    calls, _ = provider
    assert run(ai.summarize_events_with_optional_provider([])) == (True, ai.NO_EVENTS_SUMMARY, None)
    assert calls == []


# AC3: provider missing or failing -> unavailable with Persian message
def test_provider_not_configured_uses_deterministic_rules(no_provider):
    data = ai.build_event_summary_input([event(EventType.TAB_HIDDEN, UTC_10)])
    available, summary, reason = run(ai.summarize_events_with_optional_provider(data))
    assert available is True and reason is None
    assert "خروج از تب آزمون" in summary
    assert "اثبات‌کننده تخلف نیستند" in summary


def test_provider_engine_without_credentials_uses_deterministic_rules(monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "provider")
    monkeypatch.setattr(get_settings(), "AI_BASE_URL", None)
    monkeypatch.setattr(get_settings(), "AI_API_KEY", None)
    data = ai.build_event_summary_input([event(EventType.TAB_HIDDEN, UTC_10)])
    available, summary, reason = run(ai.summarize_events_with_optional_provider(data))
    assert available is True and reason is None
    assert "خروج از تب آزمون" in summary


def test_provider_error_falls_back_to_rules(provider):
    _, state = provider
    state["status"] = 500
    data = ai.build_event_summary_input([event(EventType.TAB_HIDDEN, UTC_10)])
    available, summary, reason = run(ai.summarize_events_with_optional_provider(data))
    assert available is True and reason is None
    assert "خروج از تب آزمون" in summary


def test_provider_success(provider):
    calls, state = provider
    state["reply"] = "ساعت ۱۳:۳۰ یک TabHidden ثبت شد؛ این فقط نشانه‌ی بازبینی است."
    data = ai.build_event_summary_input([event(EventType.TAB_HIDDEN, UTC_10)])
    assert run(ai.summarize_events_with_optional_provider(data)) == (True, state["reply"], None)
    assert len(calls) == 1


# AC4: template sentence for each intent, with the same numbers
@pytest.mark.parametrize(
    "intent, result, expected_parts",
    [
        ("STATUS_COUNT", {"counts_by_status": {"SUBMITTED": 3, "TIMED_OUT": 1}}, ["Submitted: 3", "Timed Out: 1"]),
        ("SCORE_STATS", {"count": 4, "mean": 2.5, "min": 1.0, "max": 4.0}, ["4 تلاش", "2.5", "کمترین 1", "بیشترین 4"]),
        ("MOST_EVENTS", {"attempts": [{"attempt_id": "a1", "event_count": 7}, {"attempt_id": "a2", "event_count": 2}]},
         ["a1", "7 رخداد", "2 تلاش"]),
        ("INCOMPLETE_RECORDINGS",
         {"attempts": [{"attempt_id": "a1", "type": "CAMERA", "status": "INCOMPLETE"},
                       {"attempt_id": "a1", "type": "SCREEN", "status": "INCOMPLETE"}]},
         ["1 تلاش", "2 قطعه"]),
    ],
)
def test_template_answer_uses_result_numbers(intent, result, expected_parts):
    text = ai.template_answer(intent, result)
    for part in expected_parts:
        assert part in text


@pytest.mark.parametrize(
    "intent, empty",
    [("STATUS_COUNT", {"counts_by_status": {}}), ("SCORE_STATS", {"count": 0, "mean": None, "min": None, "max": None}),
     ("MOST_EVENTS", {"attempts": []}), ("INCOMPLETE_RECORDINGS", {"attempts": []})],
)
def test_template_answer_for_empty_results(intent, empty):
    assert ai.template_answer(intent, empty)


# AC5: model answer, or template on model error
def _fixed_compute(monkeypatch, result):
    async def fake(db, exam_id, intent):
        return result
    monkeypatch.setattr(ai, "_compute", fake)


def test_query_report_uses_model_answer(provider, monkeypatch):
    calls, state = provider
    state["reply"] = "۳ تلاش ثبت شده است."
    _fixed_compute(monkeypatch, {"counts_by_status": {"SUBMITTED": 3}})
    out = run(ai.query_report(None, uuid4(), "تعداد وضعیت‌ها؟"))
    assert out["answer"] == state["reply"] and out["answer_source"] == "model"
    assert out["result"] == {"counts_by_status": {"SUBMITTED": 3}}


@pytest.mark.parametrize(
    "reply",
    [
        "۹۹ تلاش ثبت شده است.",
        "این داوطلب متقلب است؛ ۳ تلاش ثبت شده است.",
        "The candidate tried to cheat.",
    ],
)
def test_query_report_rejects_unsafe_model_answer(provider, monkeypatch, reply):
    _, state = provider
    state["reply"] = reply
    _fixed_compute(monkeypatch, {"counts_by_status": {"SUBMITTED": 3}})
    out = run(ai.query_report(None, uuid4(), "تعداد وضعیت‌ها؟"))
    assert out["answer_source"] == "template"
    assert "Submitted: 3" in out["answer"]


def test_report_answer_guard_accepts_persian_digits_and_exact_identifier():
    assert ai.report_answer_is_safe(
        "۳ تلاش با شناسه 123 ثبت شده است.",
        {"count": 3, "attempt_id": "123"},
    )


def test_report_answer_guard_does_not_treat_identifier_digits_as_counts():
    assert not ai.report_answer_is_safe(
        "۱۲۳ تلاش ثبت شده است.",
        {"count": 3, "attempt_id": "123"},
    )


def test_report_answer_guard_rejects_numbers_found_only_inside_uuid():
    assert not ai.report_answer_is_safe(
        "۱۷ تلاش دارای رخداد هستند.",
        {"attempts": [{"attempt_id": "00000000-0000-0000-0000-000000000017"}]},
    )


def test_report_answer_guard_accepts_numeric_format_equivalence():
    assert ai.report_answer_is_safe(
        "میانگین ۴ است.",
        {"mean": 4.0},
    )


def test_query_report_falls_back_to_template_on_model_error(provider, monkeypatch):
    _, state = provider
    state["status"] = 503
    _fixed_compute(monkeypatch, {"counts_by_status": {"SUBMITTED": 3}})
    out = run(ai.query_report(None, uuid4(), "تعداد وضعیت‌ها؟"))
    assert out["answer_source"] == "template" and "Submitted: 3" in out["answer"]


def test_query_report_without_provider_uses_template(no_provider, monkeypatch):
    _fixed_compute(monkeypatch, {"counts_by_status": {"SUBMITTED": 3}})
    out = run(ai.query_report(None, uuid4(), "تعداد وضعیت‌ها؟"))
    assert out["answer_source"] == "template"


# AC6 (criterion 17): unsupported question -> no numbers
@pytest.mark.parametrize(
    "question",
    ["تعداد ضبط ناقص", "تعداد رکورد ناقص", "چند ضبط ناقص داریم؟"],
)
def test_incomplete_recording_intent_precedes_generic_count(question):
    assert ai.classify_intent(question) == "INCOMPLETE_RECORDINGS"


def test_status_count_intent_remains_available():
    assert ai.classify_intent("تعداد وضعیت‌ها") == "STATUS_COUNT"


@pytest.mark.parametrize("question", ["تعداد ضبط‌ها", "وضعیت ضبط‌ها", "recording status"])
def test_generic_recording_questions_are_not_misclassified(question):
    assert ai.classify_intent(question) is None


def test_incomplete_recording_intent_accepts_zwnj_and_plain_spacing():
    assert ai.classify_intent("تعداد ضبط‌های ناقص") == "INCOMPLETE_RECORDINGS"
    assert ai.classify_intent("تعداد ضبط های ناقص") == "INCOMPLETE_RECORDINGS"


def test_unsupported_question(no_provider):
    out = run(ai.query_report(None, uuid4(), "برایم یک تحلیل آزاد از شخصیت داوطلب بده"))
    assert out["supported"] is False and out["result"] is None and out["answer"] is None
    assert out["reason"] == "خارج از گزارش‌های پشتیبانی‌شده"


# AC7: nothing forbidden in the payload sent to the model
def test_model_payload_has_no_forbidden_data(provider):
    calls, _ = provider
    meta = {"answer": "SECRET-ANSWER", "question_text": "SECRET-Q", "email": "ali@example.com",
            "name": "علی رضایی", "phone": "09120000000", "token": "SECRET-TOKEN"}
    data = ai.build_event_summary_input([event(EventType.PASTE, UTC_10, meta=meta)])
    run(ai.summarize_events_with_optional_provider(data))
    sent = json.dumps(calls[0], ensure_ascii=False).lower()
    for term in FORBIDDEN_METADATA_TERMS | {"email", "phone", "name"}:
        assert term not in sent, term
    for value in meta.values():
        assert value.lower() not in sent


# AC9 (criterion 16): output guard
@pytest.mark.parametrize(
    "reply",
    ["داوطلب تقلب کرده است.", "این داوطلب متقلب است.", "The candidate tried to cheat.",
     "ابتدا CopyAttempt و سپس TabHidden ثبت شد."],  # CopyAttempt was not in the input
)
def test_unsafe_summary_is_discarded(provider, reply):
    _, state = provider
    state["reply"] = reply
    data = ai.build_event_summary_input([event(EventType.TAB_HIDDEN, UTC_10)])
    available, summary, reason = run(ai.summarize_events_with_optional_provider(data))
    assert available is True and reason is None
    assert "خروج از تب آزمون" in summary


def test_guard_keeps_names_that_were_in_the_input():
    assert ai.summary_is_safe("یک TabHidden ثبت شد؛ نشانه‌ی بازبینی است نه تقلب.", {"TabHidden"})


def test_guard_rejects_persian_label_for_event_missing_from_input():
    assert not ai.summary_is_safe(
        "قطع دوربین در ساعت ۱۳:۳۰ ثبت شد.",
        {"TabHidden"},
    )


def test_guard_accepts_persian_label_for_event_present_in_input():
    assert ai.summary_is_safe(
        "قطع دوربین در ساعت ۱۳:۳۰ ثبت شد.",
        {"CameraStopped"},
    )


def test_provider_summary_with_unprovided_persian_event_falls_back_to_rules(provider):
    _, state = provider
    state["reply"] = "خروج از تب آزمون و قطع دوربین ثبت شده است."
    data = ai.build_event_summary_input([event(EventType.TAB_HIDDEN, UTC_10)])
    available, summary, reason = run(ai.summarize_events_with_optional_provider(data))
    assert available is True and reason is None
    assert "خروج از تب آزمون" in summary
    assert "قطع دوربین" not in summary




def test_rule_summary_is_factual_and_bounded(no_provider):
    data = [
        {"type": "CameraStopped", "started_at": "2026-12-06 13:30:00", "duration_ms": None},
        {"type": "RecordingGap", "started_at": "2026-12-06 13:30:18", "duration_ms": 18000},
        {"type": "TabHidden", "started_at": "2026-12-06 13:31:00", "duration_ms": None},
    ]
    summary = ai.summarize_events_with_rules(data)
    assert "۳ رخداد" in summary
    assert "قطع دوربین" in summary
    assert "ازسرگیری ضبط" in summary
    assert "۱۸ ثانیه" in summary
    assert "خروج از تب آزمون" in summary
    assert "اثبات‌کننده تخلف نیستند" in summary


def test_rule_summary_empty_events():
    assert ai.summarize_events_with_rules([]) == ai.NO_EVENTS_SUMMARY
