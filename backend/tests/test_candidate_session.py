from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.enums import AttemptStatus
from app.models import Attempt
from app.services.candidate_session import (
    SESSION_STALE_AFTER,
    ensure_session_matches,
    session_decision,
)

T0 = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)


def test_second_browser_is_blocked_while_active_session_has_recent_heartbeat():
    attempt = Attempt(
        status=AttemptStatus.IN_PROGRESS,
        active_session_id="active",
        session_seen_at=T0,
    )
    assert session_decision(attempt, T0 + timedelta(seconds=10), "other") == "BLOCK"


def test_same_browser_can_reenter_with_its_active_session_id():
    attempt = Attempt(
        status=AttemptStatus.IN_PROGRESS,
        active_session_id="active",
        session_seen_at=T0,
    )
    assert session_decision(attempt, T0 + timedelta(seconds=5), "active") == "REENTER"


def test_stale_session_can_be_replaced_after_heartbeat_window():
    attempt = Attempt(
        status=AttemptStatus.IN_PROGRESS,
        active_session_id="active",
        session_seen_at=T0,
    )
    assert session_decision(attempt, T0 + SESSION_STALE_AFTER + timedelta(seconds=1), "other") == "REENTER"


def test_non_active_attempt_does_not_block_reentry():
    attempt = Attempt(status=AttemptStatus.SUBMITTED, active_session_id="active", session_seen_at=T0)
    assert session_decision(attempt, T0 + timedelta(seconds=1), "other") == "NEW"


@pytest.mark.parametrize("sid", [None, "other"])
def test_replaced_or_legacy_cookie_is_rejected_after_session_is_claimed(sid):
    attempt = Attempt(active_session_id="active")
    with pytest.raises(HTTPException) as exc:
        ensure_session_matches(attempt, sid)
    assert exc.value.status_code == 401
    assert exc.value.detail["code"] == "SESSION_REPLACED"
