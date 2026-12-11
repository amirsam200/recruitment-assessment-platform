from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.enums import AttemptStatus
from app.models import Attempt
from app.schemas import AttemptOut
from app.services.recording_pause import (
    PAUSE_LIMIT,
    effective_deadline,
    ensure_not_paused,
    expiry_status,
    pause_attempt,
    resume_attempt,
)

T0 = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)


def test_pause_sets_server_time():
    a = Attempt(status=AttemptStatus.IN_PROGRESS)
    assert pause_attempt(a, T0) is True
    assert a.paused_at == T0


def test_second_stop_keeps_first_pause_time():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, paused_at=T0)
    assert pause_attempt(a, T0 + timedelta(seconds=30)) is False
    assert a.paused_at == T0


def test_pause_ignored_when_attempt_finished():
    a = Attempt(status=AttemptStatus.SUBMITTED)
    assert pause_attempt(a, T0) is False
    assert a.paused_at is None


# AC2: effective deadline
DEADLINE = T0 + timedelta(minutes=30)


def test_effective_deadline_without_pause_is_deadline():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, deadline_at=DEADLINE)
    assert effective_deadline(a, T0 + timedelta(minutes=5)) == DEADLINE


def test_effective_deadline_grows_while_paused():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, deadline_at=DEADLINE, paused_at=T0)
    assert effective_deadline(a, T0 + timedelta(seconds=40)) == DEADLINE + timedelta(seconds=40)


# AC5: expiry decision
def test_expiry_none_at_119s_of_pause():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, deadline_at=DEADLINE, paused_at=T0)
    assert expiry_status(a, T0 + timedelta(seconds=119)) is None


def test_expiry_interrupted_at_120s_with_finish_at_limit():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, deadline_at=DEADLINE, paused_at=T0)
    later = T0 + timedelta(minutes=10)  # read long after the limit
    assert expiry_status(a, T0 + PAUSE_LIMIT) == (AttemptStatus.INTERRUPTED, T0 + PAUSE_LIMIT)
    assert expiry_status(a, later) == (AttemptStatus.INTERRUPTED, T0 + PAUSE_LIMIT)


def test_expiry_timed_out_without_pause():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, deadline_at=T0)
    now = T0 + timedelta(seconds=1)
    assert expiry_status(a, now) == (AttemptStatus.TIMED_OUT, now)


def test_expiry_none_when_paused_past_raw_deadline_but_under_limit():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, deadline_at=T0 + timedelta(seconds=10), paused_at=T0)
    assert expiry_status(a, T0 + timedelta(seconds=60)) is None


def test_expiry_none_for_finished_attempt():
    a = Attempt(status=AttemptStatus.SUBMITTED, deadline_at=T0, paused_at=T0)
    assert expiry_status(a, T0 + timedelta(minutes=10)) is None


# AC3: successful recovery
def test_resume_after_40s_extends_deadline_and_clears_pause():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, deadline_at=DEADLINE, paused_at=T0)
    gap = resume_attempt(a, T0 + timedelta(seconds=40))
    assert gap == timedelta(seconds=40)
    assert a.deadline_at == DEADLINE + timedelta(seconds=40)
    assert a.paused_at is None


# AC4: nothing to resume
def test_resume_without_pause_is_noop():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, deadline_at=DEADLINE)
    assert resume_attempt(a, T0) is None
    assert a.deadline_at == DEADLINE
    assert a.paused_at is None


def test_resume_on_finished_attempt_is_noop():
    a = Attempt(status=AttemptStatus.INTERRUPTED, deadline_at=DEADLINE, paused_at=T0)
    assert resume_attempt(a, T0 + timedelta(seconds=40)) is None
    assert a.deadline_at == DEADLINE
    assert a.paused_at == T0


# AC6: no answers while paused
def test_answer_guard_rejects_paused_attempt_with_409():
    a = Attempt(status=AttemptStatus.IN_PROGRESS, paused_at=T0)
    with pytest.raises(HTTPException) as exc:
        ensure_not_paused(a)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "RECORDING_PAUSED"


def test_answer_guard_allows_running_attempt():
    ensure_not_paused(Attempt(status=AttemptStatus.IN_PROGRESS))


# AC8: candidate state exposes paused_at
def test_attempt_out_exposes_paused_at():
    a = Attempt(
        id=uuid4(), exam_id=uuid4(), candidate_id=uuid4(), status=AttemptStatus.IN_PROGRESS,
        current_question_index=0, paused_at=T0,
    )
    assert AttemptOut.model_validate(a).paused_at == T0
