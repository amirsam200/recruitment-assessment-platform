import asyncio
import re

import pytest

from app.services.agent.planner import Finish, GoalKind, RuleBasedPlanner, Step, classify_goal
from app.services.agent.runner import DISCLAIMER_FA, GUARD_FALLBACK_FA, STEP_LIMIT_FA, has_verdict, run_investigation
from tests.agent_fixtures import attempt, demo_snapshot, snapshot

Q1 = "کدام داوطلب‌ها نمره‌ی خوب گرفتند ولی ضبطشان ناقص است؟"
Q2 = "کدام تلاش‌ها نیاز به بازبینی دارند؟"
Q3 = "کدام نفرات نمره بالا دارند ولی زیاد تب را عوض کردند؟"
Q4 = "کدام تلاش‌ها هنوز تصمیم ندارند؟"
def run(coro):
    return asyncio.run(coro)


DIGITS = re.compile(r"[0-9۰-۹٠-٩]")


def kinds(result):
    return [s.kind for s in result.steps]


@pytest.mark.parametrize("question,expected", [
    (Q1, GoalKind.HIGH_SCORE_INCOMPLETE_REC),
    ("نمره بالا و ضبط قطع شده", GoalKind.HIGH_SCORE_INCOMPLETE_REC),
    ("امتیاز عالی اما ضبط‌های ناقص", GoalKind.HIGH_SCORE_INCOMPLETE_REC),
    (Q2, GoalKind.NEEDS_REVIEW),
    ("موارد مشکوک را نشان بده", GoalKind.NEEDS_REVIEW),
    ("کدام را اول بررسی کنم؟", GoalKind.NEEDS_REVIEW),
    (Q3, GoalKind.TOP_SCORERS_TAB_SWITCH),
    ("نمره خوب و تعویض صفحه", GoalKind.TOP_SCORERS_TAB_SWITCH),
    (Q4, GoalKind.PENDING_DECISIONS),
    ("پرونده‌های بلاتکلیف", GoalKind.PENDING_DECISIONS),
    ("تلاش‌های ثبت‌نشده", GoalKind.PENDING_DECISIONS),
])
def test_classify_goal_persian_phrases(question, expected):  # AC1
    assert classify_goal(question) == expected


@pytest.mark.parametrize("question", [
    "کدام داوطلب رتبه نمره بالایی دارد؟",
    "رتبه‌بندی نمره‌های بالا را نشان بده",
])
def test_classify_goal_does_not_confuse_rank_with_tab(question):
    assert classify_goal(question) is None


def test_classify_goal_recognizes_standalone_tab_word():
    assert classify_goal("کدام نمره بالا دارند و از تب خارج شدند؟") == GoalKind.TOP_SCORERS_TAB_SWITCH


def test_classify_goal_rejects_multiple_combined_sample_prompts():
    combined = Q1 + Q2 + Q3 + Q4
    assert classify_goal(combined) is None


@pytest.mark.parametrize("question", ["هوا امروز چطور است؟", "یک تحلیل شخصیت از داوطلب بده", "میانگین نمره چقدر است؟",
                                      "مرتبط با تبدیل واحد"])
def test_classify_goal_unrelated_is_none(question):  # AC1
    assert classify_goal(question) is None


def test_scenario1_without_replan():  # AC2
    snap = snapshot(attempt("h1", 85.0, recording="ناقص", events={"CameraStopped": 1}), attempt("h2", 90.0))
    result = run(run_investigation(snap, Q1, RuleBasedPlanner()))
    assert kinds(result) == ["plan", "act", "observe", "act", "observe", "act", "observe", "act", "observe", "finish"]
    assert [s.tool for s in result.steps if s.kind == "act"] == [
        "filter_attempts", "filter_attempts", "intersect", "attempt_timeline"]
    assert [e["attempt_id"] for e in result.evidence] == ["h1"]


def test_scenario1_replans_to_70_when_80_is_empty():  # AC2 + AC3
    result = run(run_investigation(demo_snapshot(), Q1, RuleBasedPlanner()))
    assert kinds(result) == ["plan"] + ["act", "observe"] * 3 + ["replan"] + ["act", "observe"] * 4 + ["finish"]
    replan = next(s for s in result.steps if s.kind == "replan")
    assert "۸۰٪" in replan.text_fa and "۷۰٪" in replan.text_fa and "خالی" in replan.text_fa
    acts = [s for s in result.steps if s.kind == "act"]
    assert acts[3].args == {"min_score_pct": 70}
    assert [a.args["attempt_id"] for a in acts if a.tool == "attempt_timeline"] == ["a3", "a4"]
    assert [e["attempt_id"] for e in result.evidence] == ["a3", "a4"]
    assert "۷۰٪" in result.answer_fa


def test_scenario1_timelines_capped_at_three():
    snap = snapshot(*[attempt(f"h{i}", 90.0, recording="ناقص") for i in range(5)])
    result = run(run_investigation(snap, Q1, RuleBasedPlanner()))
    assert sum(1 for s in result.steps if s.tool == "attempt_timeline") == 3
    assert len(result.evidence) == 5


def test_scenario2_ranks_with_visible_weights():  # AC2
    result = run(run_investigation(demo_snapshot(), Q2, RuleBasedPlanner()))
    assert kinds(result) == ["plan"] + ["act", "observe"] * 3 + ["finish"]
    assert [e["attempt_id"] for e in result.evidence] == ["a5", "a2", "a3", "a6", "a4"]
    assert "وزن‌ها" in result.answer_fa
    assert "+۳" in result.evidence[0]["reason_fa"]


def test_scenario2_replans_when_fewer_than_two():  # AC2
    snap = snapshot(attempt("x", 90.0), attempt("y", 50.0, status="Interrupted"))
    result = run(run_investigation(snap, Q2, RuleBasedPlanner()))
    assert "replan" in kinds(result)
    acts = [s for s in result.steps if s.kind == "act"]
    assert acts[-1].tool == "top_by_events" and acts[-1].args["limit"] == 8
    assert [e["attempt_id"] for e in result.evidence] == ["y"]


def test_scenario3_top_scorers_with_tab_switch():  # AC2
    result = run(run_investigation(demo_snapshot(), Q3, RuleBasedPlanner()))
    assert kinds(result) == ["plan"] + ["act", "observe"] * 3 + ["finish"]
    assert [e["attempt_id"] for e in result.evidence] == ["a2"]
    assert "۶" in result.evidence[0]["reason_fa"]


def test_scenario4_pending_decisions_sorted_by_score():  # AC2
    result = run(run_investigation(demo_snapshot(), Q4, RuleBasedPlanner()))
    assert kinds(result) == ["plan", "act", "observe", "finish"]
    assert [e["attempt_id"] for e in result.evidence] == ["a1", "a2", "a3", "a4", "a6", "a5", "a7"]
    assert all(e["decision"] is None for e in result.evidence)


def test_evidence_preserves_existing_hr_decision():
    snap = snapshot(attempt("pending", 85.0, recording="ناقص", decision=None),
                    attempt("reviewed", 90.0, recording="ناقص", decision="NEEDS_REVIEW"))
    result = run(run_investigation(snap, Q1, RuleBasedPlanner()))
    decisions = {row["attempt_id"]: row["decision"] for row in result.evidence}
    assert decisions == {"pending": None, "reviewed": "NEEDS_REVIEW"}


def test_unsupported_question_has_no_numbers():  # AC4
    result = run(run_investigation(demo_snapshot(), "یک تحلیل شخصیت از داوطلب بده", RuleBasedPlanner()))
    assert result.supported is False
    assert result.goal is None
    assert result.evidence == []
    assert kinds(result) == ["finish"]
    assert "پشتیبانی نمی‌شود" in result.answer_fa
    assert not DIGITS.search(result.answer_fa)


@pytest.mark.parametrize("question", [Q1, Q2, Q3, Q4, "سؤال بی‌ربط"])
def test_outputs_have_no_verdict_and_always_disclaimer(question):  # AC5
    data = run(run_investigation(demo_snapshot(), question, RuleBasedPlanner())).to_dict()
    assert data["planner"] == "rules"
    assert data["disclaimer_fa"] == DISCLAIMER_FA
    texts = [data["answer_fa"], data["disclaimer_fa"]]
    texts += [s.get("text_fa", "") + s.get("summary_fa", "") for s in data["steps"]]
    texts += [e["reason_fa"] for e in data["evidence"]]
    assert not any(has_verdict(t) for t in texts)


class _VerdictPlanner:
    name = "rules"

    async def next_step(self, goal, trace):
        return Finish("این داوطلب متقلب است", (("a1", "fraud"),))


def test_guard_replaces_verdict_text():  # AC5
    result = run(run_investigation(demo_snapshot(), Q4, _VerdictPlanner()))
    assert result.answer_fa == GUARD_FALLBACK_FA
    assert result.evidence[0]["reason_fa"] == GUARD_FALLBACK_FA


class _EndlessPlanner:
    name = "rules"

    async def next_step(self, goal, trace):
        return Step("act", "یک قدم دیگر", tool="score_stats", args={})


def test_step_limit_stops_safely():
    result = run(run_investigation(demo_snapshot(), Q4, _EndlessPlanner(), max_steps=3))
    assert sum(1 for s in result.steps if s.kind == "act") == 3
    assert result.steps[-1].kind == "finish"
    assert result.answer_fa == STEP_LIMIT_FA
    assert result.evidence == []


class _UnknownToolPlanner:
    name = "rules"

    async def next_step(self, goal, trace):
        return Step("act", "ابزار نامعتبر", tool="delete_attempt", args={"attempt_id": "a1"})


def test_unknown_tool_fails_closed_without_evidence():
    result = run(run_investigation(demo_snapshot(), Q4, _UnknownToolPlanner()))
    assert result.steps[-1].kind == "finish"
    assert result.answer_fa == STEP_LIMIT_FA
    assert result.evidence == []
