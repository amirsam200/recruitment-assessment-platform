"""Pure, read-only tools over an ExamSnapshot (Spec 08 §3). No DB, no network, no writes."""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean
from typing import Any, Iterable

from ..excel_export import EVENT_TIME_FORMAT, to_tehran
from .snapshot import AttemptSnap, ExamSnapshot

NO_DECISION = "ثبت‌نشده"  # decision filter value for "no HR decision yet"

EVENT_LABELS_FA = {
    "TabHidden": "خروج از تب آزمون",
    "TabVisible": "بازگشت به تب آزمون",
    "CopyAttempt": "تلاش برای کپی",
    "PasteAttempt": "تلاش برای چسباندن",
    "CutAttempt": "تلاش برای برش متن",
    "Idle": "شروع عدم فعالیت",
    "IdleEnded": "پایان عدم فعالیت",
    "FullscreenExit": "خروج از حالت تمام‌صفحه",
    "CameraStopped": "قطع دوربین",
    "ScreenShareStopped": "قطع اشتراک صفحه",
    "RecordingGap": "ازسرگیری ضبط",
    "NetworkDisconnected": "قطع شبکه",
    "NetworkRestored": "اتصال مجدد شبکه",
    "Reentered": "ورود مجدد داوطلب",
    "ConcurrentSessionBlocked": "مسدودشدن ورود هم‌زمان",
    "PersonNotDetected": "عدم تشخیص انسان در تصویر",
    "PersonDetected": "تشخیص مجدد حضور انسان",
}


def fa(value: int | float) -> str:
    """Persian digits; floats without a trailing .0."""
    raw = f"{value:g}" if isinstance(value, float) else str(value)
    return raw.translate(str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫"))


@dataclass(frozen=True)
class ToolResult:
    name: str
    args: dict[str, Any]
    rows: list[dict[str, Any]] = field(default_factory=list)
    summary_fa: str = ""

    @property
    def ids(self) -> list[str]:
        return [r["attempt_id"] for r in self.rows if "attempt_id" in r]


def _row(a: AttemptSnap, **extra: Any) -> dict[str, Any]:
    # Text-free attempt facts; the LLM planner's privacy filter picks from these (Spec 09).
    return {"attempt_id": a.attempt_id, "score_pct": a.score_pct, "status": a.status,
            "recording": a.recording, "event_total": a.event_total, "event_counts": dict(a.event_counts),
            "gap_ms": a.gap_ms, "decision": a.decision, **extra}


def filter_attempts(snapshot: ExamSnapshot, min_score_pct: float | None = None, max_score_pct: float | None = None,
                    statuses: Iterable[str] | None = None, recording: str | None = None,
                    decision: str | None = None) -> ToolResult:
    """decision=None: no filter; decision=NO_DECISION: only attempts without an HR decision."""
    status_set = set(statuses) if statuses else None
    args = {k: v for k, v in {
        "min_score_pct": min_score_pct, "max_score_pct": max_score_pct,
        "statuses": sorted(status_set) if status_set else None, "recording": recording, "decision": decision,
    }.items() if v is not None}
    rows = []
    for a in snapshot.attempts:
        if min_score_pct is not None and (a.score_pct is None or a.score_pct < min_score_pct):
            continue
        if max_score_pct is not None and (a.score_pct is None or a.score_pct > max_score_pct):
            continue
        if status_set is not None and a.status not in status_set:
            continue
        if recording is not None and a.recording != recording:
            continue
        if decision == NO_DECISION and a.decision is not None:
            continue
        if decision not in (None, NO_DECISION) and a.decision != decision:
            continue
        rows.append(_row(a))
    return ToolResult("filter_attempts", args, rows, f"{fa(len(rows))} تلاش با این شرط پیدا شد.")


def top_by_events(snapshot: ExamSnapshot, event_types: Iterable[str] | None = None, limit: int = 5) -> ToolResult:
    types = list(event_types) if event_types else None
    scored = []
    for a in snapshot.attempts:
        count = sum(a.event_counts.get(t, 0) for t in types) if types else a.event_total
        if count > 0:
            scored.append((count, a))
    scored.sort(key=lambda item: (-item[0], item[1].attempt_id))
    rows = [_row(a, event_count=c) for c, a in scored[:limit]]
    args = {"event_types": types, "limit": limit} if types else {"limit": limit}
    if rows:
        summary = f"{fa(len(rows))} تلاش با بیشترین رخداد؛ بیشینه {fa(rows[0]['event_count'])} رخداد."
    else:
        summary = "هیچ تلاشی رخداد مرتبط ندارد."
    return ToolResult("top_by_events", args, rows, summary)


def score_stats(snapshot: ExamSnapshot) -> ToolResult:
    pcts = [a.score_pct for a in snapshot.attempts if a.score_pct is not None]
    if not pcts:
        return ToolResult("score_stats", {}, [], "تلاش نمره‌داری وجود ندارد.")
    row = {"count": len(pcts), "mean_pct": round(mean(pcts), 1), "min_pct": min(pcts), "max_pct": max(pcts)}
    summary = (f"{fa(row['count'])} تلاش نمره‌دار؛ میانگین {fa(row['mean_pct'])}٪، "
               f"کمترین {fa(row['min_pct'])}٪ و بیشترین {fa(row['max_pct'])}٪.")
    return ToolResult("score_stats", {}, [row], summary)


def attempt_timeline(snapshot: ExamSnapshot, attempt_id: str) -> ToolResult:
    """Only event type (section 8 name), Tehran time and duration (AI-FR-05)."""
    attempt = snapshot.get(attempt_id)
    events = attempt.events if attempt else ()
    rows = [
        {"type": e.type, "label_fa": EVENT_LABELS_FA.get(e.type, e.type),
         "time_tehran": to_tehran(e.started_at).strftime(EVENT_TIME_FORMAT), "duration_ms": e.duration_ms}
        for e in events
    ]
    summary = f"{fa(len(rows))} رخداد در خط زمانی این تلاش." if rows else "برای این تلاش رخدادی ثبت نشده است."
    return ToolResult("attempt_timeline", {"attempt_id": attempt_id}, rows, summary)


def intersect(a_ids: Iterable[str], b_ids: Iterable[str]) -> ToolResult:
    b = set(b_ids)
    a_list = list(a_ids)
    rows = [{"attempt_id": i} for i in dict.fromkeys(a_list) if i in b]
    return ToolResult("intersect", {"a": len(a_list), "b": len(b)}, rows, f"اشتراک دو فهرست: {fa(len(rows))} تلاش.")
