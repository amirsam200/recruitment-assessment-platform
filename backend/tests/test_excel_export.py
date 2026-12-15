import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from openpyxl import load_workbook

from app.enums import AttemptStatus, EventType, HRDecisionValue, RecordingStatus
from app.models import Answer, Attempt, AttemptQuestion, Candidate, Event, Exam, HRDecision, Option, Question
from app.services.excel_export import (
    build_headers,
    build_rows,
    format_duration,
    gap_intervals,
    merge_intervals,
    write_workbook,
)

# Literal on purpose: must not import the lists from app code (no tautology).
FIXED_BEFORE_QUESTIONS = [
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
FIXED_AFTER_QUESTIONS = [
    "تعداد رخدادها",
    "جزئیات رخدادها",
    "وضعیت ضبط",
    "مدت قطعی ضبط",
    "تصمیم HR",
]

# String order: A < B, deliberately passed and positioned in the opposite order.
QID_A = UUID("aaaaaaaa-0000-0000-0000-000000000000")
QID_B = UUID("bbbbbbbb-0000-0000-0000-000000000000")


# --- factories: transient model instances (no session); defaults are set explicitly ---

def make_exam() -> Exam:
    return Exam(id=uuid4())


def make_question(qid: UUID, *option_texts: str, score: str = "1") -> Question:
    options = [Option(id=uuid4(), question_id=qid, text=t, display_order=i) for i, t in enumerate(option_texts)]
    return Question(id=qid, text="hidden question text", score=Decimal(score), options=options)


def make_event(
    event_type: EventType, started_at: datetime, duration_ms: int | None = None, metadata: dict | None = None
) -> Event:
    return Event(
        id=uuid4(), type=event_type, started_at=started_at, duration_ms=duration_ms, event_metadata=metadata
    )


def make_candidate(email: str | None = "ali@example.com", phone: str | None = "09120000000") -> Candidate:
    return Candidate(id=uuid4(), first_name="علی", last_name="رضایی", email=email, phone=phone)


def make_attempt(
    status: AttemptStatus = AttemptStatus.SUBMITTED,
    answers=(),
    positions=(),
    recording_status: RecordingStatus | None = None,
    decision: HRDecisionValue | None = None,
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
    score: str | None = None,
    candidate: Candidate | None = None,
    events=(),
) -> Attempt:
    attempt = Attempt(
        id=uuid4(),
        status=status,
        recording_status=recording_status,
        started_at=started_at,
        finished_at=finished_at,
        score=Decimal(score) if score is not None else None,
    )
    attempt.candidate = candidate or make_candidate()
    attempt.decision = HRDecision(id=uuid4(), attempt_id=attempt.id, decision=decision) if decision else None
    attempt.answers = [Answer(id=uuid4(), question_id=q.id, option_id=o.id) for q, o in answers]
    attempt.attempt_questions = [
        AttemptQuestion(id=uuid4(), question_id=q.id, position=p) for q, p in positions
    ]
    attempt.events = list(events)
    attempt.recordings = []
    return attempt


def cell(headers: list[str], row: list, header: str):
    return row[headers.index(header)]


# --- AC1 ---

def test_headers_are_the_16_fr28_columns_in_order():  # Spec 02 AC1
    assert build_headers([]) == FIXED_BEFORE_QUESTIONS + FIXED_AFTER_QUESTIONS


# --- AC2 ---

def test_question_columns_sit_between_fixed_groups_sorted_by_uuid():  # AC2
    q_b, q_a = make_question(QID_B, "x"), make_question(QID_A, "y")

    headers = build_headers([q_b, q_a])

    assert headers == FIXED_BEFORE_QUESTIONS + [f"Q{QID_A}", f"Q{QID_B}"] + FIXED_AFTER_QUESTIONS


def test_question_cell_is_selected_option_text_and_unanswered_is_empty():  # AC2
    q_a, q_b = make_question(QID_A, "گزینه الف", "گزینه ب"), make_question(QID_B, "x", "y")
    # Candidate saw B first: position must not affect column order.
    attempt = make_attempt(answers=[(q_a, q_a.options[1])], positions=[(q_b, 0), (q_a, 1)])

    headers = build_headers([q_a, q_b])
    [row] = build_rows(make_exam(), [q_b, q_a], [attempt])

    assert cell(headers, row, f"Q{QID_A}") == "گزینه ب"
    assert cell(headers, row, f"Q{QID_B}") is None


@pytest.mark.parametrize("status", [AttemptStatus.CANCELLED, AttemptStatus.INTERRUPTED])
def test_saved_answers_are_shown_for_cancelled_and_interrupted(status):  # AC2
    q_a = make_question(QID_A, "گزینه الف")
    attempt = make_attempt(status=status, answers=[(q_a, q_a.options[0])])

    headers = build_headers([q_a])
    [row] = build_rows(make_exam(), [q_a], [attempt])

    assert cell(headers, row, f"Q{QID_A}") == "گزینه الف"


def test_every_row_has_the_same_columns_as_the_header():  # AC2
    q_a, q_b = make_question(QID_A, "a"), make_question(QID_B, "b")
    answered_one = make_attempt(answers=[(q_b, q_b.options[0])])
    answered_none = make_attempt(status=AttemptStatus.NOT_STARTED)

    headers = build_headers([q_a, q_b])
    rows = build_rows(make_exam(), [q_a, q_b], [answered_one, answered_none])

    assert [len(r) for r in rows] == [len(headers), len(headers)]


# --- AC5 + AC11 + AC18: label mappings ---

def only_row(attempt: Attempt) -> tuple[list[str], list]:
    headers = build_headers([])
    [row] = build_rows(make_exam(), [], [attempt])
    return headers, row


@pytest.mark.parametrize(
    "status, label",
    [
        (AttemptStatus.NOT_STARTED, "Not Started"),
        (AttemptStatus.IN_PROGRESS, "In Progress"),
        (AttemptStatus.SUBMITTED, "Submitted"),
        (AttemptStatus.TIMED_OUT, "Timed Out"),
        (AttemptStatus.INTERRUPTED, "Interrupted"),
        (AttemptStatus.CANCELLED, "Cancelled"),
    ],
)
def test_attempt_status_uses_section_6_2_names(status, label):  # AC5
    headers, row = only_row(make_attempt(status=status))

    assert cell(headers, row, "وضعیت تلاش") == label
    assert status.value not in row  # raw enum (e.g. TIMED_OUT) never reaches the file


@pytest.mark.parametrize(
    "recording_status, label",
    [
        (RecordingStatus.COMPLETE, "کامل"),
        (RecordingStatus.INCOMPLETE, "ناقص"),
        (RecordingStatus.INTERRUPTED, "ناقص"),
        (RecordingStatus.RECORDING, "ناقص"),
        (None, "ندارد"),
    ],
)
def test_recording_status_is_complete_incomplete_or_none(recording_status, label):  # AC11
    headers, row = only_row(make_attempt(recording_status=recording_status))

    assert cell(headers, row, "وضعیت ضبط") == label


@pytest.mark.parametrize(
    "decision, label",
    [
        (None, "ثبت\u200cنشده"),
        (HRDecisionValue.ACCEPT, "قبول"),
        (HRDecisionValue.REJECT, "رد"),
        (HRDecisionValue.NEEDS_REVIEW, "نیازمند بازبینی"),
    ],
)
def test_hr_decision_uses_fr28_labels(decision, label):  # AC18
    headers, row = only_row(make_attempt(decision=decision))

    assert cell(headers, row, "تصمیم HR") == label


# --- AC6: Asia/Tehran, naive datetime cells ---

UTC_START = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)
UTC_END = datetime(2026, 11, 29, 10, 45, 30, tzinfo=timezone.utc)


def test_start_and_end_are_tehran_local_and_naive():  # AC6
    headers, row = only_row(make_attempt(started_at=UTC_START, finished_at=UTC_END))

    start, end = cell(headers, row, "زمان شروع"), cell(headers, row, "زمان پایان")
    assert start == datetime(2026, 11, 29, 13, 30, 0)
    assert end == datetime(2026, 11, 29, 14, 15, 30)
    # openpyxl rejects tz-aware datetimes: tzinfo must be stripped after converting.
    assert start.tzinfo is None and end.tzinfo is None


def test_non_utc_aware_input_is_converted_by_instant_not_by_wall_clock():  # AC6
    plus_one = datetime(2026, 11, 29, 11, 0, 0, tzinfo=timezone(timedelta(hours=1)))  # = 10:00 UTC

    headers, row = only_row(make_attempt(started_at=plus_one))

    assert cell(headers, row, "زمان شروع") == datetime(2026, 11, 29, 13, 30, 0)


def test_workbook_writes_datetime_cells_with_fr26_format():  # AC6
    headers, row = only_row(make_attempt(started_at=UTC_START, finished_at=UTC_END))

    sheet = load_workbook(BytesIO(write_workbook(headers, [row]))).active

    assert sheet.title == "Attempts"
    assert [c.value for c in sheet[1]] == headers
    start_cell = sheet.cell(row=2, column=headers.index("زمان شروع") + 1)
    assert start_cell.value == datetime(2026, 11, 29, 13, 30, 0)
    assert start_cell.number_format == "yyyy-mm-dd hh:mm:ss"


# --- AC4 + AC7 + AC8: identity, empty times, score ---

def test_ids_and_candidate_details():  # AC4
    exam = make_exam()
    attempt = make_attempt()
    headers = build_headers([])

    [row] = build_rows(exam, [], [attempt])

    assert cell(headers, row, "شناسه آزمون") == str(exam.id)
    assert cell(headers, row, "شناسه تلاش") == str(attempt.id)
    assert cell(headers, row, "نام و نام خانوادگی") == "علی رضایی"
    assert cell(headers, row, "ایمیل") == "ali@example.com"
    assert cell(headers, row, "شماره تماس") == "09120000000"


@pytest.mark.parametrize("missing", ["ایمیل", "شماره تماس"])
def test_missing_email_or_phone_is_empty(missing):  # AC4
    candidate = make_candidate(email=None) if missing == "ایمیل" else make_candidate(phone=None)

    headers, row = only_row(make_attempt(candidate=candidate))

    assert cell(headers, row, missing) is None


# Times are set on every attempt so the status rule (not missing data) decides emptiness.
@pytest.mark.parametrize(
    "status, start_shown, end_shown",
    [
        (AttemptStatus.NOT_STARTED, False, False),
        (AttemptStatus.IN_PROGRESS, True, False),
        (AttemptStatus.SUBMITTED, True, True),
        (AttemptStatus.TIMED_OUT, True, True),
        (AttemptStatus.INTERRUPTED, True, True),
        (AttemptStatus.CANCELLED, True, True),
    ],
)
def test_start_and_end_are_empty_by_status(status, start_shown, end_shown):  # AC7
    headers, row = only_row(make_attempt(status=status, started_at=UTC_START, finished_at=UTC_END))

    assert (cell(headers, row, "زمان شروع") is not None) == start_shown
    assert (cell(headers, row, "زمان پایان") is not None) == end_shown


@pytest.mark.parametrize(
    "status, score_shown",
    [
        (AttemptStatus.NOT_STARTED, False),
        (AttemptStatus.IN_PROGRESS, False),
        (AttemptStatus.SUBMITTED, True),
        (AttemptStatus.TIMED_OUT, True),
        (AttemptStatus.INTERRUPTED, True),
        (AttemptStatus.CANCELLED, False),
    ],
)
def test_total_score_is_empty_for_not_started_in_progress_and_cancelled(status, score_shown):  # AC8
    # Score is set even where it must be hidden: the DB value must not leak through.
    headers, row = only_row(make_attempt(status=status, score="7"))

    assert cell(headers, row, "نمره کل") == (Decimal("7") if score_shown else None)


@pytest.mark.parametrize("status", list(AttemptStatus))
def test_max_score_is_sum_of_exam_question_scores_for_every_row(status):  # AC8
    questions = [make_question(QID_A, "a", score="2.5"), make_question(QID_B, "b", score="4")]
    attempt = make_attempt(status=status)  # attempt.max_score stays None, as before finalize

    headers = build_headers(questions)
    [row] = build_rows(make_exam(), questions, [attempt])

    assert cell(headers, row, "بیشینه نمره") == Decimal("6.5")


# --- AC9: event count ---

def test_event_count_includes_every_stored_event():  # AC9
    events = [
        make_event(EventType.TAB_HIDDEN, UTC_START),
        make_event(EventType.TAB_VISIBLE, UTC_START),  # not in section 8, still counted
        make_event(EventType.CUT, UTC_START),  # not in section 8, still counted
        make_event(EventType.CAMERA_INTERRUPTED, UTC_START),
        # Duplicate 120 s marker (Spec 02 L2): raw data is not filtered.
        make_event(EventType.CAMERA_INTERRUPTED, UTC_END, duration_ms=120_000),
    ]

    headers, row = only_row(make_attempt(events=events))

    assert cell(headers, row, "تعداد رخدادها") == 5


def test_event_count_is_zero_not_empty_when_there_are_no_events():  # AC9
    headers, row = only_row(make_attempt())

    assert cell(headers, row, "تعداد رخدادها") == 0


# --- AC10: event details ---

# Literal: section 8 names, plus CamelCase names for the 4 types the document does not list.
EXPECTED_EVENT_NAMES = {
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


def details(attempt: Attempt):
    headers, row = only_row(attempt)
    return cell(headers, row, "جزئیات رخدادها")


def test_expected_names_cover_every_event_type():  # AC10 guard: a new enum member must get a name
    assert set(EXPECTED_EVENT_NAMES) == set(EventType)


@pytest.mark.parametrize("event_type, name", list(EXPECTED_EVENT_NAMES.items()))
def test_event_line_is_document_name_and_tehran_start_time(event_type, name):  # AC10
    attempt = make_attempt(events=[make_event(event_type, UTC_START)])

    assert details(attempt) == f"{name} 2026-11-29 13:30:00"


def test_event_lines_are_sorted_by_time_and_newline_separated():  # AC10
    later = make_event(EventType.PASTE, UTC_END)
    earlier = make_event(EventType.TAB_HIDDEN, UTC_START)

    assert details(make_attempt(events=[later, earlier])) == (
        "TabHidden 2026-11-29 13:30:00\nPasteAttempt 2026-11-29 14:15:30"
    )


def test_event_metadata_never_reaches_the_cell():  # AC10
    event = make_event(EventType.COPY, UTC_START, metadata={"note": "SECRET-META"})

    assert "SECRET-META" not in details(make_attempt(events=[event]))


def test_no_events_means_empty_details():  # AC10
    assert details(make_attempt()) is None


def test_details_are_truncated_to_excel_cell_limit_with_ellipsis():  # AC10
    # 29 chars + newline per line: 2000 lines is far above 32,767.
    events = [make_event(EventType.TAB_HIDDEN, UTC_START + timedelta(seconds=i)) for i in range(2000)]

    text = details(make_attempt(events=events))

    assert len(text) == 32_767
    assert text.endswith("…")
    assert text.startswith("TabHidden 2026-11-29 13:30:00\n")


# --- AC12: recovered recording gaps ---

def seconds(n: int) -> timedelta:
    return timedelta(seconds=n)


def test_recording_gap_interval_ends_at_event_and_spans_its_duration():  # AC12
    gap = make_event(EventType.RECORDING_RESUMED, UTC_END, duration_ms=90_000)

    assert gap_intervals(make_attempt(events=[gap])) == [(UTC_END - seconds(90), UTC_END)]


def test_events_other_than_recording_gap_make_no_recovered_interval():  # AC12
    events = [
        make_event(EventType.TAB_HIDDEN, UTC_START, duration_ms=5_000),
        make_event(EventType.CAMERA_INTERRUPTED, UTC_START),  # stop moment, no duration
        make_event(EventType.NETWORK_OFFLINE, UTC_START, duration_ms=30_000),
    ]

    assert gap_intervals(make_attempt(events=events)) == []


def test_several_recording_gaps_are_returned_sorted_by_start():  # AC12
    late = make_event(EventType.RECORDING_RESUMED, UTC_END, duration_ms=10_000)
    early = make_event(EventType.RECORDING_RESUMED, UTC_START + seconds(60), duration_ms=20_000)

    assert gap_intervals(make_attempt(events=[late, early])) == [
        (UTC_START + seconds(40), UTC_START + seconds(60)),
        (UTC_END - seconds(10), UTC_END),
    ]


# --- AC13: unrecovered stop (attempt became Interrupted) ---

T0 = UTC_START
CAM, SCR = EventType.CAMERA_INTERRUPTED, EventType.SCREEN_INTERRUPTED


def interrupted(events, finished_at=T0 + seconds(121)) -> Attempt:
    return make_attempt(status=AttemptStatus.INTERRUPTED, started_at=T0 - seconds(600), finished_at=finished_at, events=events)


def marker(event_type: EventType, at: datetime, ms: int = 121_000) -> Event:
    # The client's 120 s "not recovered" report: same type, duration >= 120 s.
    return make_event(event_type, at, duration_ms=ms)


def test_a_starts_at_server_time_of_same_type_stop_and_ends_at_finished_at():  # AC13 (a)
    stop = make_event(CAM, T0)
    attempt = interrupted([stop, marker(CAM, T0 + seconds(121))], finished_at=T0 + seconds(122))

    assert gap_intervals(attempt) == [(T0, T0 + seconds(122))]


def test_a_uses_the_last_stop_before_the_marker():  # AC13 (a)
    earlier_stop = make_event(CAM, T0)  # recovered earlier; not the unrecovered one
    last_stop = make_event(CAM, T0 + seconds(300))
    after_marker = make_event(CAM, T0 + seconds(500))  # after the marker: ignored
    events = [earlier_stop, last_stop, marker(CAM, T0 + seconds(421)), after_marker]

    attempt = interrupted(events, finished_at=T0 + seconds(421))

    assert gap_intervals(attempt) == [(T0 + seconds(300), T0 + seconds(421))]


def test_a_ignores_a_stop_of_the_other_recording_type():  # AC13 (a) -> falls back to (b)
    screen_stop = make_event(SCR, T0 - seconds(30))
    attempt = interrupted([screen_stop, marker(CAM, T0 + seconds(121))], finished_at=T0 + seconds(121))

    assert gap_intervals(attempt) == [(T0, T0 + seconds(121))]


def test_b_without_a_stop_event_starts_at_marker_minus_its_duration():  # AC13 (b)
    attempt = interrupted([marker(CAM, T0 + seconds(121), ms=121_000)], finished_at=T0 + seconds(121))

    assert gap_intervals(attempt) == [(T0, T0 + seconds(121))]


def test_c_interrupted_without_a_marker_subtracts_nothing():  # AC13 (c), Spec L6
    attempt = interrupted([make_event(CAM, T0)])

    assert gap_intervals(attempt) == []


def test_marker_on_an_attempt_that_is_not_interrupted_is_not_an_unrecovered_stop():  # AC13 scope
    attempt = make_attempt(status=AttemptStatus.SUBMITTED, finished_at=T0 + seconds(121),
                           events=[make_event(CAM, T0), marker(CAM, T0 + seconds(121))])

    assert gap_intervals(attempt) == []


def test_camera_and_screen_both_unrecovered_give_one_interval_each():  # AC13 (a), merged later in AC14
    events = [make_event(CAM, T0), make_event(SCR, T0 + seconds(10)),
              marker(CAM, T0 + seconds(121)), marker(SCR, T0 + seconds(131))]

    attempt = interrupted(events, finished_at=T0 + seconds(121))

    assert gap_intervals(attempt) == [(T0, T0 + seconds(121)), (T0 + seconds(10), T0 + seconds(121))]


def test_recovered_and_unrecovered_intervals_are_returned_together():  # AC12 + AC13
    recovered = make_event(EventType.RECORDING_RESUMED, T0 - seconds(100), duration_ms=20_000)
    attempt = interrupted([recovered, make_event(CAM, T0), marker(CAM, T0 + seconds(121))])

    assert gap_intervals(attempt) == [(T0 - seconds(120), T0 - seconds(100)), (T0, T0 + seconds(121))]


# --- AC14: union of gap intervals ---

def at(n: int) -> datetime:
    return T0 + seconds(n)


@pytest.mark.parametrize(
    "intervals, merged",
    [
        ([], []),
        ([(at(0), at(10))], [(at(0), at(10))]),
        ([(at(0), at(10)), (at(5), at(20))], [(at(0), at(20))]),  # overlap
        ([(at(0), at(30)), (at(5), at(10))], [(at(0), at(30))]),  # contained
        ([(at(0), at(10)), (at(10), at(20))], [(at(0), at(20))]),  # touching
        ([(at(0), at(10)), (at(20), at(30))], [(at(0), at(10)), (at(20), at(30))]),  # disjoint
        ([(at(20), at(30)), (at(0), at(25))], [(at(0), at(30))]),  # unsorted input
    ],
    ids=["empty", "single", "overlap", "contained", "touching", "disjoint", "unsorted"],
)
def test_merge_intervals_is_the_union(intervals, merged):  # AC14
    assert merge_intervals(intervals) == merged


def test_simultaneous_camera_and_screen_stop_counts_once():  # AC14 on real event data
    events = [make_event(CAM, T0), make_event(SCR, T0 + seconds(10)),
              marker(CAM, T0 + seconds(121)), marker(SCR, T0 + seconds(131))]

    attempt = interrupted(events, finished_at=T0 + seconds(121))

    assert merge_intervals(gap_intervals(attempt)) == [(T0, T0 + seconds(121))]


# --- AC15: recording gap column and MM:SS format ---

@pytest.mark.parametrize(
    "duration, text",
    [
        (timedelta(0), "00:00"),
        (timedelta(seconds=90.9), "01:30"),  # floor, never round up
        (timedelta(minutes=75, seconds=4), "75:04"),  # minutes may exceed 60
        (timedelta(minutes=125), "125:00"),
    ],
)
def test_format_duration_is_minutes_and_seconds(duration, text):  # AC15 / AC16 format
    assert format_duration(duration) == text


def gap_cell(attempt: Attempt):
    headers, row = only_row(attempt)
    return cell(headers, row, "مدت قطعی ضبط")


def test_gap_column_is_empty_without_any_recording():  # AC15
    gap = make_event(EventType.RECORDING_RESUMED, T0, duration_ms=30_000)

    assert gap_cell(make_attempt(recording_status=None, events=[gap])) is None


def test_gap_column_is_zero_when_recorded_without_stops():  # AC15
    assert gap_cell(make_attempt(recording_status=RecordingStatus.COMPLETE)) == "00:00"


def test_gap_column_is_empty_when_a_recording_gap_has_no_duration():  # AC15: "if measurable"
    measured = make_event(EventType.RECORDING_RESUMED, T0, duration_ms=30_000)
    unmeasured = make_event(EventType.RECORDING_RESUMED, T0 + seconds(200))

    assert gap_cell(make_attempt(recording_status=RecordingStatus.INCOMPLETE, events=[measured, unmeasured])) is None


def test_gap_column_is_total_of_the_union():  # AC15
    events = [
        make_event(EventType.RECORDING_RESUMED, at(100), duration_ms=60_000),  # 40..100
        make_event(EventType.RECORDING_RESUMED, at(70), duration_ms=40_000),  # 30..70, overlaps
        make_event(EventType.RECORDING_RESUMED, at(500), duration_ms=20_500),  # 479.5..500
    ]

    # union = 30..100 (70 s) + 20.5 s = 90.5 s -> floor
    assert gap_cell(make_attempt(recording_status=RecordingStatus.COMPLETE, events=events)) == "01:30"


def test_gap_column_counts_simultaneous_unrecovered_stops_once():  # AC15 with AC13 + AC14
    events = [make_event(CAM, T0), make_event(SCR, T0 + seconds(10)),
              marker(CAM, T0 + seconds(121)), marker(SCR, T0 + seconds(131))]
    attempt = interrupted(events, finished_at=T0 + seconds(121))
    attempt.recording_status = RecordingStatus.INCOMPLETE

    assert gap_cell(attempt) == "02:01"


# --- Spec 03 AC7: unrecovered stop from server-side paused_at ---

def test_gap_column_uses_paused_at_of_interrupted_attempt():  # Spec 03 AC7
    paused = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)
    attempt = make_attempt(status=AttemptStatus.INTERRUPTED, recording_status=RecordingStatus.INCOMPLETE,
                           finished_at=paused + timedelta(minutes=2))
    attempt.paused_at = paused

    assert gap_cell(attempt) == "02:00"


def test_paused_at_wins_over_legacy_client_marker():  # Spec 03 §4.5
    # Client claimed 300 s; the server clock says 120 s.
    events = [make_event(CAM, T0), marker(CAM, T0 + seconds(300), ms=300_000)]
    attempt = interrupted(events, finished_at=T0 + seconds(120))
    attempt.paused_at = T0

    assert gap_intervals(attempt) == [(T0, T0 + seconds(120))]


# --- AC16: net answering duration ---

def duration_cell(attempt: Attempt):
    headers, row = only_row(attempt)
    return cell(headers, row, "مدت پاسخ\u200cگویی")


def test_duration_without_gaps_is_end_minus_start():  # AC16
    assert duration_cell(make_attempt(started_at=UTC_START, finished_at=UTC_END)) == "45:30"


def test_duration_subtracts_recovered_gaps():  # AC16
    gap = make_event(EventType.RECORDING_RESUMED, UTC_START + seconds(600), duration_ms=90_000)
    attempt = make_attempt(started_at=UTC_START, finished_at=UTC_END, events=[gap])

    assert duration_cell(attempt) == "44:00"


def test_duration_subtracts_unrecovered_stops_once():  # AC16 with AC13 + AC14
    events = [make_event(CAM, T0), make_event(SCR, T0 + seconds(10)),
              marker(CAM, T0 + seconds(121)), marker(SCR, T0 + seconds(131))]
    # interrupted(): started T0-600 s, finished T0+121 s -> 721 s raw, 121 s stopped
    attempt = interrupted(events)

    assert duration_cell(attempt) == "10:00"


def test_duration_is_floored_and_minutes_may_exceed_60():  # AC16
    end = UTC_START + timedelta(minutes=75, seconds=4, milliseconds=900)

    assert duration_cell(make_attempt(started_at=UTC_START, finished_at=end)) == "75:04"


def test_duration_is_empty_when_gaps_are_not_measurable():  # AC16
    unmeasured = make_event(EventType.RECORDING_RESUMED, UTC_START + seconds(60))
    attempt = make_attempt(started_at=UTC_START, finished_at=UTC_END, events=[unmeasured])

    assert duration_cell(attempt) is None


@pytest.mark.parametrize(
    "status, started_at, finished_at, shown",
    [
        (AttemptStatus.NOT_STARTED, None, None, False),
        (AttemptStatus.IN_PROGRESS, UTC_START, UTC_END, False),  # end is hidden for In Progress (AC7)
        (AttemptStatus.SUBMITTED, UTC_START, None, False),  # broken data: no end time
        (AttemptStatus.CANCELLED, UTC_START, UTC_END, True),  # Q6: computed whenever both times exist
    ],
    ids=["not-started", "in-progress", "no-end", "cancelled"],
)
def test_duration_needs_both_displayed_times(status, started_at, finished_at, shown):  # AC16
    attempt = make_attempt(status=status, started_at=started_at, finished_at=finished_at)

    assert (duration_cell(attempt) is not None) == shown


# --- AC17: negative net duration ---

EXPORT_LOGGER = "okala.excel_export"


def skewed_attempt() -> tuple[Attempt, Question]:
    # Client-measured gap (120 s) longer than the whole attempt (60 s): net would be -60 s.
    question = make_question(QID_A, "SECRET-OPTION")
    gap = make_event(EventType.RECORDING_RESUMED, UTC_START + seconds(60), duration_ms=120_000)
    attempt = make_attempt(started_at=UTC_START, finished_at=UTC_START + seconds(60), events=[gap],
                           answers=[(question, question.options[0])])
    return attempt, question


def test_negative_duration_is_written_as_zero(caplog):  # AC17
    attempt, _ = skewed_attempt()

    assert duration_cell(attempt) == "00:00"


def test_negative_duration_logs_one_warning_with_attempt_id_only(caplog):  # AC17 + NFR-08
    attempt, question = skewed_attempt()

    with caplog.at_level(logging.WARNING, logger=EXPORT_LOGGER):
        headers = build_headers([question])
        build_rows(make_exam(), [question], [attempt])

    records = [r for r in caplog.records if r.name == EXPORT_LOGGER]
    assert [r.levelno for r in records] == [logging.WARNING]
    message = records[0].getMessage()
    assert str(attempt.id) in message
    for secret in ("hidden question text", "SECRET-OPTION", "علی", "رضایی", "ali@example.com", "09120000000"):
        assert secret not in message
    assert headers  # built from the same question, so its text was available to leak


@pytest.mark.parametrize("end_offset", [60, 120], ids=["positive", "exactly-zero"])
def test_non_negative_duration_logs_nothing(caplog, end_offset):  # AC17
    gap = make_event(EventType.RECORDING_RESUMED, UTC_START + seconds(60), duration_ms=60_000)
    attempt = make_attempt(started_at=UTC_START, finished_at=UTC_START + seconds(end_offset), events=[gap])

    with caplog.at_level(logging.WARNING, logger=EXPORT_LOGGER):
        duration_cell(attempt)

    assert [r for r in caplog.records if r.name == EXPORT_LOGGER] == []


# --- AC3: one row per attempt, deterministic order ---

def attempt_with_id(hex_digit: str, started_at: datetime | None) -> Attempt:
    attempt = make_attempt(
        status=AttemptStatus.NOT_STARTED if started_at is None else AttemptStatus.SUBMITTED,
        started_at=started_at,
    )
    attempt.id = UUID(hex_digit * 8 + "-0000-0000-0000-000000000000")
    return attempt


def test_rows_sorted_by_start_then_not_started_last_then_id():  # AC3
    attempts = [
        attempt_with_id("e", None),  # not started
        attempt_with_id("c", UTC_START + seconds(60)),
        attempt_with_id("d", None),  # not started, smaller id than "e"
        attempt_with_id("b", UTC_START + seconds(60)),  # same start as "c", smaller id
        attempt_with_id("a", UTC_START + seconds(120)),  # latest start despite smallest id
        attempt_with_id("f", UTC_START),
    ]
    headers = build_headers([])

    rows = build_rows(make_exam(), [], attempts)

    order = [cell(headers, r, "شناسه تلاش")[0] for r in rows]
    assert order == ["f", "b", "c", "a", "d", "e"]


def test_one_row_per_attempt():  # AC3
    attempts = [make_attempt() for _ in range(3)]

    rows = build_rows(make_exam(), [], attempts)

    assert sorted(cell(build_headers([]), r, "شناسه تلاش") for r in rows) == sorted(str(a.id) for a in attempts)


def test_workbook_escapes_formula_injection_from_text_cells():
    payload = write_workbook(
        ["candidate-controlled"],
        [["=1+1"], ["  +SUM(A1:A2)"], ["@SUM(1,2)"], ["-123"]],
    )
    sheet = load_workbook(BytesIO(payload)).active
    assert [sheet.cell(row=row, column=1).value for row in range(2, 6)] == [
        "'=1+1",
        "'  +SUM(A1:A2)",
        "'@SUM(1,2)",
        "'-123",
    ]
    assert all(sheet.cell(row=row, column=1).data_type != "f" for row in range(2, 6))
