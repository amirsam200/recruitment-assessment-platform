import asyncio
from types import SimpleNamespace
from uuid import UUID

from app.enums import AttemptStatus, ExamStatus, HRDecisionValue
from app.models import DEFAULT_ORGANIZATION_ID
from app.api.routes import hr_review


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _AnalyticsSession:
    def __init__(self):
        exam_id = UUID(int=101)
        self.results = iter([
            _Rows([SimpleNamespace(
                id=exam_id,
                title="آزمون تحلیل داده",
                status=ExamStatus.PUBLISHED,
                candidate_count=5,
            )]),
            _Rows([
                SimpleNamespace(
                    exam_id=exam_id,
                    status=AttemptStatus.SUBMITTED,
                    attempt_count=2,
                    scored_count=2,
                    average_score_percentage=75.0,
                ),
                SimpleNamespace(
                    exam_id=exam_id,
                    status=AttemptStatus.TIMED_OUT,
                    attempt_count=1,
                    scored_count=1,
                    average_score_percentage=25.0,
                ),
                SimpleNamespace(
                    exam_id=exam_id,
                    status=AttemptStatus.IN_PROGRESS,
                    attempt_count=1,
                    scored_count=0,
                    average_score_percentage=None,
                ),
                SimpleNamespace(
                    exam_id=exam_id,
                    status=AttemptStatus.NOT_STARTED,
                    attempt_count=1,
                    scored_count=0,
                    average_score_percentage=None,
                ),
            ]),
            _Rows([SimpleNamespace(
                exam_id=exam_id,
                decision=HRDecisionValue.ACCEPT,
                decision_count=1,
            )]),
            _Rows([SimpleNamespace(exam_id=exam_id, pending_count=2)]),
        ])


    async def execute(self, statement):
        return next(self.results)


def test_hr_dashboard_analytics_aggregates_exam_metrics(monkeypatch):
    async def no_expiry(*args, **kwargs):
        return None

    monkeypatch.setattr(hr_review, "expire_due_attempts", no_expiry)
    result = asyncio.run(hr_review.dashboard_analytics(
        user=SimpleNamespace(organization_id=DEFAULT_ORGANIZATION_ID),
        db=_AnalyticsSession(),
    ))

    assert result["summary"]["total_exams"] == 1
    assert result["summary"]["active_exams"] == 1
    assert result["summary"]["total_candidates"] == 5
    assert result["summary"]["total_attempts"] == 5
    assert result["summary"]["started_attempts"] == 4
    assert result["summary"]["start_rate"] == 80.0
    assert result["summary"]["completed_attempts"] == 3
    assert result["summary"]["completion_rate"] == 60.0
    assert result["summary"]["scored_attempts"] == 3
    assert result["summary"]["average_score_percentage"] == 58.3
    assert result["summary"]["pending_decisions"] == 2
    assert result["summary"]["decisions"]["ACCEPT"] == 1
    assert result["exams"][0]["status_counts"]["SUBMITTED"] == 2
    assert result["exams"][0]["status_counts"]["IN_PROGRESS"] == 1
    assert result["exams"][0]["status_counts"]["NOT_STARTED"] == 1
    assert result["exams"][0]["started_attempts"] == 4
    assert result["exams"][0]["start_rate"] == 80.0
    assert result["exams"][0]["completion_rate"] == 60.0
