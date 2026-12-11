from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import status

from ..enums import AttemptStatus
from ..errors import api_error
from ..models import Attempt

SESSION_STALE_AFTER = timedelta(seconds=30)
SessionDecision = Literal["NEW", "REENTER", "BLOCK"]


def session_decision(
    attempt: Attempt, now: datetime, presented_sid: str | None = None
) -> SessionDecision:
    if attempt.status != AttemptStatus.IN_PROGRESS or attempt.active_session_id is None:
        return "NEW"
    if presented_sid is not None and presented_sid == attempt.active_session_id:
        return "REENTER"
    seen = attempt.session_seen_at
    if seen is not None and now - seen < SESSION_STALE_AFTER:
        return "BLOCK"
    return "REENTER"


def ensure_session_matches(attempt: Attempt, sid: str | None) -> None:
    if sid is None or sid != attempt.active_session_id:
        raise api_error(
            "SESSION_REPLACED",
            "This exam was opened in another session.",
            status.HTTP_401_UNAUTHORIZED,
        )
