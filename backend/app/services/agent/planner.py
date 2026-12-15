"""Planner interface and the rule-based planner (Spec 08 §2-3).

The planner only chooses the next step from the goal and the trace so far. An LLMPlanner
(tool calling) can later implement the same Protocol without touching the runner or tools.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

from .tools import NO_DECISION, ToolResult, fa


class GoalKind(str, Enum):
    HIGH_SCORE_INCOMPLETE_REC = "HIGH_SCORE_INCOMPLETE_REC"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    TOP_SCORERS_TAB_SWITCH = "TOP_SCORERS_TAB_SWITCH"
    PENDING_DECISIONS = "PENDING_DECISIONS"


GOAL_LABELS_FA = {
    GoalKind.HIGH_SCORE_INCOMPLETE_REC: "نمره‌ی بالا ولی ضبط ناقص",
    GoalKind.NEEDS_REVIEW: "تلاش‌های نیازمند بازبینی",
    GoalKind.TOP_SCORERS_TAB_SWITCH: "نمره‌ی بالا همراه با خروج از تب",
    GoalKind.PENDING_DECISIONS: "تلاش‌های بدون تصمیم HR",
}


@dataclass(frozen=True)
class Goal:
    kind: GoalKind | None
    question: str


@dataclass
class Step:
    kind: str  # plan | act | observe | replan | finish
    text_fa: str
    tool: str | None = None
    args: dict[str, Any] | None = None
    row_count: int | None = None
    summary_fa: str | None = None
    result: ToolResult | None = field(default=None, repr=False, compare=False)


class PlannerFallback(Exception):
    """Raised by a model planner; the runner restarts the investigation with RuleBasedPlanner."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason  # short English code, e.g. "invalid_json", "timeout"


@dataclass(frozen=True)
class Finish:
    answer_fa: str
    picks: tuple[tuple[str, str], ...] = ()  # (attempt_id, reason_fa)
    supported: bool = True


class Planner(Protocol):
    name: str

    async def next_step(self, goal: Goal, trace: list[Step]) -> Step | Finish: ...


# --- goal classification (AC1) ---

def normalize(text: str) -> str:
    text = text.replace("‌", " ").replace("ي", "ی").replace("ك", "ک")
    return re.sub(r"\s+", " ", text).strip().lower()


def _has(q: str, *words: str) -> bool:
    return any(w in q for w in words)


def classify_goal(question: str) -> GoalKind | None:
    q = normalize(question)
    score = _has(q, "نمره", "امتیاز")
    high = _has(q, "بالا", "خوب", "عالی", "قوی")
    matches: list[GoalKind] = []

    if score and high and "ضبط" in q and _has(q, "ناقص", "قطع"):
        matches.append(GoalKind.HIGH_SCORE_INCOMPLETE_REC)

    tab = re.search(r"(?<!\w)تب(?!\w)", q) is not None or _has(q, "تعویض صفحه", "عوض کردن صفحه", "خروج از صفحه")
    if tab and score:
        matches.append(GoalKind.TOP_SCORERS_TAB_SWITCH)

    if _has(q, "بازبینی", "مشکوک", "بررسی کنم"):
        matches.append(GoalKind.NEEDS_REVIEW)

    if _has(q, "تصمیم", "بلاتکلیف", "ثبت نشده"):
        matches.append(GoalKind.PENDING_DECISIONS)

    # Never silently choose one intent when a pasted/combined prompt contains several.
    return matches[0] if len(matches) == 1 else None

# --- rule-based planner ---

UNSUPPORTED_FA = (
    "این بررسی پشتیبانی نمی‌شود. بررسی‌های مجاز: "
    + "؛ ".join(GOAL_LABELS_FA.values())
    + "."
)

HIGH_SCORE_PCT = 80
RELAXED_SCORE_PCT = 70
MAX_TIMELINES = 3
REVIEW_LIMIT = 5
REVIEW_WEIGHTS = {"Interrupted": 3, "incomplete_recording": 2, "per_event": 1, "max_event_points": 5}
REVIEW_WEIGHTS_FA = "وزن‌ها: وضعیت قطع‌شده +۳، ضبط ناقص +۲، هر رخداد +۱ (حداکثر +۵)"
FINISHED_STATUSES = ["Submitted", "Timed Out", "Interrupted"]


def _results(trace: list[Step]) -> list[ToolResult]:
    return [s.result for s in trace if s.kind == "observe" and s.result is not None]


def _act(tool: str, text_fa: str, **args: Any) -> Step:
    return Step("act", text_fa, tool=tool, args=args)


def _replanned(trace: list[Step]) -> bool:
    return any(s.kind == "replan" for s in trace)


def _pct(value: float | None) -> str:
    return "بدون نمره" if value is None else f"{fa(value)}٪"


class RuleBasedPlanner:
    """Chooses the next step with fixed rules; tools, loop and observations are real."""

    name = "rules"

    async def next_step(self, goal: Goal, trace: list[Step]) -> Step | Finish:
        return self.decide(goal, trace)

    def decide(self, goal: Goal, trace: list[Step]) -> Step | Finish:
        if goal.kind is None:
            return Finish(UNSUPPORTED_FA, supported=False)
        if not any(s.kind == "plan" for s in trace):
            return Step("plan", PLANS_FA[goal.kind])
        handler = {
            GoalKind.HIGH_SCORE_INCOMPLETE_REC: self._high_score_incomplete,
            GoalKind.NEEDS_REVIEW: self._needs_review,
            GoalKind.TOP_SCORERS_TAB_SWITCH: self._top_scorers_tab,
            GoalKind.PENDING_DECISIONS: self._pending,
        }[goal.kind]
        return handler(trace, _results(trace))

    # Scenario 1
    def _high_score_incomplete(self, trace: list[Step], r: list[ToolResult]) -> Step | Finish:
        if len(r) == 0:
            return _act("filter_attempts", f"فیلتر تلاش‌های با نمره‌ی دست‌کم {fa(HIGH_SCORE_PCT)}٪",
                        min_score_pct=HIGH_SCORE_PCT)
        if len(r) == 1:
            return _act("filter_attempts", "فیلتر تلاش‌های با ضبط ناقص", recording="ناقص")
        if len(r) == 2:
            return _act("intersect", "اشتراک دو فهرست", a_ids=r[0].ids, b_ids=r[1].ids)
        replanned = _replanned(trace)
        if not r[2].rows and not replanned:
            return Step("replan", f"اشتراک با آستانه‌ی {fa(HIGH_SCORE_PCT)}٪ خالی بود؛ "
                                  f"یک‌بار آستانه را به {fa(RELAXED_SCORE_PCT)}٪ پایین می‌آورم.")
        if replanned and len(r) == 3:
            return _act("filter_attempts", f"فیلتر دوباره با نمره‌ی دست‌کم {fa(RELAXED_SCORE_PCT)}٪",
                        min_score_pct=RELAXED_SCORE_PCT)
        if replanned and len(r) == 4:
            return _act("intersect", "اشتراک دوباره با فهرست ضبط ناقص", a_ids=r[3].ids, b_ids=r[1].ids)
        final = r[4] if replanned else r[2]
        threshold = RELAXED_SCORE_PCT if replanned else HIGH_SCORE_PCT
        done = {t.args["attempt_id"] for t in r if t.name == "attempt_timeline"}
        for attempt_id in final.ids[:MAX_TIMELINES]:
            if attempt_id not in done:
                return _act("attempt_timeline", "بررسی خط زمانی رخدادهای این تلاش", attempt_id=attempt_id)
        if not final.rows:
            return Finish(f"هیچ تلاشی با نمره‌ی دست‌کم {fa(threshold)}٪ و ضبط ناقص پیدا نشد.")
        timelines = {t.args["attempt_id"]: len(t.rows) for t in r if t.name == "attempt_timeline"}
        picks = tuple(
            (i, f"نمره‌ی دست‌کم {fa(threshold)}٪ و ضبط ناقص"
                + (f"؛ {fa(timelines[i])} رخداد در خط زمانی" if i in timelines else ""))
            for i in final.ids
        )
        answer = f"{fa(len(picks))} تلاش با نمره‌ی دست‌کم {fa(threshold)}٪ و ضبط ناقص پیدا شد."
        if replanned:
            answer += (f" چون با آستانه‌ی {fa(HIGH_SCORE_PCT)}٪ موردی نبود، آستانه یک‌بار "
                       f"به {fa(RELAXED_SCORE_PCT)}٪ کاهش یافت.")
        return Finish(answer, picks)

    # Scenario 2
    def _needs_review(self, trace: list[Step], r: list[ToolResult]) -> Step | Finish:
        if len(r) == 0:
            return _act("filter_attempts", "فیلتر تلاش‌های قطع‌شده", statuses=["Interrupted"])
        if len(r) == 1:
            return _act("top_by_events", f"{fa(REVIEW_LIMIT)} تلاش با بیشترین رخداد", limit=REVIEW_LIMIT)
        if len(r) == 2:
            return _act("filter_attempts", "فیلتر تلاش‌های با ضبط ناقص", recording="ناقص")
        replanned = _replanned(trace)
        ranked = rank_for_review([r[0], r[3] if replanned and len(r) > 3 else r[1], r[2]])
        if len(ranked) < 2 and not replanned:
            return Step("replan", "کمتر از دو مورد پیدا شد؛ فهرست بیشترین رخداد را به ۸ مورد گسترش می‌دهم.")
        if replanned and len(r) == 3:
            return _act("top_by_events", "۸ تلاش با بیشترین رخداد", limit=8)
        if not ranked:
            return Finish("موردی برای بازبینی پیدا نشد. " + REVIEW_WEIGHTS_FA + ".")
        top = ranked[:REVIEW_LIMIT]
        answer = (f"{fa(len(top))} تلاش برای بازبینی پیشنهاد می‌شود، به ترتیب امتیاز اولویت. "
                  + REVIEW_WEIGHTS_FA + ".")
        return Finish(answer, tuple((i, reason) for i, _, reason in top))

    # Scenario 3
    def _top_scorers_tab(self, trace: list[Step], r: list[ToolResult]) -> Step | Finish:
        if len(r) == 0:
            return _act("filter_attempts", f"فیلتر تلاش‌های با نمره‌ی دست‌کم {fa(HIGH_SCORE_PCT)}٪",
                        min_score_pct=HIGH_SCORE_PCT)
        if len(r) == 1:
            return _act("top_by_events", "تلاش‌های دارای خروج از تب", event_types=["TabHidden"], limit=20)
        if len(r) == 2:
            return _act("intersect", "اشتراک دو فهرست", a_ids=r[1].ids, b_ids=r[0].ids)
        counts = {row["attempt_id"]: row["event_count"] for row in r[1].rows}
        picks = tuple((i, f"نمره‌ی دست‌کم {fa(HIGH_SCORE_PCT)}٪ و {fa(counts[i])} بار خروج از تب") for i in r[2].ids)
        if not picks:
            return Finish(f"هیچ تلاشی با نمره‌ی دست‌کم {fa(HIGH_SCORE_PCT)}٪ خروج از تب ندارد.")
        return Finish(f"{fa(len(picks))} تلاش با نمره‌ی دست‌کم {fa(HIGH_SCORE_PCT)}٪ خروج از تب دارند؛ "
                      "به ترتیب تعداد خروج.", picks)

    # Scenario 4
    def _pending(self, trace: list[Step], r: list[ToolResult]) -> Step | Finish:
        if len(r) == 0:
            return _act("filter_attempts", "فیلتر تلاش‌های پایان‌یافته بدون تصمیم HR",
                        statuses=FINISHED_STATUSES, decision=NO_DECISION)
        rows = sorted(r[0].rows, key=lambda row: (row["score_pct"] is None, -(row["score_pct"] or 0)))
        if not rows:
            return Finish("همه‌ی تلاش‌های پایان‌یافته تصمیم HR دارند.")
        picks = tuple((row["attempt_id"], f"وضعیت {row['status']}، نمره {_pct(row['score_pct'])}، بدون تصمیم HR")
                      for row in rows)
        return Finish(f"{fa(len(picks))} تلاش پایان‌یافته هنوز تصمیم HR ندارند؛ به ترتیب نمره.", picks)


def rank_for_review(results: list[ToolResult]) -> list[tuple[str, int, str]]:
    """Union of the inputs, scored with the fixed REVIEW_WEIGHTS; highest first."""
    rows: dict[str, dict[str, Any]] = {}
    for result in results:
        for row in result.rows:
            rows.setdefault(row["attempt_id"], row)
    ranked = []
    for attempt_id, row in rows.items():
        parts, total = [], 0
        if row["status"] == "Interrupted":
            total += REVIEW_WEIGHTS["Interrupted"]
            parts.append("قطع‌شده +۳")
        if row["recording"] == "ناقص":
            total += REVIEW_WEIGHTS["incomplete_recording"]
            parts.append("ضبط ناقص +۲")
        events = min(row["event_total"] * REVIEW_WEIGHTS["per_event"], REVIEW_WEIGHTS["max_event_points"])
        if events:
            total += events
            parts.append(f"{fa(row['event_total'])} رخداد +{fa(events)}")
        if total:
            ranked.append((attempt_id, total, f"امتیاز اولویت {fa(total)}: " + "، ".join(parts)))
    ranked.sort(key=lambda item: (-item[1], item[0]))
    return ranked


PLANS_FA = {
    GoalKind.HIGH_SCORE_INCOMPLETE_REC: (
        f"برنامه: تلاش‌های با نمره‌ی دست‌کم {fa(HIGH_SCORE_PCT)}٪ را پیدا می‌کنم، تلاش‌های با ضبط ناقص را جدا می‌کنم، "
        f"اشتراکشان را می‌گیرم و خط زمانی حداکثر {fa(MAX_TIMELINES)} مورد را می‌بینم."
    ),
    GoalKind.NEEDS_REVIEW: (
        "برنامه: تلاش‌های قطع‌شده، پررخدادترین تلاش‌ها و تلاش‌های با ضبط ناقص را جمع می‌کنم "
        f"و با وزن‌های ثابت اولویت‌بندی می‌کنم ({fa(REVIEW_LIMIT)} مورد اول)."
    ),
    GoalKind.TOP_SCORERS_TAB_SWITCH: (
        f"برنامه: تلاش‌های با نمره‌ی دست‌کم {fa(HIGH_SCORE_PCT)}٪ و تلاش‌های دارای خروج از تب را پیدا می‌کنم "
        "و اشتراکشان را می‌گیرم."
    ),
    GoalKind.PENDING_DECISIONS: (
        "برنامه: تلاش‌های پایان‌یافته (تحویل، پایان زمان یا قطع) بدون تصمیم HR را پیدا و بر اساس نمره مرتب می‌کنم."
    ),
}
