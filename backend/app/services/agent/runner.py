"""The investigation loop (Spec 08 §3): plan -> act -> observe -> replan -> finish. Pure; no DB, no writes."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from ..ai import VERDICT_TERMS
from ..ai_usage import investigator_usage_context
from . import tools
from .planner import Finish, Goal, Planner, PlannerFallback, RuleBasedPlanner, Step, classify_goal
from .snapshot import ExamSnapshot

DISCLAIMER_FA = "این فهرست پیشنهاد بازبینی است، نه حکم. رخداد نشانه‌ی بازبینی است نه اثبات تقلب؛ تصمیم با HR است."
STEP_LIMIT_FA = "بررسی به سقف قدم‌ها رسید و برای ایمنی متوقف شد؛ نتیجه‌ی ناتمام نمایش داده نمی‌شود."
GUARD_FALLBACK_FA = "متن تولیدشده با قواعد ایمنی سازگار نبود و نمایش داده نمی‌شود."
LLM_BUDGET_SECONDS = 60  # Spec 09 hard cap for the whole model-planned investigation

logger = logging.getLogger("okala.agent")

TOOLS: dict[str, Callable[..., tools.ToolResult]] = {
    "filter_attempts": tools.filter_attempts,
    "top_by_events": tools.top_by_events,
    "score_stats": tools.score_stats,
    "attempt_timeline": tools.attempt_timeline,
    "intersect": lambda snapshot, a_ids, b_ids: tools.intersect(a_ids, b_ids),
}


@dataclass
class Investigation:
    planner: str
    goal: str | None
    supported: bool
    steps: list[Step]
    answer_fa: str
    evidence: list[dict[str, Any]] = field(default_factory=list)
    disclaimer_fa: str = DISCLAIMER_FA
    model: str | None = None
    fallback_reason: str | None = None
    usage_run_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "planner": self.planner,
            "model": self.model,
            "fallback_reason": self.fallback_reason,
            "usage_run_id": self.usage_run_id,
            "goal": self.goal,
            "supported": self.supported,
            "steps": [
                {k: v for k, v in {
                    "kind": s.kind, "text_fa": s.text_fa, "tool": s.tool, "args": s.args,
                    "row_count": s.row_count, "summary_fa": s.summary_fa,
                }.items() if v is not None}
                for s in self.steps
            ],
            "answer_fa": self.answer_fa,
            "evidence": self.evidence,
            "disclaimer_fa": self.disclaimer_fa,
        }


def has_verdict(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in VERDICT_TERMS)


def _safe(text: str) -> str:
    return GUARD_FALLBACK_FA if has_verdict(text) else text


def _evidence(snapshot: ExamSnapshot, picks: tuple[tuple[str, str], ...]) -> list[dict[str, Any]]:
    rows = []
    for attempt_id, reason in picks:
        a = snapshot.get(attempt_id)
        if a is None:
            continue
        rows.append({
            "attempt_id": a.attempt_id,
            "candidate_name": a.candidate_name,
            "score_pct": a.score_pct,
            "status": a.status,
            "recording": a.recording,
            "event_count": a.event_total,
            "decision": a.decision,
            "reason_fa": _safe(reason),
        })
    return rows


async def run_investigation(snapshot: ExamSnapshot, question: str, planner: Planner, max_steps: int = 8) -> Investigation:
    """Run one investigation and scope provider token telemetry to this execution only."""
    if getattr(planner, "name", None) != "llm":
        return await _loop(snapshot, question, planner, max_steps)
    with investigator_usage_context() as usage:
        result = await _run_llm_investigation(snapshot, question, planner, max_steps)
        result.usage_run_id = usage.run_id
        return result


async def _run_llm_investigation(
    snapshot: ExamSnapshot, question: str, planner: Planner, max_steps: int
) -> Investigation:
    """Run the LLM planner, falling back to rules on any planner or budget failure."""
    try:
        result = await asyncio.wait_for(_loop(snapshot, question, planner, max_steps), LLM_BUDGET_SECONDS)
    except PlannerFallback as exc:
        reason = exc.reason
    except asyncio.TimeoutError:
        reason = "budget_exceeded"
    else:
        if result.goal is not None:
            result.model = getattr(planner, "model", None)
        else:
            result.planner = "rules"  # unsupported question: answered by the fixed rules, no model call
        return result
    logger.warning("Investigator agent fell back to rules: reason=%s", reason)
    result = await _loop(snapshot, question, RuleBasedPlanner(), max_steps)
    result.fallback_reason = reason
    return result


async def _loop(snapshot: ExamSnapshot, question: str, planner: Planner, max_steps: int) -> Investigation:
    """max_steps caps tool calls (act steps); the loop also has a hard cap on planner turns."""
    bind = getattr(planner, "bind_snapshot", None)
    if bind is not None:
        bind(snapshot)
    kind = classify_goal(question)
    goal = Goal(kind, question)
    trace: list[Step] = []
    acts = 0
    for _ in range(max_steps * 3 + 4):
        decision = await planner.next_step(goal, trace)
        if isinstance(decision, Finish):
            trace.append(Step("finish", _safe(decision.answer_fa)))
            return Investigation(
                planner=planner.name,
                goal=kind.value if kind else None,
                supported=decision.supported,
                steps=trace,
                answer_fa=_safe(decision.answer_fa),
                evidence=_evidence(snapshot, decision.picks) if decision.supported else [],
            )
        if decision.kind != "act":
            decision.text_fa = _safe(decision.text_fa)
            trace.append(decision)
            continue
        # Fail closed if a future planner returns an unknown or missing tool.
        if not decision.tool or decision.tool not in TOOLS:
            trace.append(Step("finish", STEP_LIMIT_FA))
            return Investigation(planner.name, kind.value if kind else None, kind is not None, trace, STEP_LIMIT_FA)
        if acts >= max_steps:
            break
        acts += 1
        result = TOOLS[decision.tool](snapshot, **(decision.args or {}))
        trace.append(Step("act", _safe(decision.text_fa), tool=result.name, args=result.args))
        trace.append(Step("observe", "مشاهده: " + result.summary_fa, row_count=len(result.rows),
                          summary_fa=result.summary_fa, result=result))
    trace.append(Step("finish", STEP_LIMIT_FA))
    return Investigation(planner.name, kind.value if kind else None, kind is not None, trace, STEP_LIMIT_FA)
