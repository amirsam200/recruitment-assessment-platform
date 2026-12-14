from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from logging import Handler, LogRecord
from threading import Lock


class RecentSupportEvents(Handler):
    """Bounded, content-blind operational error buffer for the current process."""

    def __init__(self, capacity: int = 200) -> None:
        super().__init__(level=40)
        self._events: deque[dict] = deque(maxlen=capacity)
        self._lock = Lock()

    def emit(self, record: LogRecord) -> None:
        try:
            event = {
                "error_id": str(getattr(record, "error_id", "")),
                "occurred_at": datetime.fromtimestamp(record.created, timezone.utc),
                "method": str(getattr(record, "method", "UNKNOWN")),
                "route": str(getattr(record, "route_template", "<unknown>")),
                "exception_type": str(getattr(record, "exception_type", "UnknownError")),
            }
            with self._lock:
                self._events.appendleft(event)
        except Exception:
            self.handleError(record)

    def latest(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return list(self._events)[:limit]


recent_support_events = RecentSupportEvents()
