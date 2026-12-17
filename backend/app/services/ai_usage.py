"""Privacy-safe, per-investigation token usage collection.

The context variable isolates concurrent async investigations. Only aggregate usage
metadata is logged; prompts, completions, credentials and candidate data are never stored.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from uuid import uuid4

logger = logging.getLogger("okala.ai.usage")


@dataclass
class InvestigatorUsage:
    run_id: str = field(default_factory=lambda: str(uuid4()))
    requests: int = 0
    responses: int = 0
    errors: int = 0
    usage_missing: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    models: set[str] = field(default_factory=set)

    def request_started(self) -> None:
        self.requests += 1

    def request_failed(self) -> None:
        self.errors += 1

    def response_received(self, usage: object, model: object = None) -> None:
        self.responses += 1
        if isinstance(model, str) and model.strip():
            self.models.add(model.strip())
        if not isinstance(usage, dict):
            self.usage_missing += 1
            return
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        total = usage.get("total_tokens")
        if not _valid_count(prompt) or not _valid_count(completion):
            self.usage_missing += 1
            return
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        if _valid_count(total):
            self.total_tokens += total
        else:
            self.total_tokens += prompt + completion
            self.usage_missing += 1


def _valid_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


_current_usage: ContextVar[InvestigatorUsage | None] = ContextVar(
    "okala_investigator_usage", default=None
)


def current_investigator_usage() -> InvestigatorUsage | None:
    return _current_usage.get()


@contextmanager
def investigator_usage_context():
    usage = InvestigatorUsage()
    token: Token = _current_usage.set(usage)
    try:
        yield usage
    finally:
        _current_usage.reset(token)
        logger.info(
            "investigator_usage run_id=%s models=%s requests=%d responses=%d errors=%d "
            "usage_missing=%d prompt_tokens=%d completion_tokens=%d total_tokens=%d",
            usage.run_id,
            ",".join(sorted(usage.models)) or "unknown",
            usage.requests,
            usage.responses,
            usage.errors,
            usage.usage_missing,
            usage.prompt_tokens,
            usage.completion_tokens,
            usage.total_tokens,
        )
