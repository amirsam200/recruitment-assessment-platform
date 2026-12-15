"""Pure functions that build the HR Excel export (Spec 02, FR-28). No DB, no HTTP."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from ..enums import AttemptStatus, EventType, HRDecisionValue, RecordingStatus
from ..models import Attempt, Event, Exam, Question

# Child of "okala" (configured in logging_setup), like "okala.errors".
logger = logging.getLogger("okala.excel_export")

# FR-26: display and Excel time zone. Needs the tzdata package on Windows.
TEHRAN = ZoneInfo("Asia/Tehran")
DATETIME_FORMAT = "yyyy-mm-dd hh:mm:ss"  # Excel number format
EVENT_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"  # same layout, for text in the details cell
EXCEL_CELL_MAX_CHARS = 32_767

# Section 8 names (not raw enum values). Last 4 are not in the document (Spec 02 L3).
EVENT_NAMES = {
    EventType.TAB_HIDDEN: "TabHidden",
    EventType.CAMERA_INTERRUPTED: "CameraStopped",
    EventType.SCREEN_INTERRUPTED: "ScreenShareStopped",
    EventType.COPY: "CopyAttempt",
    EventType.PASTE: "PasteAttempt",
    EventType.IDLE_STARTED: "Idle",
    EventType.NETWORK_OFFLINE: "NetworkDisconnected",
    EventType.NETWORK_ONLINE: "NetworkRestored",
    EventType.RECORDING_RESUMED: "RecordingGap",
    EventType.REENTERED: "Reentered",
    EventType.CONCURRENT_SESSION_BLOCKED: "ConcurrentSessionBlocked",
    EventType.TAB_VISIBLE: "TabVisible",
    EventType.CUT: "CutAttempt",
    EventType.IDLE_ENDED: "IdleEnded",
    EventType.FULLSCREEN_EXIT: "FullscreenExit",
    EventType.PERSON_NOT_DETECTED: "PersonNotDetected",
    EventType.PERSON_DETECTED: "PersonDetected",
}

# Section 6.2 names, never raw enum values (AC5).
STATUS_LABELS = {
    AttemptStatus.NOT_STARTED: "Not Started",
    AttemptStatus.IN_PROGRESS: "In Progress",
    AttemptStatus.SUBMITTED: "Submitted",
    AttemptStatus.TIMED_OUT: "Timed Out",
    AttemptStatus.INTERRUPTED: "Interrupted",
    AttemptStatus.CANCELLED: "Cancelled",
}
# FR-28: complete / incomplete / none. A still-open recording is not complete (AC11).
RECORDING_LABELS = {
    RecordingStatus.COMPLETE: "کامل",
    RecordingStatus.INCOMPLETE: "ناقص",
    RecordingStatus.INTERRUPTED: "ناقص",
    RecordingStatus.RECORDING: "ناقص",
    None: "ندارد",
}
# FR-28 / FR-30: no decision yet = "not recorded" (AC18).
DECISION_LABELS = {
    None: "ثبت‌نشده",
    HRDecisionValue.ACCEPT: "قبول",
    HRDecisionValue.REJECT: "رد",
    HRDecisionValue.NEEDS_REVIEW: "نیازمند بازبینی",
}

# FR-28 fixed columns; per-question columns go between these two groups (AC2).
HEADERS_BEFORE_QUESTIONS = [
    "شناسه آزمون",
    "شناسه تلاش",
    "نام و نام خانوادگی",
    "ایمیل",
    "شماره تماس",
    "وضعیت تلاش",
    "زمان شروع",
    "زمان پایان",
    "مدت پاسخ‌گویی",
    "نمره کل",
    "بیشینه نمره",
]
HEADERS_AFTER_QUESTIONS = [
    "تعداد رخدادها",
    "جزئیات رخدادها",
    "وضعیت ضبط",
    "مدت قطعی ضبط",
    "تصمیم HR",
]


def _sorted_questions(questions: list[Question]) -> list[Question]:
    # FR-28: order by question id, never by the candidate's random position.
    return sorted(questions, key=lambda q: str(q.id))


def build_headers(questions: list[Question]) -> list[str]:
    question_headers = [f"Q{q.id}" for q in _sorted_questions(questions)]
    return HEADERS_BEFORE_QUESTIONS + question_headers + HEADERS_AFTER_QUESTIONS


def _answer_cells(questions: list[Question], attempt: Attempt) -> list[str | None]:
    option_text = {o.id: o.text for q in questions for o in q.options}
    chosen = {a.question_id: a.option_id for a in attempt.answers}
    # None = empty cell (unanswered).
    return [option_text.get(chosen.get(q.id)) for q in _sorted_questions(questions)]


def to_tehran(value: datetime | None) -> datetime | None:
    # Convert the instant to Tehran wall clock, then drop tzinfo: openpyxl rejects aware datetimes.
    if value is None:
        return None
    return value.astimezone(TEHRAN).replace(tzinfo=None)


def _event_details(events: list[Event]) -> str | None:
    # FR-28: type and start time only; metadata is never written.
    if not events:
        return None
    lines = [
        f"{EVENT_NAMES[e.type]} {to_tehran(e.started_at).strftime(EVENT_TIME_FORMAT)}"
        for e in sorted(events, key=lambda e: e.started_at)
    ]
    text = "\n".join(lines)
    if len(text) > EXCEL_CELL_MAX_CHARS:
        text = text[: EXCEL_CELL_MAX_CHARS - 1] + "…"
    return text


# FR-28: end time and total score only exist once the attempt has ended (or, for score, been graded).
NO_START = {AttemptStatus.NOT_STARTED}
NO_END = {AttemptStatus.NOT_STARTED, AttemptStatus.IN_PROGRESS}
NO_SCORE = {AttemptStatus.NOT_STARTED, AttemptStatus.IN_PROGRESS, AttemptStatus.CANCELLED}  # FR-25


STOP_TYPES = {EventType.CAMERA_INTERRUPTED, EventType.SCREEN_INTERRUPTED}
RECOVERY_LIMIT_MS = 120_000  # DD-09; legacy rows only (client duration marker, before Spec 03)


def _unrecovered_intervals(attempt: Attempt) -> list[tuple[datetime, datetime]]:
    # FR-26: the last, never-recovered stop of an Interrupted attempt is not answering time.
    if attempt.status != AttemptStatus.INTERRUPTED or attempt.finished_at is None:
        return []
    end = attempt.finished_at
    if attempt.paused_at is not None:
        # Spec 03: server clock; paused_at is kept on interrupt, finished_at = paused_at + 120 s
        return [(attempt.paused_at, end)] if attempt.paused_at < end else []
    # Legacy data (no paused_at): fall back to the client >= 120 s marker
    markers = [
        e for e in attempt.events
        if e.type in STOP_TYPES and e.duration_ms is not None and e.duration_ms >= RECOVERY_LIMIT_MS
    ]
    intervals = []
    for m in markers:
        # DD-25 (server clock): prefer the stop moment the server saw for the same recording type.
        stops = [
            e.started_at for e in attempt.events
            if e.type == m.type and e.duration_ms is None and e.started_at <= m.started_at
        ]
        start = max(stops) if stops else m.started_at - timedelta(milliseconds=m.duration_ms)
        if start < end:
            intervals.append((start, end))
    return intervals


def gap_intervals(attempt: Attempt) -> list[tuple[datetime, datetime]]:
    # Recovered gap (FR-23): RecordingGap is logged on resume, so it ENDS at started_at.
    intervals = [
        (e.started_at - timedelta(milliseconds=e.duration_ms), e.started_at)
        for e in attempt.events
        if e.type == EventType.RECORDING_RESUMED and e.duration_ms is not None
    ]
    return sorted(intervals + _unrecovered_intervals(attempt))


def merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    # Union: camera and screen can be stopped at the same time; that time is subtracted once.
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def format_duration(duration: timedelta) -> str:
    # FR-28 "minutes and seconds": MM:SS, seconds floored, minutes may exceed 60.
    total_seconds = int(duration.total_seconds())  # int() truncates = floor for non-negative
    minutes, secs = divmod(total_seconds, 60)
    return f"{minutes:02d}:{secs:02d}"


def _gaps_measurable(attempt: Attempt) -> bool:
    # A RecordingGap without a duration means total pause time is unknown (FR-28 "if measurable").
    return not any(e.type == EventType.RECORDING_RESUMED and e.duration_ms is None for e in attempt.events)


def _total_gap(attempt: Attempt) -> timedelta:
    return sum((end - start for start, end in merge_intervals(gap_intervals(attempt))), timedelta(0))


def _duration_cell(attempt: Attempt) -> str | None:
    # FR-26: net answering time = end - start - recording pauses. Same visibility as the time cells (AC7).
    if attempt.status in NO_START or attempt.status in NO_END:
        return None
    if attempt.started_at is None or attempt.finished_at is None or not _gaps_measurable(attempt):
        return None
    net = attempt.finished_at - attempt.started_at - _total_gap(attempt)
    if net < timedelta(0):
        # Client-measured gaps can exceed real time (clock skew). Show 0, but do not hide the bug.
        # NFR-08: id only; no names, contact data, question or answer text.
        logger.warning("Negative net duration clamped to 00:00 for attempt_id=%s", attempt.id)
        net = timedelta(0)
    return format_duration(net)


def _gap_cell(attempt: Attempt) -> str | None:
    if attempt.recording_status is None or not _gaps_measurable(attempt):
        return None
    return format_duration(_total_gap(attempt))


def _fixed_cells(exam: Exam, max_score: Decimal, attempt: Attempt) -> dict[str, object]:
    # Keyed by header so each value lands in its column; missing keys = empty cell.
    candidate = attempt.candidate
    decision = attempt.decision.decision if attempt.decision else None
    return {
        "شناسه آزمون": str(exam.id),
        "شناسه تلاش": str(attempt.id),
        "نام و نام خانوادگی": f"{candidate.first_name} {candidate.last_name}",
        "ایمیل": candidate.email or None,
        "شماره تماس": candidate.phone or None,
        "وضعیت تلاش": STATUS_LABELS[attempt.status],
        "زمان شروع": None if attempt.status in NO_START else to_tehran(attempt.started_at),
        "زمان پایان": None if attempt.status in NO_END else to_tehran(attempt.finished_at),
        "مدت پاسخ‌گویی": _duration_cell(attempt),
        "نمره کل": None if attempt.status in NO_SCORE else attempt.score,
        "بیشینه نمره": max_score,
        # Every stored event, unfiltered (incl. non-section-8 types and the 120 s marker, Spec L2).
        "تعداد رخدادها": len(attempt.events),
        "جزئیات رخدادها": _event_details(attempt.events),
        "وضعیت ضبط": RECORDING_LABELS[attempt.recording_status],
        "مدت قطعی ضبط": _gap_cell(attempt),
        "تصمیم HR": DECISION_LABELS[decision],
    }


_NO_START_PLACEHOLDER = datetime.min.replace(tzinfo=TEHRAN)  # never compared against real times


def _row_order(attempt: Attempt) -> tuple:
    # D1: started_at ascending, not-started last, id as stable tie-breaker (was SQL ORDER BY).
    not_started = attempt.started_at is None
    return (not_started, attempt.started_at or _NO_START_PLACEHOLDER, attempt.id)


def build_rows(exam: Exam, questions: list[Question], attempts: list[Attempt]) -> list[list]:
    # FR-28: max score is a property of the exam, not of the attempt.
    max_score = sum((q.score for q in questions), Decimal("0"))
    rows = []
    for attempt in sorted(attempts, key=_row_order):
        fixed = _fixed_cells(exam, max_score, attempt)
        before = [fixed.get(h) for h in HEADERS_BEFORE_QUESTIONS]
        after = [fixed.get(h) for h in HEADERS_AFTER_QUESTIONS]
        rows.append(before + _answer_cells(questions, attempt) + after)
    return rows


def write_workbook(headers: list[str], rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Attempts"
    ws.append(headers)
    for row in rows:
        safe_row = []
        for value in row:
            if isinstance(value, str) and value.lstrip(" \\t\\r\\n")[:1] in {"=", "+", "-", "@"}:
                # Prevent spreadsheet formula injection from candidate-controlled text.
                value = "'" + value
            safe_row.append(value)
        ws.append(safe_row)
    # Date cells get an explicit format; everything else keeps Excel's default.
    for sheet_row in ws.iter_rows(min_row=2):
        for c in sheet_row:
            if isinstance(c.value, datetime):
                c.number_format = DATETIME_FORMAT
    # Width from the header text, clamped to 12..28 (moved unchanged from the old route).
    for col, header in enumerate(headers, start=1):
        ws.column_dimensions[get_column_letter(col)].width = min(max(len(header) + 2, 12), 28)
    output = BytesIO()
    wb.save(output)
    return output.getvalue()
