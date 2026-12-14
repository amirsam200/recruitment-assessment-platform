from types import SimpleNamespace
from uuid import UUID

from app.db import get_db
from app.dependencies import get_current_hr
from app.main import app
from app.models import DEFAULT_ORGANIZATION_ID


class _EmptyScalars:
    def all(self):
        return []


class _SummarySession:
    def __init__(self):
        self.values = iter([2, 17, 9, 4])

    async def scalar(self, statement):
        return next(self.values)

    async def scalars(self, statement):
        return _EmptyScalars()


async def _fake_db():
    yield _SummarySession()


def test_hr_dashboard_summary_returns_owned_operational_counts(client):
    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_current_hr] = lambda: SimpleNamespace(id=UUID(int=7), organization_id=DEFAULT_ORGANIZATION_ID)

    response = client.get("/api/v1/hr/dashboard/summary")

    assert response.status_code == 200
    assert response.json() == {
        "active_exams": 2,
        "total_candidates": 17,
        "completed_attempts": 9,
        "pending_decisions": 4,
    }
