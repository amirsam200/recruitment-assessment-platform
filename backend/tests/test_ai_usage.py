import asyncio
import logging

import httpx

from app.config import get_settings
from app.services import ai
from app.services.ai_usage import investigator_usage_context
from app.services.agent.llm_planner import make_planner
from app.services.agent.runner import run_investigation
from tests.agent_fixtures import attempt, snapshot


def run(coro):
    return asyncio.run(coro)


def _snapshot():
    return snapshot(attempt("11111111-2222-4333-8444-555555555555", 85.0))


def _configure_provider(monkeypatch, response_body):
    monkeypatch.setattr(get_settings(), "AI_BASE_URL", "http://ai.test/v1")
    monkeypatch.setattr(get_settings(), "AI_API_KEY", "test-key-not-for-logs")
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "provider")
    monkeypatch.setattr(get_settings(), "AI_MODEL", "configured-model")

    def handler(request):
        return httpx.Response(200, json=response_body)

    monkeypatch.setattr(ai, "_transport", httpx.MockTransport(handler))


def test_investigator_usage_is_aggregated_and_run_id_returned(monkeypatch, caplog):
    _configure_provider(monkeypatch, {
        "model": "provider-model",
        "choices": [{"message": {"content": '{"action":"finish","answer_fa":"پایان.","picks":[]}'}}],
        "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150},
    })
    caplog.set_level(logging.INFO, logger="okala.ai.usage")
    result = run(run_investigation(_snapshot(), "کدام تلاش‌ها هنوز تصمیم ندارند؟", make_planner()))
    assert result.usage_run_id
    assert result.to_dict()["usage_run_id"] == result.usage_run_id
    assert f"run_id={result.usage_run_id}" in caplog.text
    assert "models=provider-model" in caplog.text
    assert "requests=1 responses=1 errors=0 usage_missing=0" in caplog.text
    assert "prompt_tokens=120 completion_tokens=30 total_tokens=150" in caplog.text
    assert "test-key-not-for-logs" not in caplog.text


def test_missing_provider_usage_is_not_guessed(monkeypatch, caplog):
    _configure_provider(monkeypatch, {
        "model": "provider-model",
        "choices": [{"message": {"content": '{"action":"finish","answer_fa":"پایان.","picks":[]}'}}],
    })
    caplog.set_level(logging.INFO, logger="okala.ai.usage")
    result = run(run_investigation(_snapshot(), "کدام تلاش‌ها هنوز تصمیم ندارند؟", make_planner()))
    assert result.usage_run_id
    assert "usage_missing=1" in caplog.text
    assert "prompt_tokens=0 completion_tokens=0 total_tokens=0" in caplog.text


def test_usage_contexts_are_isolated_between_async_tasks(caplog):
    async def collect():
        async def one(prompt, completion):
            with investigator_usage_context() as usage:
                usage.request_started()
                usage.response_received(
                    {"prompt_tokens": prompt, "completion_tokens": completion,
                     "total_tokens": prompt + completion},
                    "isolated-model",
                )
                await asyncio.sleep(0)
                return usage.run_id
        return await asyncio.gather(one(11, 3), one(22, 6))

    caplog.set_level(logging.INFO, logger="okala.ai.usage")
    ids = run(collect())
    assert len(set(ids)) == 2
    for run_id, prompt, completion, total in zip(ids, (11, 22), (3, 6), (14, 28)):
        line = next(record.getMessage() for record in caplog.records if f"run_id={run_id}" in record.getMessage())
        assert f"prompt_tokens={prompt} completion_tokens={completion} total_tokens={total}" in line
