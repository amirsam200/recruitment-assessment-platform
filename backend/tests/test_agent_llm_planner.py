"""Spec 09: LLM planner with validation, privacy filter, guards and rules fallback."""

import asyncio
import json
import logging

import httpx
import pytest

from app.config import get_settings
from app.services import ai
from app.services.agent import runner
from app.services.agent.llm_planner import LLMPlanner, make_planner
from app.services.agent.planner import RuleBasedPlanner
from app.services.agent.runner import run_investigation
from tests.agent_fixtures import attempt, snapshot

Q1 = "کدام داوطلب‌ها نمره‌ی خوب گرفتند ولی ضبطشان ناقص است؟"
Q4 = "کدام تلاش‌ها هنوز تصمیم ندارند؟"
FAKE_KEY = "sk-test-SECRET-planner-key-0123456789"
UUID_A = "11111111-2222-4333-8444-555555555555"
UUID_B = "66666666-7777-4888-9999-000000000000"


def run(coro):
    return asyncio.run(coro)


def private_snapshot():
    """Real-looking ids and names so AC3 can prove they never leave the server."""
    return snapshot(
        attempt(UUID_A, 90.0, recording="ناقص", events={"CameraStopped": 2}, name="زهرا رضایی zahra@example.com"),
        attempt(UUID_B, 60.0, events={"TabHidden": 1}, name="علی محمدی ali@example.com"),
    )


@pytest.fixture
def provider(monkeypatch):
    """Provider configured; replies are scripted; captured request bodies are returned."""
    monkeypatch.setattr(get_settings(), "AI_BASE_URL", "http://ai.test/v1")
    monkeypatch.setattr(get_settings(), "AI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "provider")
    monkeypatch.setattr(get_settings(), "AI_MODEL", "test-model")
    calls: list[dict] = []
    script: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        item = script.pop(0) if script else {"action": "finish", "answer_fa": "پایان.", "picks": []}
        if isinstance(item, Exception):
            raise item
        if isinstance(item, int):
            return httpx.Response(item)
        content = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(ai, "_transport", httpx.MockTransport(handler))
    return calls, script


@pytest.fixture
def no_provider(monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_BASE_URL", None)
    monkeypatch.setattr(get_settings(), "AI_API_KEY", None)
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "rules")


def call(tool, args=None, why="بررسی با ابزار"):
    return {"action": "call", "tool": tool, "args": args or {}, "why_fa": why}


def finish(answer, picks=()):
    return {"action": "finish", "answer_fa": answer, "picks": list(picks)}


# AC1
def test_no_key_uses_rules_and_matches_spec08(no_provider):
    planner = make_planner()
    assert isinstance(planner, RuleBasedPlanner)
    data = run(run_investigation(private_snapshot(), Q4, planner)).to_dict()
    baseline = run(run_investigation(private_snapshot(), Q4, RuleBasedPlanner())).to_dict()
    assert data == baseline
    assert data["planner"] == "rules" and data["model"] is None and data["fallback_reason"] is None


def test_engine_rules_with_key_still_uses_rules(provider, monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "rules")
    assert isinstance(make_planner(), RuleBasedPlanner)


def test_provider_engine_without_credentials_uses_rules(monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "provider")
    monkeypatch.setattr(get_settings(), "AI_BASE_URL", None)
    monkeypatch.setattr(get_settings(), "AI_API_KEY", None)
    assert isinstance(make_planner(), RuleBasedPlanner)


# AC2
def test_model_call_call_finish(provider):
    calls, script = provider
    script += [
        call("filter_attempts", {"min_score_pct": 80}, "اول نمره‌های ۸۰ به بالا"),
        call("filter_attempts", {"recording": "ناقص"}),
        call("intersect", {"a_ids": ["A1"], "b_ids": ["A1"]}),
        finish("۱ تلاش نمره‌ی بالا و ضبط ناقص دارد.", ["A1"]),
    ]
    planner = make_planner()
    assert isinstance(planner, LLMPlanner)
    data = run(run_investigation(private_snapshot(), Q1, planner)).to_dict()
    assert data["planner"] == "llm" and data["model"] == "test-model" and data["fallback_reason"] is None
    acts = [s for s in data["steps"] if s["kind"] == "act"]
    assert [a["tool"] for a in acts] == ["filter_attempts", "filter_attempts", "intersect"]
    assert acts[0]["args"] == {"min_score_pct": 80}
    assert data["answer_fa"] == "۱ تلاش نمره‌ی بالا و ضبط ناقص دارد."
    assert [e["attempt_id"] for e in data["evidence"]] == [UUID_A]  # ref mapped back by code
    assert data["evidence"][0]["candidate_name"].startswith("زهرا")  # HR sees it; the model never did
    assert len(calls) == 4


# AC3
def test_payload_has_no_names_emails_uuids_or_metadata(provider):
    calls, script = provider
    script += [call("filter_attempts", {}), call("attempt_timeline", {"attempt_id": "A1"}), finish("پایان.", ["A2"])]
    run(run_investigation(private_snapshot(), Q1, make_planner()))
    sent = json.dumps(calls, ensure_ascii=False)
    for secret in ("زهرا", "رضایی", "علی محمدی", "@example.com", UUID_A, UUID_B, "candidate_name", "metadata"):
        assert secret not in sent
    user = json.loads(calls[1]["messages"][1]["content"])
    row = user["trace"][0]["rows"][0]
    assert set(row) == {"ref", "status", "score_pct", "recording", "event_counts", "event_total", "gap_ms", "decision"}
    last = json.loads(calls[2]["messages"][1]["content"])
    assert last["trace"][1]["args"] == {"attempt_id": "A1"} and last["trace"][1]["rows"] == []


def test_hr_question_redacts_candidate_pii_before_provider_call(provider):
    calls, script = provider
    script.append(finish("پایان."))
    question = (Q1 + " درباره زهرا رضایی و علی محمدی، ایمیل zahra@example.com، "
                "شماره 09121234567 و شناسه 1234567890، شناسه فنی " + UUID_A)
    data = run(run_investigation(private_snapshot(), question, make_planner())).to_dict()
    sent = json.dumps(calls, ensure_ascii=False)
    for private_value in ("زهرا", "رضایی", "علی", "محمدی", "zahra@example.com",
                          "09121234567", "1234567890", UUID_A):
        assert private_value not in sent
    user = json.loads(calls[0]["messages"][1]["content"])
    assert user["goal"] == "HIGH_SCORE_INCOMPLETE_REC"
    assert "[اطلاعات حذف‌شده]" in user["question"]
    assert data["planner"] == "llm"


# AC4
@pytest.mark.parametrize("reply,reason", [
    ("not json at all", "invalid_json"),
    (call("delete_attempt", {"attempt_id": "A1"}), "unknown_tool"),
    (call("filter_attempts", {"min_score_pct": 150}), "bad_args"),
    (call("top_by_events", {"limit": 50}), "bad_args"),
    (call("attempt_timeline", {"attempt_id": "A9"}), "bad_args"),
    (call("attempt_timeline", {"attempt_id": UUID_A}), "bad_args"),
    (500, "http_error"),
    (httpx.ReadTimeout("slow"), "timeout"),
])
def test_failures_fall_back_to_rules(provider, reply, reason):
    _, script = provider
    script.append(reply)
    if reply == "not json at all":
        script.append("still not valid json")
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    baseline = run(run_investigation(private_snapshot(), Q4, RuleBasedPlanner())).to_dict()
    assert data["planner"] == "rules" and data["fallback_reason"] == reason and data["model"] is None
    assert data["answer_fa"] == baseline["answer_fa"] and data["evidence"] == baseline["evidence"]


def test_unknown_pick_falls_back(provider):
    _, script = provider
    script += [call("filter_attempts", {}), finish("پایان.", ["A7"])]
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert data["fallback_reason"] == "bad_args"


def test_budget_overrun_falls_back(provider, monkeypatch):
    monkeypatch.setattr(runner, "LLM_BUDGET_SECONDS", 0.05)

    async def slow_chat(system, user, timeout=15, **kwargs):
        await asyncio.sleep(1)
        return "{}"

    monkeypatch.setattr(ai, "_chat", slow_chat)
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert data["planner"] == "rules" and data["fallback_reason"] == "budget_exceeded"


def test_unsupported_question_makes_no_model_call(provider):
    calls, _ = provider
    data = run(run_investigation(private_snapshot(), "هوا امروز چطور است؟", make_planner())).to_dict()
    assert calls == []
    assert data["supported"] is False and data["planner"] == "rules" and data["fallback_reason"] is None


def test_agent_uses_its_own_timeout_setting(provider, monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_AGENT_TIMEOUT_SECONDS", 45.0)
    seen = []

    async def fake_chat(system, user, timeout=15, **kwargs):
        seen.append(timeout)
        return json.dumps(finish("پایان."))

    monkeypatch.setattr(ai, "_chat", fake_chat)
    run(run_investigation(private_snapshot(), Q4, make_planner()))
    assert seen == [15.0]  # configured values cannot exceed the Spec 09 per-call cap
    assert runner.LLM_BUDGET_SECONDS == 60


def test_event_summary_keeps_default_timeout(provider, monkeypatch):
    seen = []

    async def fake_chat(system, user, timeout=15, **kwargs):
        seen.append(timeout)
        return "خلاصه‌ی آزمایشی."

    monkeypatch.setattr(ai, "_chat", fake_chat)
    data = [{"type": "TabHidden", "started_at": "2026-12-06 12:30:00", "duration_ms": None}]
    run(ai.summarize_events_with_optional_provider(data))
    assert seen == [15]


def test_refs_in_answer_and_why_become_candidate_names(provider):
    _, script = provider
    script += [
        call("top_by_events", {"event_types": ["TabHidden"], "limit": 5}, "خروج از تب"),
        call("attempt_timeline", {"attempt_id": "A1"}, "خط زمانی A1 را می‌بینم"),
        finish("A2 بیشترین خروج از تب را دارد", ["A1"]),
    ]
    snap = snapshot(
        attempt(UUID_A, 60.0, events={"TabHidden": 1}, name="زهرا رضایی"),
        attempt(UUID_B, 90.0, events={"TabHidden": 4}, name="علی محمدی"),
    )
    data = run(run_investigation(snap, Q1, make_planner())).to_dict()
    assert data["planner"] == "llm" and data["fallback_reason"] is None
    # top_by_events orders by count: A1 = UUID_B (4 tab exits), A2 = UUID_A (1).
    assert data["answer_fa"] == "زهرا رضایی بیشترین خروج از تب را دارد"
    assert "A2" not in data["answer_fa"]
    timeline_step = [s for s in data["steps"] if s.get("tool") == "attempt_timeline"][0]
    assert timeline_step["text_fa"] == "خط زمانی علی محمدی را می‌بینم"


def test_unknown_ref_in_answer_falls_back(provider):
    _, script = provider
    script += [call("filter_attempts", {}), finish("A9 مورد اول است", ["A1"])]
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert data["fallback_reason"] == "bad_args" and "A9" not in data["answer_fa"]


def test_english_status_and_event_labels_become_persian(provider):
    _, script = provider
    script += [
        call("filter_attempts", {"statuses": ["Submitted"]}, "تلاش‌های Submitted"),
        finish("A1 وضعیت Submitted دارد و CameraStopped و Timed Out در فهرست نیست؛ TabHidden هم ندارد.", ["A1"]),
    ]
    data = run(run_investigation(private_snapshot(), Q1, make_planner())).to_dict()
    assert data["planner"] == "llm"
    answer = data["answer_fa"]
    for english in ("Submitted", "CameraStopped", "Timed Out", "TabHidden"):
        assert english not in answer
    assert "تحویل‌شده" in answer and "قطع دوربین" in answer and "پایان زمان" in answer and "خروج از تب آزمون" in answer
    act = [s for s in data["steps"] if s["kind"] == "act"][0]
    assert act["text_fa"] == "تلاش‌های تحویل‌شده" and act["args"] == {"statuses": ["Submitted"]}


def test_prompt_glossary_separates_review_from_decision():
    from app.services.agent.llm_planner import SYSTEM_PROMPT
    assert "NOT mean decision=\"NEEDS_REVIEW\"" in SYSTEM_PROMPT or 'NOT mean decision="NEEDS_REVIEW"' in SYSTEM_PROMPT
    assert "نیازمند بازبینی" in SYSTEM_PROMPT


# invalid_json hardening: tolerant parser and optional provider JSON mode
FINISH_JSON = json.dumps(finish("پایان."), ensure_ascii=False)


@pytest.mark.parametrize("wrapped", [
    "Here is my answer:\n" + FINISH_JSON + "\nHope this helps.",
    "```json\n" + FINISH_JSON + "\n```",
    "<think>I need {braces} and a plan.</think>\n" + FINISH_JSON,
    FINISH_JSON + FINISH_JSON + "\n\nWait — must output single JSON only." + FINISH_JSON,
])
def test_parser_takes_first_json_object(provider, wrapped):
    calls, script = provider
    script.append(wrapped)
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert data["planner"] == "llm" and data["fallback_reason"] is None
    assert data["answer_fa"] == "پایان." and len(calls) == 1


def test_braces_inside_strings_do_not_break_parser():
    from app.services.agent.llm_planner import first_json_object
    text = 'x {"action":"finish","answer_fa":"a } b { \\" c","picks":[]} y'
    assert json.loads(first_json_object(text))["answer_fa"] == 'a } b { " c'


def test_invalid_json_retries_once_then_falls_back(provider):
    calls, script = provider
    script += ["not json at all", "still not valid json"]
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    baseline = run(run_investigation(private_snapshot(), Q4, RuleBasedPlanner())).to_dict()
    assert data["planner"] == "rules" and data["fallback_reason"] == "invalid_json"
    assert data["answer_fa"] == baseline["answer_fa"]
    assert len(calls) == 2
    assert len(calls[1]["messages"]) == 3
    assert "JSON معتبر" in calls[1]["messages"][2]["content"]


def test_invalid_json_retry_can_recover_llm_planner(provider):
    calls, script = provider
    script += ["not json at all", finish("بررسی با برنامه‌ریزی مدل کامل شد.")]
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert data["planner"] == "llm" and data["fallback_reason"] is None
    assert data["answer_fa"] == "بررسی با برنامه‌ریزی مدل کامل شد."
    assert len(calls) == 2
    assert len(calls[1]["messages"]) == 3


def test_json_mode_off_sends_no_response_format(provider, monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_AGENT_JSON_MODE", False)
    calls, _ = provider
    run(run_investigation(private_snapshot(), Q4, make_planner()))
    assert calls and all("response_format" not in c for c in calls)


def test_agent_sends_json_object_mode(provider, monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_AGENT_JSON_MODE", True)
    calls, _ = provider
    run(run_investigation(private_snapshot(), Q4, make_planner()))
    assert calls[0]["response_format"] == {"type": "json_object"}


def test_rejected_response_format_falls_back_without_second_completion(provider, monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_AGENT_JSON_MODE", True)
    calls, script = provider
    script.append(400)
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert data["planner"] == "rules" and data["fallback_reason"] == "http_error"
    assert len(calls) == 1 and "response_format" in calls[0]


def test_event_summary_does_not_send_response_format(provider):
    calls, _ = provider
    data = [{"type": "TabHidden", "started_at": "2026-12-06 12:30:00", "duration_ms": None}]
    run(ai.summarize_events_with_optional_provider(data))
    assert calls and all("response_format" not in c for c in calls)


def _three_attempts():
    # Tool numbers: 3 rows, scores 90/60/75, zero events and gaps; no "2" or "4" anywhere.
    return snapshot(attempt(UUID_A, 90.0), attempt(UUID_B, 60.0),
                    attempt("99999999-8888-4777-8666-555555555555", 75.0))


def test_pick_count_is_an_allowed_number(provider):
    _, script = provider
    script += [call("filter_attempts", {}), finish("۲ تلاش برای بازبینی انتخاب شد.", ["A1", "A3", "A1"])]
    data = run(run_investigation(_three_attempts(), Q4, make_planner())).to_dict()
    assert data["planner"] == "llm" and data["fallback_reason"] is None
    assert data["answer_fa"] == "۲ تلاش برای بازبینی انتخاب شد."
    assert len(data["evidence"]) == 2


def test_wrong_pick_count_is_still_invented(provider):
    _, script = provider
    script += [call("filter_attempts", {}), finish("۴ تلاش برای بازبینی انتخاب شد.", ["A1", "A3"])]
    data = run(run_investigation(_three_attempts(), Q4, make_planner())).to_dict()
    assert data["fallback_reason"] == "invented_number"


# AC5
@pytest.mark.parametrize("answer,reason", [
    ("این داوطلب متقلب است.", "verdict_text"),
    ("۷ تلاش بدون تصمیم هستند.", "invented_number"),
    ("12 attempts are pending.", "invented_number"),
])
def test_guard_replaces_verdict_or_invented_number(provider, answer, reason):
    _, script = provider
    script += [call("filter_attempts", {"decision": "ثبت‌نشده"}), finish(answer, ["A1"])]
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    baseline = run(run_investigation(private_snapshot(), Q4, RuleBasedPlanner())).to_dict()
    assert data["fallback_reason"] == reason
    assert data["answer_fa"] == baseline["answer_fa"]
    assert answer not in json.dumps(data, ensure_ascii=False)


def test_no_decision_filter_accepts_space_variant(provider):
    _, script = provider
    script += [call("filter_attempts", {"decision": "ثبت نشده"}), finish("۱ تلاش بدون تصمیم HR پیدا شد.", ["A1"])]
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert data["planner"] == "llm"
    assert data["fallback_reason"] is None
    act_step = next(step for step in data["steps"] if step.get("tool") == "filter_attempts")
    assert act_step["args"] == {"decision": "ثبت‌نشده"}


def test_numbers_from_tool_results_are_allowed(provider):
    _, script = provider
    script += [call("filter_attempts", {"decision": "ثبت‌نشده"}), finish("۲ تلاش؛ بیشترین نمره ۹۰٪.", ["A1", "A2"])]
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert data["planner"] == "llm" and data["answer_fa"] == "۲ تلاش؛ بیشترین نمره ۹۰٪."


def test_why_fa_with_verdict_falls_back(provider):
    _, script = provider
    script.append(call("score_stats", {}, "دنبال متقلب می‌گردیم"))
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert data["fallback_reason"] == "verdict_text"


# AC6
def test_api_key_never_in_logs_or_response(provider, caplog):
    _, script = provider
    script += [500]
    caplog.set_level(logging.DEBUG)
    data = run(run_investigation(private_snapshot(), Q4, make_planner())).to_dict()
    assert FAKE_KEY not in caplog.text
    assert FAKE_KEY not in json.dumps(data, ensure_ascii=False)
    assert "fell back" in caplog.text  # the fallback itself is logged, by reason code only
