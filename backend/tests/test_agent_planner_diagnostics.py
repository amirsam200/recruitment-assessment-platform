"""Privacy-safe diagnostics for malformed Investigator planner replies."""

import logging

import pytest

from app.services.agent.llm_planner import (
    _log_parse_failure,
    _parse_failure_reason,
    _parse,
)
from app.services.agent.planner import PlannerFallback


@pytest.mark.parametrize(
    "reply,expected",
    [
        ("provider returned plain text", "no_json_object"),
        ('{"action": "finish",', "malformed_json"),
        ('{"answer_fa": "done"}', "missing_action"),
        ('{"action": "execute"}', "unsupported_action"),
        ('{"action": "finish", "answer_fa": "ok"}', None),
        ('<think>reasoning with { braces }</think> {"action":"finish","answer_fa":"ok"}', None),
    ],
)
def test_parse_failure_reason_classifies_shape_without_changing_parser(reply, expected):
    assert _parse_failure_reason(reply) == expected
    if expected is None:
        assert _parse(reply)["action"] == "finish"
    else:
        with pytest.raises(PlannerFallback) as exc:
            _parse(reply)
        assert exc.value.reason == "invalid_json"


def test_parse_diagnostics_log_shape_only(caplog):
    secret = "candidate-private-name@example.test"
    reply = f"Provider returned an invalid response for {secret}"
    caplog.set_level(logging.WARNING, logger="okala.agent")

    _log_parse_failure(reply, attempt=2, reason="no_json_object")

    assert "reason=no_json_object" in caplog.text
    assert "attempt=2" in caplog.text
    assert "response_chars=" in caplog.text
    assert "starts_with_json=False" in caplog.text
    assert "action_label=unavailable" in caplog.text
    assert secret not in caplog.text


def test_parse_diagnostics_log_safe_unsupported_action_label(caplog):
    caplog.set_level(logging.WARNING, logger="okala.agent")

    _log_parse_failure('{"action":"final_answer","answer_fa":"private content"}', attempt=1, reason="unsupported_action")

    assert "action_label=final_answer" in caplog.text
    assert "private content" not in caplog.text
    assert "Provider returned" not in caplog.text


def test_parse_normalizes_direct_read_only_tool_action():
    reply = _parse('{"action":"filter_attempts","args":{"statuses":["Submitted"]},"why_fa":"بررسی تلاش‌ها"}')
    assert reply["action"] == "call"
    assert reply["tool"] == "filter_attempts"
    assert reply["args"] == {"statuses": ["Submitted"]}
