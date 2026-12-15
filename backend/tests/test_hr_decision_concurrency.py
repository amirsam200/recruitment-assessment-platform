import asyncio
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from app.enums import AttemptStatus, HRDecisionValue
from app.models import Attempt
from app.schemas import HRDecisionRequest
from app.api.routes import hr_review


class _Result:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class _DecisionSession:
    def __init__(self, attempt):
        self.attempt = attempt
        self.statement = None
        self.ownership_statement = None
        self.added = []

    async def scalar(self, statement):
        self.ownership_statement = statement
        return self.attempt

    async def execute(self, statement):
        self.statement = statement
        return _Result(self.attempt)

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        pass

    async def refresh(self, value):
        pass


def test_first_hr_decision_locks_attempt_row_before_checking_existing_decision(monkeypatch):
    async def no_expiry(*args, **kwargs):
        return None

    monkeypatch.setattr(hr_review, "expire_if_needed", no_expiry)
    attempt = Attempt(id=uuid4(), status=AttemptStatus.SUBMITTED)
    session = _DecisionSession(attempt)
    user = SimpleNamespace(id=uuid4(), organization_id=uuid4())

    result = asyncio.run(hr_review.set_decision(
        attempt_id=attempt.id,
        payload=HRDecisionRequest(decision=HRDecisionValue.ACCEPT),
        user=user,
        db=session,
    ))

    ownership_sql = str(session.ownership_statement.compile(dialect=postgresql.dialect()))
    decision_sql = str(session.statement.compile(dialect=postgresql.dialect()))
    assert "organization_id" in ownership_sql
    assert "FOR UPDATE OF attempts" in decision_sql
    assert len(session.added) == 1
    assert session.added[0].attempt_id == attempt.id
    assert session.added[0].decision == HRDecisionValue.ACCEPT
    assert result.decision == HRDecisionValue.ACCEPT
