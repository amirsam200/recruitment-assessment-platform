from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.enums import AttemptStatus
from app.services import attempt_expiry


class _ScalarRows:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class _FakeDB:
    def __init__(self, rows):
        self.rows = rows
        self.statement = None

    async def scalars(self, statement):
        self.statement = statement
        return _ScalarRows(self.rows)


def test_attempt_expiry_dry_run_does_not_transition_rows(monkeypatch):
    attempt = SimpleNamespace(id=uuid4(), status=AttemptStatus.IN_PROGRESS)
    db = _FakeDB([attempt])
    calls = []

    async def should_not_expire(*args, **kwargs):
        calls.append(args)

    monkeypatch.setattr(attempt_expiry, "expire_if_needed", should_not_expire)
    report = asyncio.run(
        attempt_expiry.expire_due_attempts(
            db,
            now=datetime(2026, 12, 14, tzinfo=timezone.utc),
            apply=False,
        )
    )

    assert report["mode"] == "DRY RUN"
    assert report["due_count"] == 1
    assert report["due_attempt_ids"] == [str(attempt.id)]
    assert report["expired_count"] == 0
    assert calls == []
    assert db.statement is not None
    assert attempt.status == AttemptStatus.IN_PROGRESS


def test_attempt_expiry_apply_rechecks_and_reports_transitions(monkeypatch):
    attempt = SimpleNamespace(id=uuid4(), status=AttemptStatus.IN_PROGRESS)
    db = _FakeDB([attempt])

    async def expire(_db, row, *, now=None):
        row.status = AttemptStatus.TIMED_OUT
        return row

    monkeypatch.setattr(attempt_expiry, "expire_if_needed", expire)
    report = asyncio.run(
        attempt_expiry.expire_due_attempts(
            db,
            now=datetime(2026, 12, 14, tzinfo=timezone.utc),
            apply=True,
        )
    )

    assert report["mode"] == "APPLIED"
    assert report["due_count"] == 1
    assert report["expired_count"] == 1
    assert report["expired_attempt_ids"] == [str(attempt.id)]
    assert attempt.status == AttemptStatus.TIMED_OUT
