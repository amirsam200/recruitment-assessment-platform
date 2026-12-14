import asyncio
from types import SimpleNamespace
from uuid import uuid4

from app.api.routes.candidate import lock_link_exam
from app.api.routes.exams import get_owned_exam
from app.models import DEFAULT_ORGANIZATION_ID


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeAsyncSession:
    def __init__(self, value):
        self.value = value
        self.statement = None

    async def scalar(self, statement):
        self.statement = statement
        return self.value

    async def execute(self, statement):
        self.statement = statement
        return FakeResult(self.value)


def test_candidate_lifecycle_locks_and_refreshes_exam_row():
    exam = SimpleNamespace(id=uuid4())
    db = FakeAsyncSession(exam)
    link = SimpleNamespace(exam_id=exam.id)

    result = asyncio.run(lock_link_exam(db, link))

    assert result is exam
    assert db.statement._for_update_arg is not None
    assert db.statement.get_execution_options()["populate_existing"] is True


def test_exam_cancellation_can_request_the_same_exam_row_lock():
    exam = SimpleNamespace(id=uuid4())
    db = FakeAsyncSession(exam)
    user = SimpleNamespace(id=uuid4(), organization_id=DEFAULT_ORGANIZATION_ID)

    result = asyncio.run(get_owned_exam(db, exam.id, user, for_update=True))

    assert result is exam
    assert db.statement._for_update_arg is not None
