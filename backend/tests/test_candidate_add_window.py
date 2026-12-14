from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.routes.exams import ensure_candidate_add_window_open


def test_candidate_can_be_added_before_link_window_ends():
    exam = SimpleNamespace(link_end_at=datetime.now(timezone.utc) + timedelta(minutes=5))
    ensure_candidate_add_window_open(exam)


def test_candidate_cannot_be_added_after_link_window_ends():
    exam = SimpleNamespace(link_end_at=datetime.now(timezone.utc) - timedelta(seconds=1))
    with pytest.raises(HTTPException) as error:
        ensure_candidate_add_window_open(exam)

    assert error.value.status_code == 409
    assert error.value.detail["code"] == "CANDIDATE_WINDOW_CLOSED"
