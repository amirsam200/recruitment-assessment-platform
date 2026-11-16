from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...db import get_db
from ...dependencies import get_current_hr
from ...enums import AttemptStatus, ExamStatus
from ...errors import api_error
from ...models import Attempt, Candidate, CandidateLink, Exam, HRUser, Option, Question
from ...schemas import (
    CandidateCreate,
    CandidateLinkOut,
    CandidateOut,
    ExamCreate,
    ExamOut,
    ExamUpdate,
    QuestionCreate,
    QuestionHRView,
    QuestionUpdate,
)
from ...security import generate_token, hash_token
from ...config import get_settings

router = APIRouter(tags=["hr-exams"])


def now_utc():
    return datetime.now(timezone.utc)


async def get_owned_exam(db: AsyncSession, exam_id: UUID, user: HRUser) -> Exam:
    result = await db.execute(
        select(Exam).where(Exam.id == exam_id, Exam.created_by == user.id).options(selectinload(Exam.questions).selectinload(Question.options))
    )
    exam = result.scalar_one_or_none()
    if not exam:
        raise api_error("EXAM_NOT_FOUND", "Exam not found.", status.HTTP_404_NOT_FOUND)
    return exam


@router.post("/exams", response_model=ExamOut, status_code=status.HTTP_201_CREATED)
async def create_exam(payload: ExamCreate, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = Exam(**payload.model_dump(), created_by=user.id)
    db.add(exam)
    await db.commit()
    await db.refresh(exam)
    return exam


@router.get("/exams", response_model=list[ExamOut])
async def list_exams(user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Exam).where(Exam.created_by == user.id).order_by(Exam.created_at.desc()))
    return list(result.scalars().all())


@router.get("/exams/{exam_id}", response_model=ExamOut)
async def get_exam(exam_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    return await get_owned_exam(db, exam_id, user)


@router.patch("/exams/{exam_id}", response_model=ExamOut)
async def update_exam(exam_id: UUID, payload: ExamUpdate, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await get_owned_exam(db, exam_id, user)
    if exam.status != ExamStatus.CREATED:
        raise api_error("EXAM_NOT_EDITABLE", "Only a CREATED exam can be edited.")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(exam, key, value)
    if exam.link_end_at <= exam.link_start_at:
        raise api_error("INVALID_LINK_WINDOW", "link_end_at must be after link_start_at.")
    await db.commit()
    await db.refresh(exam)
    return exam


@router.post("/exams/{exam_id}/publish", response_model=ExamOut)
async def publish_exam(exam_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await get_owned_exam(db, exam_id, user)
    if exam.status != ExamStatus.CREATED:
        raise api_error("INVALID_EXAM_STATE", "Only a CREATED exam can be published.")
    if not exam.questions:
        raise api_error("NO_QUESTIONS", "An exam needs at least one question before publishing.")
    for question in exam.questions:
        if not 2 <= len(question.options) <= 6:
            raise api_error("INVALID_OPTIONS", "Every question must have 2 to 6 options.")
        option_ids = {option.id for option in question.options}
        if question.correct_option_id not in option_ids:
            raise api_error("INVALID_CORRECT_OPTION", "Every question must have one correct option.")
    if exam.link_end_at <= now_utc():
        raise api_error("LINK_WINDOW_EXPIRED", "The exam link window has already ended.")
    exam.status = ExamStatus.PUBLISHED
    await db.commit()
    await db.refresh(exam)
    return exam


@router.post("/exams/{exam_id}/cancel", response_model=ExamOut)
async def cancel_exam(exam_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await get_owned_exam(db, exam_id, user)
    if exam.status == ExamStatus.CANCELLED:
        return exam
    active = await db.scalar(
        select(Attempt.id).where(Attempt.exam_id == exam.id, Attempt.status == AttemptStatus.IN_PROGRESS).limit(1)
    )
    if active:
        raise api_error("ACTIVE_ATTEMPT_EXISTS", "The exam cannot be cancelled while an attempt is in progress.")
    exam.status = ExamStatus.CANCELLED
    await db.commit()
    await db.refresh(exam)
    return exam


@router.post("/exams/{exam_id}/questions", response_model=QuestionHRView, status_code=status.HTTP_201_CREATED)
async def create_question(
    exam_id: UUID,
    payload: QuestionCreate,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    exam = await get_owned_exam(db, exam_id, user)
    if exam.status != ExamStatus.CREATED:
        raise api_error("EXAM_NOT_EDITABLE", "Questions can only be changed while the exam is CREATED.")

    question = Question(exam_id=exam.id, text=payload.text, image_url=payload.image_url, score=payload.score)
    db.add(question)
    await db.flush()
    options = [Option(question_id=question.id, text=o.text, display_order=o.display_order) for o in payload.options]
    db.add_all(options)
    await db.flush()
    question.correct_option_id = options[payload.correct_option_index].id
    await db.commit()
    result = await db.execute(select(Question).where(Question.id == question.id).options(selectinload(Question.options)))
    return result.scalar_one()


@router.patch("/questions/{question_id}", response_model=QuestionHRView)
async def update_question(
    question_id: UUID,
    payload: QuestionUpdate,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Question).join(Exam, Exam.id == Question.exam_id).where(Question.id == question_id, Exam.created_by == user.id).options(selectinload(Question.exam), selectinload(Question.options))
    )
    question = result.scalar_one_or_none()
    if not question:
        raise api_error("QUESTION_NOT_FOUND", "Question not found.", status.HTTP_404_NOT_FOUND)
    if question.exam.status != ExamStatus.CREATED:
        raise api_error("EXAM_NOT_EDITABLE", "Questions can only be changed while the exam is CREATED.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(question, key, value)
    await db.commit()
    await db.refresh(question)
    return question


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_question(question_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Question).join(Exam, Exam.id == Question.exam_id).where(Question.id == question_id, Exam.created_by == user.id).options(selectinload(Question.exam))
    )
    question = result.scalar_one_or_none()
    if not question:
        raise api_error("QUESTION_NOT_FOUND", "Question not found.", status.HTTP_404_NOT_FOUND)
    if question.exam.status != ExamStatus.CREATED:
        raise api_error("EXAM_NOT_EDITABLE", "Questions can only be changed while the exam is CREATED.")
    await db.delete(question)
    await db.commit()


@router.post("/exams/{exam_id}/candidates", response_model=CandidateOut, status_code=status.HTTP_201_CREATED)
async def create_candidate(exam_id: UUID, payload: CandidateCreate, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await get_owned_exam(db, exam_id, user)
    if exam.status == ExamStatus.CANCELLED:
        raise api_error("EXAM_CANCELLED", "Cannot add candidates to a cancelled exam.")
    candidate = Candidate(exam_id=exam.id, **payload.model_dump())
    db.add(candidate)
    await db.commit()
    await db.refresh(candidate)
    return candidate


@router.get("/exams/{exam_id}/candidates", response_model=list[CandidateOut])
async def list_candidates(exam_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await get_owned_exam(db, exam_id, user)
    result = await db.execute(select(Candidate).where(Candidate.exam_id == exam.id).order_by(Candidate.created_at))
    return list(result.scalars().all())


@router.post("/exams/{exam_id}/candidates/{candidate_id}/link", response_model=CandidateLinkOut)
async def create_candidate_link(exam_id: UUID, candidate_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await get_owned_exam(db, exam_id, user)
    if exam.status != ExamStatus.PUBLISHED:
        raise api_error("EXAM_NOT_PUBLISHED", "Candidate links can only be generated for a published exam.")
    candidate = await db.scalar(select(Candidate).where(Candidate.id == candidate_id, Candidate.exam_id == exam.id))
    if not candidate:
        raise api_error("CANDIDATE_NOT_FOUND", "Candidate not found.", status.HTTP_404_NOT_FOUND)
    existing = await db.scalar(select(CandidateLink).where(CandidateLink.candidate_id == candidate.id, CandidateLink.exam_id == exam.id))
    if existing:
        raise api_error("LINK_EXISTS", "A candidate link already exists for this candidate.")
    raw = generate_token()
    link = CandidateLink(exam_id=exam.id, candidate_id=candidate.id, token_hash=hash_token(raw))
    db.add(link)
    await db.commit()
    return CandidateLinkOut(candidate_id=candidate.id, exam_id=exam.id, url=f"{get_settings().CANDIDATE_BASE_URL.rstrip('/')}/{raw}")
