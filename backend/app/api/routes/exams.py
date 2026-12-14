from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...db import get_db
from ...dependencies import get_current_hr
from ...enums import AttemptStatus, ExamStatus
from ...errors import api_error
from ...models import Attempt, Candidate, CandidateProfile, CandidateLink, Exam, HRUser, Option, Question
from ...schemas import (
    CandidateCreate,
    CandidateLinkOut,
    CandidateOut,
    ExamCreate,
    ExamOut,
    ExamUpdate,
    ExamDetailOut,
    QuestionCreate,
    QuestionHRView,
    QuestionUpdate,
)
from ...security import (
    decrypt_candidate_link_token,
    encrypt_candidate_link_token,
    generate_token,
    hash_token,
)
from ...config import get_settings

router = APIRouter(tags=["hr-exams"])


def now_utc():
    return datetime.now(timezone.utc)


async def get_owned_exam(
    db: AsyncSession, exam_id: UUID, user: HRUser, *, for_update: bool = False
) -> Exam:
    stmt = (
        select(Exam)
        .where(Exam.id == exam_id, Exam.organization_id == user.organization_id)
        .options(selectinload(Exam.questions).selectinload(Question.options))
    )
    if for_update:
        stmt = stmt.with_for_update()
    result = await db.execute(stmt)
    exam = result.scalar_one_or_none()
    if not exam:
        raise api_error("EXAM_NOT_FOUND", "Exam not found.", status.HTTP_404_NOT_FOUND)
    return exam


@router.post("/exams", response_model=ExamOut, status_code=status.HTTP_201_CREATED)
async def create_exam(payload: ExamCreate, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = Exam(**payload.model_dump(), created_by=user.id, organization_id=user.organization_id)
    db.add(exam)
    await db.commit()
    await db.refresh(exam)
    return exam


@router.get("/exams", response_model=list[ExamOut])
async def list_exams(user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Exam).where(Exam.organization_id == user.organization_id).order_by(Exam.created_at.desc()))
    return list(result.scalars().all())


@router.get("/exams/{exam_id}", response_model=ExamDetailOut)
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


@router.post("/exams/{exam_id}/unpublish", response_model=ExamOut)
async def unpublish_exam(
    exam_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    # Serialize against candidate start, which locks this same exam row.
    exam = await get_owned_exam(db, exam_id, user, for_update=True)
    if exam.status != ExamStatus.PUBLISHED:
        raise api_error("INVALID_EXAM_STATE", "Only a PUBLISHED exam can be reverted to draft.")

    started_attempt = await db.scalar(
        select(Attempt.id)
        .where(
            Attempt.exam_id == exam.id,
            Attempt.status != AttemptStatus.NOT_STARTED,
        )
        .limit(1)
    )
    if started_attempt:
        raise api_error(
            "EXAM_ALREADY_STARTED",
            "An exam cannot be unpublished after any candidate attempt has started.",
            status.HTTP_409_CONFLICT,
        )

    # Identity verification may have created NOT_STARTED attempt rows. Keep
    # those rows and their invitation links: no question snapshot exists yet,
    # and the attempt can start against the edited exam after republishing.
    exam.status = ExamStatus.CREATED
    await db.commit()
    await db.refresh(exam)
    return exam


@router.post("/exams/{exam_id}/cancel", response_model=ExamOut)
async def cancel_exam(exam_id: UUID, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    # Serialize cancellation against candidate start/verification, which lock
    # this same exam row before creating or activating an attempt.
    exam = await get_owned_exam(db, exam_id, user, for_update=True)
    if exam.status == ExamStatus.CANCELLED:
        return exam
    # The PRD requires both open states to become terminal when HR cancels
    # an exam. The exam row lock serializes this update against candidate start.
    await db.execute(
        update(Attempt)
        .where(
            Attempt.exam_id == exam.id,
            Attempt.status.in_([AttemptStatus.NOT_STARTED, AttemptStatus.IN_PROGRESS]),
        )
        .values(
            status=AttemptStatus.CANCELLED,
            finished_at=now_utc(),
            paused_at=None,
            active_session_id=None,
            session_seen_at=None,
        )
    )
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
    options = [
        Option(
            question_id=question.id,
            text=o.text,
            image_url=o.image_url,
            display_order=o.display_order,
        )
        for o in payload.options
    ]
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
        select(Question)
        .join(Exam, Exam.id == Question.exam_id)
        .where(
            Question.id == question_id,
            Exam.organization_id == user.organization_id,
        )
        .options(
            selectinload(Question.exam),
            selectinload(Question.options),
        )
    )
    question = result.scalar_one_or_none()

    if not question:
        raise api_error(
            "QUESTION_NOT_FOUND",
            "Question not found.",
            status.HTTP_404_NOT_FOUND,
        )

    if question.exam.status != ExamStatus.CREATED:
        raise api_error(
            "EXAM_NOT_EDITABLE",
            "Questions can only be changed while the exam is CREATED.",
            status.HTTP_409_CONFLICT,
        )

    attempt_exists = await db.scalar(
        select(Attempt.id)
        .where(Attempt.exam_id == question.exam_id)
        .limit(1)
    )

    if attempt_exists is not None:
        raise api_error(
            "EXAM_HAS_ATTEMPTS",
            "Questions cannot be changed after an attempt has been created.",
            status.HTTP_409_CONFLICT,
        )

    data = payload.model_dump(exclude_unset=True)

    options_data = data.pop("options", None)
    correct_option_index = data.pop("correct_option_index", None)

    if "text" in data and data["text"] is None:
        raise api_error(
            "INVALID_QUESTION_TEXT",
            "Question text cannot be null.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    if "score" in data and data["score"] is None:
        raise api_error(
            "INVALID_QUESTION_SCORE",
            "Question score cannot be null.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    try:
        for key, value in data.items():
            setattr(question, key, value)

        if options_data is not None:
            # Remove the reference to the old correct option first.
            question.correct_option = None
            await db.flush()

            # Delete old options before creating replacements.
            question.options.clear()
            await db.flush()

            new_options = [
                Option(
                    question_id=question.id,
                    text=option["text"],
                    image_url=option.get("image_url"),
                    display_order=option["display_order"],
                )
                for option in options_data
            ]

            db.add_all(new_options)
            await db.flush()

            # Set the new correct option.
            question.correct_option = new_options[correct_option_index]

        await db.commit()

    except Exception:
        await db.rollback()
        raise

    updated_result = await db.execute(
        select(Question)
        .where(Question.id == question_id)
        .options(selectinload(Question.options))
    )

    return updated_result.scalar_one()




@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_question(
    question_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Question)
        .join(Exam, Exam.id == Question.exam_id)
        .where(
            Question.id == question_id,
            Exam.organization_id == user.organization_id,
        )
        .options(selectinload(Question.exam))
    )

    question = result.scalar_one_or_none()

    if not question:
        raise api_error(
            "QUESTION_NOT_FOUND",
            "Question not found.",
            status.HTTP_404_NOT_FOUND,
        )

    if question.exam.status != ExamStatus.CREATED:
        raise api_error(
            "EXAM_NOT_EDITABLE",
            "Questions can only be changed while the exam is CREATED.",
            status.HTTP_409_CONFLICT,
        )

    attempt_exists = await db.scalar(
        select(Attempt.id)
        .where(Attempt.exam_id == question.exam_id)
        .limit(1)
    )

    if attempt_exists is not None:
        raise api_error(
            "EXAM_HAS_ATTEMPTS",
            "Questions cannot be deleted after an attempt has been created.",
            status.HTTP_409_CONFLICT,
        )

    try:
        await db.delete(question)
        await db.commit()
    except Exception:
        await db.rollback()
        raise



@router.post("/exams/{exam_id}/candidates", response_model=CandidateOut, status_code=status.HTTP_201_CREATED)
def ensure_candidate_add_window_open(exam: Exam) -> None:
    if datetime.now(timezone.utc) >= exam.link_end_at:
        raise api_error(
            "CANDIDATE_WINDOW_CLOSED",
            "Candidates can only be added before the exam link window ends.",
            status.HTTP_409_CONFLICT,
        )


async def create_candidate(exam_id: UUID, payload: CandidateCreate, user: HRUser = Depends(get_current_hr), db: AsyncSession = Depends(get_db)):
    exam = await get_owned_exam(db, exam_id, user)
    if exam.status == ExamStatus.CANCELLED:
        raise api_error("EXAM_CANCELLED", "Cannot add candidates to a cancelled exam.")
    ensure_candidate_add_window_open(exam)
    profile = CandidateProfile(
        organization_id=user.organization_id,
        created_by=user.id,
        **payload.model_dump(),
    )
    db.add(profile)
    await db.flush()
    candidate = Candidate(
        exam_id=exam.id,
        profile_id=profile.id,
        first_name=profile.first_name,
        last_name=profile.last_name,
        email=profile.email,
        phone=profile.phone,
    )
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
    candidate = await db.scalar(
        select(Candidate)
        .where(Candidate.id == candidate_id, Candidate.exam_id == exam.id)
        .with_for_update()
    )
    if not candidate:
        raise api_error("CANDIDATE_NOT_FOUND", "Candidate not found.", status.HTTP_404_NOT_FOUND)

    existing = await db.scalar(
        select(CandidateLink)
        .where(CandidateLink.candidate_id == candidate.id, CandidateLink.exam_id == exam.id)
        .with_for_update()
    )
    raw = None
    if existing and existing.token_encrypted:
        try:
            candidate_token = decrypt_candidate_link_token(existing.token_encrypted)
            if hash_token(candidate_token) == existing.token_hash:
                raw = candidate_token
        except ValueError:
            # A changed SECRET_KEY or an unreadable legacy value requires one safe reissue.
            raw = None

    if raw is None:
        raw = generate_token()
        if existing:
            # Older links only stored a one-way hash. Reissue once, then retain the
            # encrypted token so subsequent requests return this exact same URL.
            existing.token_hash = hash_token(raw)
            existing.token_encrypted = encrypt_candidate_link_token(raw)
        else:
            link = CandidateLink(
                exam_id=exam.id,
                candidate_id=candidate.id,
                token_hash=hash_token(raw),
                token_encrypted=encrypt_candidate_link_token(raw),
            )
            db.add(link)

    await db.commit()
    return CandidateLinkOut(
        candidate_id=candidate.id,
        exam_id=exam.id,
        url=f"{get_settings().CANDIDATE_BASE_URL.rstrip('/')}/{raw}",
    )
