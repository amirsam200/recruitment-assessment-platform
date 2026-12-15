from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...services.storage import get_storage, run_storage
from ...db import get_db
from ...dependencies import get_current_hr
from ...enums import AttemptStatus, ExamStatus, HRDecisionValue, RecordingStatus
from ...errors import api_error
from ...models import Attempt, Candidate, Event, Exam, HRDecision, HRUser, Question, Recording
from ...schemas import (
    AIQueryRequest,
    AgentInvestigationRequest,
    AnswerOut,
    AttemptDetailOut,
    AttemptListItemOut,
    AttemptOut,
    CandidateOut,
    EventOut,
    HRDecisionOut,
    HRDecisionRequest,
    RecordingOut,
)
from ...services.ai import build_event_summary_input, query_report, summarize_events_with_optional_provider
from ...services.attempt_expiry import expire_due_attempts
from ...services.agent.llm_planner import make_planner
from ...services.agent.runner import run_investigation
from ...services.agent.snapshot import load_exam_snapshot
from ...services.excel_export import build_headers, build_rows, write_workbook
from ...services.core import expire_if_needed, load_attempt_graph, utcnow

router = APIRouter(prefix="/hr", tags=["hr-review"])


async def get_owned_attempt(db: AsyncSession, attempt_id: UUID, user: HRUser) -> Attempt:
    result = await db.execute(
        select(Attempt)
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Attempt.id == attempt_id, Exam.organization_id == user.organization_id)
        .options(
            selectinload(Attempt.candidate),
            selectinload(Attempt.events),
            selectinload(Attempt.recordings),
            selectinload(Attempt.decision),
            selectinload(Attempt.answers),
        )
    )
    attempt = result.scalar_one_or_none()
    if not attempt:
        raise api_error("ATTEMPT_NOT_FOUND", "Attempt not found.", status.HTTP_404_NOT_FOUND)
    return attempt


def attempt_out(attempt: Attempt) -> AttemptOut:
    return AttemptOut(
        id=attempt.id,
        exam_id=attempt.exam_id,
        candidate_id=attempt.candidate_id,
        status=attempt.status,
        started_at=attempt.started_at,
        deadline_at=attempt.deadline_at,
        paused_at=attempt.paused_at,
        finished_at=attempt.finished_at,
        current_question_index=attempt.current_question_index,
        score=attempt.score,
        max_score=attempt.max_score,
        recording_status=attempt.recording_status.value if attempt.recording_status else None,
    )


@router.get("/attempts", response_model=list[AttemptListItemOut])
async def list_attempts(
    exam_id: UUID | None = None,
    attempt_status: AttemptStatus | None = None,
    recording_complete: bool | None = None,
    decision: str | None = None,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    await expire_due_attempts(db, organization_id=user.organization_id, exam_id=exam_id, apply=True)
    stmt = (
        select(Attempt)
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Exam.organization_id == user.organization_id)
        .options(selectinload(Attempt.candidate), selectinload(Attempt.decision))
    )
    if exam_id:
        stmt = stmt.where(Attempt.exam_id == exam_id)
    if attempt_status:
        stmt = stmt.where(Attempt.status == attempt_status)
    if recording_complete is True:
        stmt = stmt.where(Attempt.recording_status == RecordingStatus.COMPLETE)
    elif recording_complete is False:
        stmt = stmt.where(
            or_(
                Attempt.recording_status.is_(None),
                Attempt.recording_status != RecordingStatus.COMPLETE,
            )
        )
    if decision is not None:
        stmt = stmt.outerjoin(HRDecision, HRDecision.attempt_id == Attempt.id)
        if decision == "UNSET":
            stmt = stmt.where(HRDecision.id.is_(None))
        elif decision in {item.value for item in HRDecisionValue}:
            stmt = stmt.where(HRDecision.decision == HRDecisionValue(decision))
        else:
            raise api_error(
                "INVALID_DECISION_FILTER",
                "decision must be UNSET, ACCEPT, REJECT, or NEEDS_REVIEW.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    result = await db.execute(stmt.order_by(Attempt.started_at.desc().nullslast()))
    attempts = list(result.scalars().all())
    return [
        AttemptListItemOut(
            attempt=attempt_out(attempt),
            candidate=CandidateOut.model_validate(attempt.candidate),
            decision=attempt.decision.decision if attempt.decision else None,
        )
        for attempt in attempts
    ]


@router.get("/attempts/{attempt_id}", response_model=AttemptDetailOut)
async def get_attempt_detail(attempt_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    attempt = await get_owned_attempt(db, attempt_id, user)
    await expire_if_needed(db, attempt)
    loaded = await load_attempt_graph(db, attempt.id)
    if not loaded:
        raise api_error("ATTEMPT_NOT_FOUND", "Attempt not found.", status.HTTP_404_NOT_FOUND)
    return AttemptDetailOut(
        attempt=attempt_out(loaded),
        candidate=CandidateOut.model_validate(loaded.candidate),
        events=[
            EventOut(
                id=e.id,
                type=e.type,
                started_at=e.started_at,
                duration_ms=e.duration_ms,
                metadata=e.event_metadata,
            )
            for e in loaded.events
        ],
        recordings=[RecordingOut.model_validate(r) for r in loaded.recordings],
        decision=HRDecisionOut.model_validate(loaded.decision) if loaded.decision else None,
        answers=[AnswerOut.model_validate(a) for a in loaded.answers],
    )


@router.put("/attempts/{attempt_id}/decision", response_model=HRDecisionOut)
async def set_decision(
    attempt_id: UUID,
    payload: HRDecisionRequest,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    # Check tenant ownership before expiry handling, which may commit.
    owned_attempt = await db.scalar(
        select(Attempt)
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Attempt.id == attempt_id, Exam.organization_id == user.organization_id)
    )
    if not owned_attempt:
        raise api_error("ATTEMPT_NOT_FOUND", "Attempt not found.", status.HTTP_404_NOT_FOUND)

    # Expiry handling can commit and release row locks. Run it before taking the
    # final decision lock, then reload the decision under that lock.
    await expire_if_needed(db, owned_attempt)

    result = await db.execute(
        select(Attempt)
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Attempt.id == attempt_id, Exam.organization_id == user.organization_id)
        .options(selectinload(Attempt.decision))
        .execution_options(populate_existing=True)
        .with_for_update(of=Attempt)
    )
    attempt = result.scalar_one_or_none()
    if not attempt:
        raise api_error("ATTEMPT_NOT_FOUND", "Attempt not found.", status.HTTP_404_NOT_FOUND)
    if attempt.status not in {AttemptStatus.SUBMITTED, AttemptStatus.TIMED_OUT, AttemptStatus.INTERRUPTED}:
        raise api_error("DECISION_NOT_ALLOWED", "HR decision is only allowed after submission, timeout, or interruption.")
    decision = attempt.decision
    now = utcnow()
    if decision:
        decision.decision = payload.decision
        decision.decided_by = user.id
        decision.decided_at = now
    else:
        decision = HRDecision(
            attempt_id=attempt.id,
            decision=payload.decision,
            decided_by=user.id,
            decided_at=now,
        )
        db.add(decision)
    await db.commit()
    await db.refresh(decision)
    return decision


@router.get("/recordings/{recording_id}/playback")
async def recording_playback(recording_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Recording)
        .join(Attempt, Attempt.id == Recording.attempt_id)
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Recording.id == recording_id, Exam.organization_id == user.organization_id)
    )
    recording = result.scalar_one_or_none()
    if not recording:
        raise api_error("RECORDING_NOT_FOUND", "Recording not found.", status.HTTP_404_NOT_FOUND)
    if not recording.storage_key:
        raise api_error("RECORDING_INCOMPLETE", "No playable recording is available.", status.HTTP_404_NOT_FOUND)
    return {
        "recording_id": str(recording.id),
        "storage_key": recording.storage_key,
        "status": recording.status.value,
        "playback_url": f"/api/v1/hr/recordings/{recording.id}/file",
    }


@router.get("/recordings/{recording_id}/file")
async def recording_file(recording_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Recording)
        .join(Attempt, Attempt.id == Recording.attempt_id)
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Recording.id == recording_id, Exam.organization_id == user.organization_id)
    )
    recording = result.scalar_one_or_none()
    if not recording:
        raise api_error("RECORDING_NOT_FOUND", "Recording not found.", status.HTTP_404_NOT_FOUND)
    if not recording.storage_key:
        raise api_error("RECORDING_INCOMPLETE", "No playable recording is available.", status.HTTP_404_NOT_FOUND)
    try:
        return await run_storage(get_storage().recording_response, recording.storage_key)
    except (FileNotFoundError, ValueError):
        raise api_error("RECORDING_NOT_FOUND", "Recording file not found.", status.HTTP_404_NOT_FOUND)


@router.get("/reports/excel")
async def export_excel(exam_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await db.scalar(select(Exam).where(Exam.id == exam_id, Exam.organization_id == user.organization_id))
    if not exam:
        raise api_error("EXAM_NOT_FOUND", "Exam not found.", status.HTTP_404_NOT_FOUND)

    attempts_result = await db.execute(
        select(Attempt)
        .where(Attempt.exam_id == exam.id)
        .options(
            selectinload(Attempt.candidate),
            selectinload(Attempt.events),
            selectinload(Attempt.recordings),
            selectinload(Attempt.decision),
            selectinload(Attempt.answers),
        )
    )
    attempts = list(attempts_result.scalars().all())
    questions_result = await db.execute(
        select(Question)
        .where(Question.exam_id == exam.id)
        .options(selectinload(Question.options))
    )
    questions = list(questions_result.scalars().all())

    for attempt in attempts:
        await expire_if_needed(db, attempt)
    await db.commit()

    headers = build_headers(questions)
    rows = build_rows(exam, questions, attempts)
    return Response(
        content=write_workbook(headers, rows),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="exam_{exam.id}.xlsx"'},
    )


@router.post("/attempts/{attempt_id}/ai-summary")
async def ai_summary(attempt_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    attempt = await get_owned_attempt(db, attempt_id, user)
    # Only event type, Tehran timestamp and duration may leave this service.
    events = build_event_summary_input(attempt.events)
    available, summary, reason = await summarize_events_with_optional_provider(events)
    return {"available": available, "summary": summary, "reason": reason}


@router.post("/reports/query")
async def report_query(payload: AIQueryRequest, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await db.scalar(select(Exam).where(Exam.id == payload.exam_id, Exam.organization_id == user.organization_id))
    if not exam:
        raise api_error("EXAM_NOT_FOUND", "Exam not found.", status.HTTP_404_NOT_FOUND)
    return await query_report(db, payload.exam_id, payload.question)


@router.post("/agent/investigate")
async def agent_investigate(payload: AgentInvestigationRequest, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    # Read-only: no database writes. With a configured provider the LLM planner sees only the
    # privacy-filtered trace (Spec 09); otherwise no network call is made.
    exam = await db.scalar(select(Exam).where(Exam.id == payload.exam_id, Exam.organization_id == user.organization_id))
    if not exam:
        raise api_error("EXAM_NOT_FOUND", "Exam not found.", status.HTTP_404_NOT_FOUND)
    snapshot = await load_exam_snapshot(db, payload.exam_id)
    return (await run_investigation(snapshot, payload.question, make_planner())).to_dict()




@router.get("/dashboard/analytics")
async def dashboard_analytics(user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    """Return organization-scoped, pre-aggregated metrics for the HR overview."""
    await expire_due_attempts(db, organization_id=user.organization_id, apply=True)

    completed_statuses = {
        AttemptStatus.SUBMITTED,
        AttemptStatus.TIMED_OUT,
        AttemptStatus.INTERRUPTED,
    }
    started_statuses = {
        AttemptStatus.IN_PROGRESS,
        AttemptStatus.SUBMITTED,
        AttemptStatus.TIMED_OUT,
        AttemptStatus.INTERRUPTED,
    }
    all_statuses = list(AttemptStatus)
    score_is_valid = and_(Attempt.score.is_not(None), Attempt.max_score > 0)
    score_percentage = case(
        (score_is_valid, Attempt.score * 100 / func.nullif(Attempt.max_score, 0)),
        else_=None,
    )

    exam_result = await db.execute(
        select(
            Exam.id,
            Exam.title,
            Exam.status,
            func.count(Candidate.id).label("candidate_count"),
        )
        .outerjoin(Candidate, Candidate.exam_id == Exam.id)
        .where(Exam.organization_id == user.organization_id)
        .group_by(Exam.id)
        .order_by(Exam.created_at.desc())
    )
    exam_rows = exam_result.all()

    attempt_result = await db.execute(
        select(
            Attempt.exam_id,
            Attempt.status,
            func.count(Attempt.id).label("attempt_count"),
            func.count(case((score_is_valid, 1))).label("scored_count"),
            func.avg(score_percentage).label("average_score_percentage"),
        )
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Exam.organization_id == user.organization_id)
        .group_by(Attempt.exam_id, Attempt.status)
    )
    attempt_rows = attempt_result.all()

    decision_result = await db.execute(
        select(
            Attempt.exam_id,
            HRDecision.decision,
            func.count(HRDecision.id).label("decision_count"),
        )
        .join(HRDecision, HRDecision.attempt_id == Attempt.id)
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Exam.organization_id == user.organization_id)
        .group_by(Attempt.exam_id, HRDecision.decision)
    )
    decision_rows = decision_result.all()

    pending_result = await db.execute(
        select(
            Attempt.exam_id,
            func.count(Attempt.id).label("pending_count"),
        )
        .join(Exam, Exam.id == Attempt.exam_id)
        .outerjoin(HRDecision, HRDecision.attempt_id == Attempt.id)
        .where(
            Exam.organization_id == user.organization_id,
            Attempt.status.in_(list(completed_statuses)),
            HRDecision.id.is_(None),
        )
        .group_by(Attempt.exam_id)
    )
    pending_rows = pending_result.all()

    exams_by_id = {}
    for row in exam_rows:
        exams_by_id[row.id] = {
            "exam_id": str(row.id),
            "title": row.title,
            "status": row.status.value,
            "candidate_count": int(row.candidate_count or 0),
            "attempt_count": 0,
            "started_attempts": 0,
            "start_rate": 0.0,
            "completed_attempts": 0,
            "scored_attempts": 0,
            "average_score_percentage": None,
            "completion_rate": 0.0,
            "pending_decisions": 0,
            "decisions": {"ACCEPT": 0, "REJECT": 0, "NEEDS_REVIEW": 0},
            "status_counts": {item.value: 0 for item in all_statuses},
            "_weighted_score_total": 0.0,
        }

    for row in attempt_rows:
        item = exams_by_id.get(row.exam_id)
        if item is None:
            continue
        count = int(row.attempt_count or 0)
        scored = int(row.scored_count or 0)
        item["attempt_count"] += count
        item["status_counts"][row.status.value] = count
        if row.status in started_statuses:
            item["started_attempts"] += count
        if row.status in completed_statuses:
            item["completed_attempts"] += count
        if scored and row.average_score_percentage is not None:
            item["scored_attempts"] += scored
            item["_weighted_score_total"] += float(row.average_score_percentage) * scored

    for row in decision_rows:
        item = exams_by_id.get(row.exam_id)
        if item is not None:
            item["decisions"][row.decision.value] = int(row.decision_count or 0)

    for row in pending_rows:
        item = exams_by_id.get(row.exam_id)
        if item is not None:
            item["pending_decisions"] = int(row.pending_count or 0)

    status_totals = {item.value: 0 for item in all_statuses}
    totals = {
        "total_exams": len(exams_by_id),
        "active_exams": 0,
        "total_candidates": 0,
        "total_attempts": 0,
        "started_attempts": 0,
        "start_rate": 0.0,
        "completed_attempts": 0,
        "scored_attempts": 0,
        "pending_decisions": 0,
        "decisions": {"ACCEPT": 0, "REJECT": 0, "NEEDS_REVIEW": 0},
        "status_counts": status_totals,
        "_weighted_score_total": 0.0,
    }

    exam_items = []
    for item in exams_by_id.values():
        item["completion_rate"] = round(
            item["completed_attempts"] / item["attempt_count"] * 100, 1
        ) if item["attempt_count"] else 0.0
        item["start_rate"] = round(
            item["started_attempts"] / item["candidate_count"] * 100, 1
        ) if item["candidate_count"] else 0.0
        weighted_score_total = item.pop("_weighted_score_total")
        if item["scored_attempts"]:
            item["average_score_percentage"] = round(
                weighted_score_total / item["scored_attempts"], 1
            )
        else:
            item["average_score_percentage"] = None
        totals["_weighted_score_total"] += weighted_score_total
        totals["active_exams"] += item["status"] == ExamStatus.PUBLISHED.value
        totals["total_candidates"] += item["candidate_count"]
        totals["total_attempts"] += item["attempt_count"]
        totals["started_attempts"] += item["started_attempts"]
        totals["completed_attempts"] += item["completed_attempts"]
        totals["scored_attempts"] += item["scored_attempts"]
        totals["pending_decisions"] += item["pending_decisions"]
        for decision, count in item["decisions"].items():
            totals["decisions"][decision] += count
        for attempt_status, count in item["status_counts"].items():
            totals["status_counts"][attempt_status] += count
        exam_items.append(item)

    totals["completion_rate"] = round(
        totals["completed_attempts"] / totals["total_attempts"] * 100, 1
    ) if totals["total_attempts"] else 0.0
    totals["start_rate"] = round(
        totals["started_attempts"] / totals["total_candidates"] * 100, 1
    ) if totals["total_candidates"] else 0.0
    totals["average_score_percentage"] = round(
        totals.pop("_weighted_score_total") / totals["scored_attempts"], 1
    ) if totals["scored_attempts"] else None

    return {"summary": totals, "exams": exam_items}


@router.get("/dashboard/summary")
async def dashboard_summary(user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    await expire_due_attempts(db, organization_id=user.organization_id, apply=True)
    completed_statuses = [
        AttemptStatus.SUBMITTED,
        AttemptStatus.TIMED_OUT,
        AttemptStatus.INTERRUPTED,
    ]
    active_exams = await db.scalar(
        select(func.count(Exam.id)).where(
            Exam.organization_id == user.organization_id,
            Exam.status == ExamStatus.PUBLISHED,
        )
    )
    total_candidates = await db.scalar(
        select(func.count(Candidate.id))
        .join(Exam, Exam.id == Candidate.exam_id)
        .where(Exam.organization_id == user.organization_id)
    )
    completed_attempts = await db.scalar(
        select(func.count(Attempt.id))
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(
            Exam.organization_id == user.organization_id,
            Attempt.status.in_(completed_statuses),
        )
    )
    pending_decisions = await db.scalar(
        select(func.count(Attempt.id))
        .join(Exam, Exam.id == Attempt.exam_id)
        .outerjoin(HRDecision, HRDecision.attempt_id == Attempt.id)
        .where(
            Exam.organization_id == user.organization_id,
            Attempt.status.in_(completed_statuses),
            HRDecision.id.is_(None),
        )
    )
    return {
        "active_exams": int(active_exams or 0),
        "total_candidates": int(total_candidates or 0),
        "completed_attempts": int(completed_attempts or 0),
        "pending_decisions": int(pending_decisions or 0),
    }
