from io import BytesIO
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import FileResponse
from pathlib import Path
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...config import get_settings
from ...db import get_db
from ...dependencies import get_current_hr
from ...enums import AttemptStatus
from ...errors import api_error
from ...models import Attempt, Event, Exam, HRDecision, HRUser, Recording
from ...schemas import (
    AIQueryRequest,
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
from ...services.ai import query_report, summarize_events_with_optional_provider
from ...services.core import expire_if_needed, load_attempt_graph, utcnow

router = APIRouter(prefix="/hr", tags=["hr-review"])


async def get_owned_attempt(db: AsyncSession, attempt_id: UUID, user: HRUser) -> Attempt:
    result = await db.execute(
        select(Attempt)
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Attempt.id == attempt_id, Exam.created_by == user.id)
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
        finished_at=attempt.finished_at,
        current_question_index=attempt.current_question_index,
        score=attempt.score,
        max_score=attempt.max_score,
        recording_status=attempt.recording_status.value if attempt.recording_status else None,
    )


@router.get("/attempts", response_model=list[AttemptListItemOut])
async def list_attempts(exam_id: UUID | None = None, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Attempt)
        .join(Exam, Exam.id == Attempt.exam_id)
        .where(Exam.created_by == user.id)
        .options(selectinload(Attempt.candidate))
    )
    if exam_id:
        stmt = stmt.where(Attempt.exam_id == exam_id)
    result = await db.execute(stmt.order_by(Attempt.started_at.desc().nullslast()))
    attempts = list(result.scalars().all())
    for attempt in attempts:
        await expire_if_needed(db, attempt)
    if attempts:
        await db.commit()
    return [
        AttemptListItemOut(
            attempt=attempt_out(attempt),
            candidate=CandidateOut.model_validate(attempt.candidate),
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
    attempt = await get_owned_attempt(db, attempt_id, user)
    await expire_if_needed(db, attempt)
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
        .where(Recording.id == recording_id, Exam.created_by == user.id)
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
        .where(Recording.id == recording_id, Exam.created_by == user.id)
    )
    recording = result.scalar_one_or_none()
    if not recording:
        raise api_error("RECORDING_NOT_FOUND", "Recording not found.", status.HTTP_404_NOT_FOUND)
    if not recording.storage_key:
        raise api_error("RECORDING_INCOMPLETE", "No playable recording is available.", status.HTTP_404_NOT_FOUND)
    path = (Path(get_settings().RECORDINGS_DIR) / recording.storage_key).resolve()
    root = Path(get_settings().RECORDINGS_DIR).resolve()
    if root not in path.parents or not path.is_file():
        raise api_error("RECORDING_NOT_FOUND", "Recording file not found.", status.HTTP_404_NOT_FOUND)
    return FileResponse(path, media_type="video/webm", content_disposition_type="inline")


@router.get("/reports/excel")
async def export_excel(exam_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await db.scalar(select(Exam).where(Exam.id == exam_id, Exam.created_by == user.id))
    if not exam:
        raise api_error("EXAM_NOT_FOUND", "Exam not found.", status.HTTP_404_NOT_FOUND)
    result = await db.execute(
        select(Attempt)
        .where(Attempt.exam_id == exam.id)
        .options(selectinload(Attempt.candidate), selectinload(Attempt.events), selectinload(Attempt.recordings), selectinload(Attempt.decision))
        .order_by(Attempt.started_at.asc().nulls_last(), Attempt.id)
    )
    attempts = list(result.scalars().all())
    for attempt in attempts:
        await expire_if_needed(db, attempt)
    await db.commit()

    wb = Workbook()
    ws = wb.active
    ws.title = "Attempts"
    headers = ["attempt_id", "candidate", "email", "phone", "status", "score", "max_score", "event_count", "recording_status", "decision"]
    ws.append(headers)
    for attempt in attempts:
        rec_status = attempt.recording_status.value if attempt.recording_status else ""
        ws.append([
            str(attempt.id),
            f"{attempt.candidate.first_name} {attempt.candidate.last_name}",
            attempt.candidate.email or "",
            attempt.candidate.phone or "",
            attempt.status.value,
            float(attempt.score) if attempt.score is not None else "",
            float(attempt.max_score) if attempt.max_score is not None else "",
            len(attempt.events),
            rec_status,
            attempt.decision.decision.value if attempt.decision else "",
        ])
    for col in range(1, ws.max_column + 1):
        ws.column_dimensions[get_column_letter(col)].width = min(max(len(str(ws.cell(1, col).value)) + 2, 12), 28)

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="exam_{exam.id}.xlsx"'},
    )


@router.post("/attempts/{attempt_id}/ai-summary")
async def ai_summary(attempt_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    attempt = await get_owned_attempt(db, attempt_id, user)
    events = [
        {
            "type": e.type.value,
            "started_at": e.started_at.isoformat(),
            "duration_ms": e.duration_ms,
            "metadata": e.event_metadata,
        }
        for e in attempt.events
    ]
    available, summary, reason = await summarize_events_with_optional_provider(events)
    return {"available": available, "summary": summary, "reason": reason}


@router.post("/reports/query")
async def report_query(payload: AIQueryRequest, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await db.scalar(select(Exam).where(Exam.id == payload.exam_id, Exam.created_by == user.id))
    if not exam:
        raise api_error("EXAM_NOT_FOUND", "Exam not found.", status.HTTP_404_NOT_FOUND)
    return await query_report(db, payload.exam_id, payload.question)
