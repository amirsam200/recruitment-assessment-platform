from logging import LogRecord

from app.support_events import RecentSupportEvents


def test_support_event_buffer_keeps_only_safe_diagnostic_fields():
    handler = RecentSupportEvents(capacity=2)
    record = LogRecord(
        name="okala.errors",
        level=40,
        pathname="test.py",
        lineno=1,
        msg="internal details with candidate@example.com and secret question text",
        args=(),
        exc_info=None,
    )
    record.error_id = "deadbeef"
    record.method = "POST"
    record.route_template = "/api/v1/exams/{exam_id}/questions"
    record.exception_type = "IntegrityError"

    handler.emit(record)
    events = handler.latest()

    assert len(events) == 1
    assert events[0]["error_id"] == "deadbeef"
    assert events[0]["route"] == "/api/v1/exams/{exam_id}/questions"
    assert events[0]["exception_type"] == "IntegrityError"
    assert set(events[0]) == {
        "error_id",
        "occurred_at",
        "method",
        "route",
        "exception_type",
    }
    assert "candidate@example.com" not in repr(events)
    assert "secret question text" not in repr(events)


def test_support_event_buffer_is_bounded_and_newest_first():
    handler = RecentSupportEvents(capacity=2)
    for index in range(3):
        record = LogRecord(
            name="okala.errors",
            level=40,
            pathname="test.py",
            lineno=index,
            msg="error",
            args=(),
            exc_info=None,
        )
        record.error_id = str(index)
        record.method = "GET"
        record.route_template = "/health"
        record.exception_type = "RuntimeError"
        handler.emit(record)

    assert [event["error_id"] for event in handler.latest()] == ["2", "1"]
