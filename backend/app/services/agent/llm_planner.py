"""LLM planner for the investigator agent (Spec 09).

The model only chooses the next read-only tool or finishes with refs. Code validates every
reply, maps refs back to attempt ids, and on any problem raises PlannerFallback so the runner
switches to RuleBasedPlanner. Assessment question/answer/option/key text never leaves the
server. The HR's intent question is sent only after known candidate names and common direct
identifiers have been redacted; the UI also warns HR not to include personal information.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from ...enums import HRDecisionValue
from .. import ai
from ..excel_export import EVENT_NAMES, STATUS_LABELS
from .planner import Finish, Goal, PlannerFallback, RuleBasedPlanner, Step
from .snapshot import ExamSnapshot
from .tools import EVENT_LABELS_FA, NO_DECISION, ToolResult

MAX_ROWS_TO_MODEL = 50
MAX_STEPS = 8
LLM_PICK_REASON_FA = "پیشنهاد برنامه‌ریز مدل زبانی بر اساس نتایج ابزارها"

ROW_FIELDS = ("status", "score_pct", "recording", "event_counts", "event_total", "gap_ms", "decision")
STATUSES = set(STATUS_LABELS.values())
RECORDINGS = {"کامل", "ناقص", "ندارد"}
DECISIONS = {NO_DECISION} | {d.value for d in HRDecisionValue}
EVENT_TYPES = set(EVENT_NAMES.values())
TOOL_NAMES = {"filter_attempts", "top_by_events", "score_stats", "attempt_timeline", "intersect"}

SYSTEM_PROMPT = f"""You are the planner of a read-only HR investigation agent (Persian HR users).
Each turn you choose ONE next step. Reply with JSON only, no prose, no code fences:
  {{"action":"call","tool":"<name>","args":{{...}},"why_fa":"<short Persian reason>"}}
  {{"action":"finish","answer_fa":"<short Persian summary>","picks":["A1","A3"]}}

Attempts are referred to only by refs like "A1" (from earlier tool results).
Tools (all read-only):
- filter_attempts(min_score_pct: number 0..100, max_score_pct: number 0..100, statuses: list of {sorted(STATUSES)},
  recording: one of {sorted(RECORDINGS)}, decision: one of {sorted(DECISIONS)} ("{NO_DECISION}" = no HR decision yet)) — all optional
- top_by_events(event_types: list of {sorted(EVENT_TYPES)} or null, limit: integer 1..20)
- score_stats() — no args
- attempt_timeline(attempt_id: a ref like "A1")
- intersect(a_ids: list of refs, b_ids: list of refs)

Rules:
- At most {MAX_STEPS} tool calls in total; finish as soon as the goal is answered.
- picks must be refs that appeared in tool results.
- Never state or imply cheating or fraud; events are only reasons for human review. The HR decision is HR's.
- Never invent numbers: every number in answer_fa must come from the tool results you were given.
- Write why_fa and answer_fa in Persian. Write attempt statuses and event names with their Persian labels,
  never the English tool values (e.g. "تحویل‌شده" not "Submitted", "قطع دوربین" not "CameraStopped").

Glossary:
- "needs review" / "نیازمند بازبینی" / "بازبینی" / "مشکوک" in the question means attempts worth a human look:
  many events, incomplete recording, or a high score together with recording problems or events.
  It does NOT mean decision="NEEDS_REVIEW".
- Use the decision filter only when the question explicitly mentions the HR decision (e.g. "تصمیم", "بدون تصمیم").
- For a question asking for attempts without an HR decision, set the filter exactly to decision="ثبت‌نشده".
  Do not use "none", "null", "pending", "NEEDS_REVIEW", or a paraphrase as the decision filter value."""

# Same Persian status labels as the agent UI (InvestigatorAgent.tsx statusLabels).
STATUS_LABELS_FA = {
    "Submitted": "تحویل‌شده",
    "Timed Out": "پایان زمان",
    "Interrupted": "قطع‌شده",
    "In Progress": "در حال انجام",
    "Not Started": "شروع‌نشده",
    "Cancelled": "لغوشده",
}
_EN_LABELS = {**STATUS_LABELS_FA, **EVENT_LABELS_FA}
_EN_LABEL = re.compile(
    r"(?<![A-Za-z])(" + "|".join(re.escape(k) for k in sorted(_EN_LABELS, key=len, reverse=True)) + r")(?![A-Za-z])",
    re.IGNORECASE,
)
_EN_LABEL_KEYS = {k.lower(): v for k, v in _EN_LABELS.items()}


def persian_labels(text: str) -> str:
    """Replace English status/event tool values with the Persian labels the UI shows."""
    return _EN_LABEL.sub(lambda m: _EN_LABEL_KEYS[m.group(1).lower()], text)

_REF = re.compile(r"(?<![A-Za-z0-9_])A\d+(?![0-9])")
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}(?!\w)", re.IGNORECASE)
_UUID = re.compile(r"(?i)\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b")
_LONG_NUMBER = re.compile(r"(?<!\w)(?:\+?[0-9۰-۹٠-٩][0-9۰-۹٠-٩\s().-]{6,}[0-9۰-۹٠-٩])(?!\w)")
_REDACTED = "[اطلاعات حذف‌شده]"


def redact_hr_question(question: str, candidate_names: tuple[str, ...] = ()) -> str:
    """Preserve the HR intent while removing known names and common direct identifiers."""
    redacted = _EMAIL.sub(_REDACTED, question)
    redacted = _UUID.sub(_REDACTED, redacted)
    redacted = _LONG_NUMBER.sub(_REDACTED, redacted)
    names: set[str] = set()
    for candidate_name in candidate_names:
        clean_name = _EMAIL.sub("", candidate_name).strip()
        if clean_name:
            names.add(clean_name)
            names.update(part for part in re.split(r"\s+", clean_name) if len(part) >= 3)
    for name in sorted(names, key=len, reverse=True):
        redacted = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", _REDACTED, redacted, flags=re.IGNORECASE)
    return redacted


_NUMBER = re.compile(r"[0-9۰-۹٠-٩]+(?:[.٫][0-9۰-۹٠-٩]+)?")
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789.")


def _results(trace: list[Step]) -> list[ToolResult]:
    return [s.result for s in trace if s.kind == "observe" and s.result is not None]


def _known_rows(results: list[ToolResult]) -> dict[str, dict[str, Any]]:
    """attempt_id -> first full attempt row seen (intersect rows only carry the id)."""
    known: dict[str, dict[str, Any]] = {}
    for result in results:
        for row in result.rows:
            if "attempt_id" in row and "status" in row:
                known.setdefault(row["attempt_id"], row)
    return known


def _refs(known: dict[str, dict[str, Any]]) -> tuple[dict[str, str], dict[str, str]]:
    to_ref = {attempt_id: f"A{i}" for i, attempt_id in enumerate(known, start=1)}
    return to_ref, {ref: attempt_id for attempt_id, ref in to_ref.items()}


def _number(value: str) -> Decimal | None:
    try:
        return Decimal(value.translate(_DIGITS)).normalize()
    except InvalidOperation:
        return None


def _collect_numbers(value: Any, out: set[Decimal]) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float, Decimal)):
        out.add(Decimal(str(value)).normalize())
    elif isinstance(value, dict):
        for v in value.values():
            _collect_numbers(v, out)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _collect_numbers(v, out)


def trace_numbers(results: list[ToolResult]) -> set[Decimal]:
    numbers: set[Decimal] = set()
    for result in results:
        numbers.add(Decimal(len(result.rows)))
        _collect_numbers(result.args, numbers)
        _collect_numbers(result.rows, numbers)
    return numbers


def invented_numbers(text: str, results: list[ToolResult], extra: Any = None) -> bool:
    """True if text holds a number absent from the trace's tool results (and from `extra`)."""
    allowed = trace_numbers(results)
    _collect_numbers(extra, allowed)
    found = (_number(m) for m in _NUMBER.findall(_REF.sub(" ", text)))
    return any(n is not None and n not in allowed for n in found)


def model_view(goal: Goal, trace: list[Step], tool_calls: int,
               candidate_names: tuple[str, ...] = ()) -> dict[str, Any]:
    """Privacy filter (mandatory): the only data that leaves the server."""
    results = _results(trace)
    known = _known_rows(results)
    to_ref, _ = _refs(known)

    def row_view(row: dict[str, Any]) -> dict[str, Any] | None:
        attempt_id = row.get("attempt_id")
        if attempt_id in known:
            full = known[attempt_id]
            return {"ref": to_ref[attempt_id], **{k: full.get(k) for k in ROW_FIELDS}}
        return None

    steps = []
    for result in results:
        args = dict(result.args)
        if result.name == "attempt_timeline":
            args = {"attempt_id": to_ref.get(args.get("attempt_id"), "?")}
        if result.name == "score_stats":
            rows = [{k: r.get(k) for k in ("count", "mean_pct", "min_pct", "max_pct")} for r in result.rows]
        elif result.name == "attempt_timeline":
            rows = []  # event times stay server-side; the model gets only the count
        else:
            rows = [v for v in (row_view(r) for r in result.rows[:MAX_ROWS_TO_MODEL]) if v is not None]
        steps.append({"tool": result.name, "args": args, "row_count": len(result.rows), "rows": rows})
    return {
        "goal": goal.kind.value if goal.kind else None,
        "question": redact_hr_question(goal.question, candidate_names),
        "tool_calls_used": tool_calls,
        "max_tool_calls": MAX_STEPS,
        "trace": steps,
    }


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
logger = logging.getLogger("okala.agent")


def _parse_failure_reason(text: str) -> str | None:
    """Classify a rejected response without retaining or logging its contents."""
    cleaned = _THINK.sub("", text)
    candidate = first_json_object(cleaned)
    if candidate is None:
        # An opening brace without a balanced object is a truncated/malformed
        # JSON response, not a response with no JSON at all.
        return "malformed_json" if "{" in cleaned else "no_json_object"
    try:
        reply = json.loads(candidate)
    except json.JSONDecodeError:
        return "malformed_json"
    if not isinstance(reply, dict):
        return "non_object_json"
    if "action" not in reply:
        return "missing_action"
    if reply.get("action") not in ({"call", "finish"} | TOOL_NAMES):
        return "unsupported_action"
    return None


def _safe_action_label(text: str) -> str:
    """Return a short, non-freeform action token for diagnostics; never log model prose."""
    candidate = first_json_object(_THINK.sub("", text))
    if candidate is None:
        return "unavailable"
    try:
        reply = json.loads(candidate)
    except json.JSONDecodeError:
        return "unavailable"
    if not isinstance(reply, dict):
        return "non_object"
    action = reply.get("action")
    if isinstance(action, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", action):
        return action.lower()
    if action is None:
        return "missing"
    return type(action).__name__


def _log_parse_failure(text: str, attempt: int, reason: str) -> None:
    """Log safe response-shape metadata only; never log model text or candidate data."""
    cleaned = _THINK.sub("", text)
    logger.warning(
        "Investigator planner response rejected: attempt=%d reason=%s action_label=%s response_chars=%d "
        "starts_with_json=%s has_code_fence=%s has_think_tag=%s contains_json_object=%s",
        attempt, reason, _safe_action_label(text), len(text), cleaned.lstrip().startswith("{"),
        "```" in text, bool(_THINK.search(text)), first_json_object(cleaned) is not None,
    )


def first_json_object(text: str) -> str | None:
    """The first balanced {...} in text (braces inside JSON strings ignored), or None."""
    start = text.find("{")
    while start != -1:
        depth, in_string, escaped = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_string = False
            elif ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start:i + 1]
        start = text.find("{", start + 1)
    return None


def json_object_in(text: str) -> dict[str, Any] | None:
    """The first JSON object in a model reply (tolerates <think> blocks, code fences and prose), or None."""
    candidate = first_json_object(_THINK.sub("", text))
    if candidate is None:
        return None
    try:
        reply = json.loads(candidate)
    except json.JSONDecodeError:
        return None
    return reply if isinstance(reply, dict) else None


def _parse(text: str) -> dict[str, Any]:
    """Tolerates <think> blocks, code fences and prose around the first JSON object."""
    if _parse_failure_reason(text) is not None:
        raise PlannerFallback("invalid_json")
    reply = json_object_in(text)
    assert reply is not None  # guarded by _parse_failure_reason
    # Accept a provider shorthand where the read-only tool name is the action.
    # Normalize it to the canonical call schema; validate_call remains authoritative.
    if reply.get("action") in TOOL_NAMES:
        reply = {**reply, "tool": reply["action"], "action": "call"}
    return reply


def _pct(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100


def _ref_list(value: Any, from_ref: dict[str, str]) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(r, str) and r in from_ref for r in value):
        raise PlannerFallback("bad_args")
    return [from_ref[r] for r in value]


def validate_call(tool: Any, args: Any, from_ref: dict[str, str]) -> dict[str, Any]:
    """Returns the real tool kwargs (refs mapped to attempt ids) or raises PlannerFallback."""
    if tool not in TOOL_NAMES:
        raise PlannerFallback("unknown_tool")
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise PlannerFallback("bad_args")
    allowed = {
        "filter_attempts": {"min_score_pct", "max_score_pct", "statuses", "recording", "decision"},
        "top_by_events": {"event_types", "limit"},
        "score_stats": set(),
        "attempt_timeline": {"attempt_id"},
        "intersect": {"a_ids", "b_ids"},
    }[tool]
    if set(args) - allowed:
        raise PlannerFallback("bad_args")
    out: dict[str, Any] = {}
    if tool == "filter_attempts":
        for key in ("min_score_pct", "max_score_pct"):
            if args.get(key) is not None:
                if not _pct(args[key]):
                    raise PlannerFallback("bad_args")
                out[key] = args[key]
        if args.get("statuses") is not None:
            if not isinstance(args["statuses"], list) or not set(args["statuses"]) <= STATUSES:
                raise PlannerFallback("bad_args")
            out["statuses"] = args["statuses"]
        if args.get("recording") is not None:
            if args["recording"] not in RECORDINGS:
                raise PlannerFallback("bad_args")
            out["recording"] = args["recording"]
        if args.get("decision") is not None:
            decision = args["decision"]
            if isinstance(decision, str):
                # Persian providers may return a regular space instead of ZWNJ
                # in "ثبت‌نشده". Canonicalize only this one semantic enum value.
                compact_decision = "".join(
                    ch for ch in unicodedata.normalize("NFKC", decision)
                    if not ch.isspace() and ord(ch) not in {0x200c, 0x200d, 0xfeff}
                )
                compact_no_decision = "".join(
                    ch for ch in unicodedata.normalize("NFKC", NO_DECISION)
                    if not ch.isspace() and ord(ch) not in {0x200c, 0x200d, 0xfeff}
                )
                if compact_decision == compact_no_decision:
                    decision = NO_DECISION
            if not isinstance(decision, str) or decision not in DECISIONS:
                logger.warning(
                    "Investigator planner decision filter rejected: value_type=%s known_value=%s normalized_no_decision=%s value_length=%s",
                    type(decision).__name__,
                    isinstance(decision, str) and decision in DECISIONS,
                    isinstance(decision, str) and decision == NO_DECISION,
                    len(decision) if isinstance(decision, str) else "unavailable",
                )
                raise PlannerFallback("bad_args")
            out["decision"] = decision
    elif tool == "top_by_events":
        if args.get("event_types") is not None:
            types = args["event_types"]
            if not isinstance(types, list) or not types or not set(types) <= EVENT_TYPES:
                raise PlannerFallback("bad_args")
            out["event_types"] = types
        limit = args.get("limit", 5)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 20:
            raise PlannerFallback("bad_args")
        out["limit"] = limit
    elif tool == "attempt_timeline":
        ref = args.get("attempt_id")
        if not isinstance(ref, str) or ref not in from_ref:
            raise PlannerFallback("bad_args")
        out["attempt_id"] = from_ref[ref]
    elif tool == "intersect":
        out["a_ids"] = _ref_list(args.get("a_ids"), from_ref)
        out["b_ids"] = _ref_list(args.get("b_ids"), from_ref)
    return out


class LLMPlanner:
    """Chooses the next step with a language model; validated by code, rules on any failure."""

    name = "llm"

    def __init__(self) -> None:
        self.model = ai.get_settings().AI_MODEL
        self._snapshot: ExamSnapshot | None = None
        self._candidate_names: tuple[str, ...] = ()

    def bind_snapshot(self, snapshot: ExamSnapshot) -> None:
        """Server-side only: used to show HR names instead of refs; never sent to the model."""
        self._snapshot = snapshot
        self._candidate_names = tuple(a.candidate_name for a in snapshot.attempts if a.candidate_name)

    def _named(self, text: str, from_ref: dict[str, str]) -> str:
        """Replace every ref with the candidate name; an unknown ref is a bad reply."""
        def name(match: re.Match[str]) -> str:
            attempt_id = from_ref.get(match.group(0))
            snap = self._snapshot.get(attempt_id) if (attempt_id and self._snapshot) else None
            if snap is None:
                raise PlannerFallback("bad_args")
            return snap.candidate_name
        return _REF.sub(name, text)

    async def _ask(self, goal: Goal, trace: list[Step]) -> dict[str, Any]:
        tool_calls = sum(1 for s in trace if s.kind == "act")
        user = json.dumps(model_view(goal, trace, tool_calls, self._candidate_names), ensure_ascii=False)
        # Environment overrides may shorten the call, but can never exceed Spec 09's 15s cap.
        timeout = max(0.1, min(float(ai.get_settings().AI_AGENT_TIMEOUT_SECONDS), 15.0))
        json_mode = ai.get_settings().AI_AGENT_JSON_MODE
        try:
            raw = await ai._chat(SYSTEM_PROMPT, user, timeout=timeout, json_mode=json_mode)
            try:
                return _parse(raw)
            except PlannerFallback as first_error:
                if first_error.reason != "invalid_json":
                    raise
                _log_parse_failure(raw, 1, _parse_failure_reason(raw) or "unknown_parse_failure")
            # One bounded format-repair attempt. Do not echo the previous response or
            # any candidate data; the original, privacy-filtered request is unchanged.
            repair = (
                "پاسخ قبلی در قالب JSON معتبر قابل‌خواندن نبود. همین درخواست را دوباره پاسخ بده. "
                "فقط یک شیء JSON معتبر مطابق قالب‌های تعریف‌شده در پیام سیستم برگردان؛ "
                "بدون Markdown، کدبلاک، توضیح اضافی یا تگ think."
            )
            raw = await ai._chat(
                SYSTEM_PROMPT, user, timeout=timeout, json_mode=json_mode, extra_user=repair
            )
            try:
                return _parse(raw)
            except PlannerFallback as second_error:
                if second_error.reason == "invalid_json":
                    _log_parse_failure(raw, 2, _parse_failure_reason(raw) or "unknown_parse_failure")
                raise
        except PlannerFallback:
            raise
        except httpx.TimeoutException:
            raise PlannerFallback("timeout")
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            raise PlannerFallback("http_error")

    async def next_step(self, goal: Goal, trace: list[Step]) -> Step | Finish:
        if goal.kind is None:  # Spec 08 behaviour for unsupported questions; no model call
            return RuleBasedPlanner().decide(goal, trace)
        if not any(s.kind == "plan" for s in trace):
            return Step("plan", "برنامه: مدل زبانی در هر قدم یکی از ابزارهای فقط‌خواندنی را انتخاب می‌کند "
                                "و پس از دیدن نتیجه، قدم بعد را برمی‌گزیند.")
        results = _results(trace)
        _, from_ref = _refs(_known_rows(results))
        reply = await self._ask(goal, trace)

        if reply["action"] == "call":
            why = reply.get("why_fa") or ""
            if not isinstance(why, str):
                raise PlannerFallback("invalid_json")
            if ai_has_verdict(why):
                raise PlannerFallback("verdict_text")
            tool = reply.get("tool")
            raw_args = reply.get("args")
            try:
                kwargs = validate_call(tool, raw_args, from_ref)
            except PlannerFallback as exc:
                args_keys = sorted(raw_args.keys())[:12] if isinstance(raw_args, dict) else []
                logger.warning(
                    "Investigator planner call rejected: reason=%s tool=%s args_type=%s args_keys=%s",
                    exc.reason,
                    tool if isinstance(tool, str) and tool in TOOL_NAMES else "unknown",
                    type(raw_args).__name__,
                    ",".join(args_keys),
                )
                raise
            if invented_numbers(why, results, raw_args):  # its own args may be cited
                raise PlannerFallback("invented_number")
            why = self._named(persian_labels(why.strip()), from_ref)
            return Step("act", why or f"اجرای ابزار {tool}", tool=tool, args=kwargs)

        answer = reply.get("answer_fa")
        picks = reply.get("picks", [])
        if not isinstance(answer, str) or not answer.strip():
            raise PlannerFallback("invalid_json")
        if not isinstance(picks, list) or not all(isinstance(p, str) and p in from_ref for p in picks):
            logger.warning(
                "Investigator planner finish rejected: reason=bad_args picks_type=%s picks_count=%s known_refs=%d",
                type(picks).__name__, len(picks) if isinstance(picks, list) else "unavailable", len(from_ref),
            )
            raise PlannerFallback("bad_args")
        if ai_has_verdict(answer):
            raise PlannerFallback("verdict_text")
        if invented_numbers(answer, results, len(set(picks))):  # the pick count may be stated
            raise PlannerFallback("invented_number")
        ids = list(dict.fromkeys(from_ref[p] for p in picks))
        answer = self._named(persian_labels(answer.strip()), from_ref)
        return Finish(answer, tuple((i, LLM_PICK_REASON_FA) for i in ids))


def ai_has_verdict(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in ai.VERDICT_TERMS)


def make_planner() -> LLMPlanner | RuleBasedPlanner:
    settings = ai.get_settings()
    if settings.AI_ENGINE == "provider" and ai.provider_configured():
        return LLMPlanner()
    return RuleBasedPlanner()
