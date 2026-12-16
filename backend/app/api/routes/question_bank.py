from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...db import get_db
from ...dependencies import get_current_hr
from ...enums import ExamStatus
from ...errors import api_error
from ...models import (
    Attempt,
    HRUser,
    Option,
    Question,
    QuestionBankItem,
    QuestionBankOption,
    QuestionCategory,
    Exam,
)
from ...schemas import (
    QuestionBankItemCreate,
    QuestionBankItemOut,
    QuestionBankItemUpdate,
    QuestionBankBulkSaveRequest,
    QuestionBankBulkSaveResponse,
    QuestionCategoryCreate,
    QuestionCategoryOut,
    QuestionHRView,
    QuestionBankUsageOut,
)
from .exams import get_owned_exam

router = APIRouter(prefix="/hr", tags=["question-bank"])


async def _load_bank_item(db: AsyncSession, item_id: UUID, organization_id: UUID) -> QuestionBankItem:
    item = await db.scalar(
        select(QuestionBankItem)
        .where(
            QuestionBankItem.id == item_id,
            QuestionBankItem.organization_id == organization_id,
        )
        .options(selectinload(QuestionBankItem.options))
    )
    if not item:
        raise api_error("QUESTION_BANK_ITEM_NOT_FOUND", "Question bank item not found.", status.HTTP_404_NOT_FOUND)
    return item


async def _validate_category(
    db: AsyncSession, category_id: UUID | None, organization_id: UUID
) -> None:
    if category_id is None:
        return
    category = await db.scalar(
        select(QuestionCategory).where(
            QuestionCategory.id == category_id,
            QuestionCategory.organization_id == organization_id,
            QuestionCategory.is_active.is_(True),
        )
    )
    if not category:
        raise api_error("QUESTION_CATEGORY_NOT_FOUND", "Question category not found.", status.HTTP_404_NOT_FOUND)


@router.get("/question-categories", response_model=list[QuestionCategoryOut])
async def list_question_categories(
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    result = await db.scalars(
        select(QuestionCategory)
        .where(
            QuestionCategory.organization_id == user.organization_id,
            QuestionCategory.is_active.is_(True),
        )
        .order_by(QuestionCategory.name)
    )
    return list(result.all())


@router.post(
    "/question-categories",
    response_model=QuestionCategoryOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_question_category(
    payload: QuestionCategoryCreate,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    await _validate_category(db, payload.parent_id, user.organization_id)
    category = QuestionCategory(
        organization_id=user.organization_id,
        created_by=user.id,
        parent_id=payload.parent_id,
        name=payload.name,
        slug=payload.slug,
        is_active=True,
    )
    db.add(category)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise api_error("QUESTION_CATEGORY_SLUG_EXISTS", "A category with this slug already exists in this organization.", status.HTTP_409_CONFLICT)
    await db.refresh(category)
    return category


@router.get("/question-bank", response_model=list[QuestionBankItemOut])
async def list_question_bank(
    search: str | None = Query(default=None, max_length=200),
    category_id: UUID | None = None,
    difficulty: str | None = Query(default=None, pattern="^(EASY|MEDIUM|HARD)$"),
    include_archived: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(QuestionBankItem)
        .where(QuestionBankItem.organization_id == user.organization_id)
        .options(selectinload(QuestionBankItem.options))
    )
    if not include_archived:
        stmt = stmt.where(QuestionBankItem.is_active.is_(True))
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                QuestionBankItem.text.ilike(term),
                QuestionBankItem.skill.ilike(term),
            )
        )
    if category_id:
        stmt = stmt.where(QuestionBankItem.category_id == category_id)
    if difficulty:
        stmt = stmt.where(QuestionBankItem.difficulty == difficulty)
    result = await db.scalars(
        stmt.order_by(QuestionBankItem.updated_at.desc(), QuestionBankItem.id)
        .limit(limit)
        .offset(offset)
    )
    return list(result.all())


@router.get(
    "/question-bank/{item_id}/usage",
    response_model=list[QuestionBankUsageOut],
)
async def get_question_bank_item_usage(
    item_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    # Confirm ownership even when the item has never been used in an exam.
    await _load_bank_item(db, item_id, user.organization_id)
    result = await db.execute(
        select(
            Exam.id.label("exam_id"),
            Exam.title.label("exam_title"),
            Exam.status.label("exam_status"),
            func.min(Question.created_at).label("first_added_at"),
            func.count(Question.id).label("question_count"),
        )
        .join(Question, Question.exam_id == Exam.id)
        .where(
            Question.bank_item_id == item_id,
            Exam.organization_id == user.organization_id,
        )
        .group_by(Exam.id, Exam.title, Exam.status)
        .order_by(func.min(Question.created_at).desc(), Exam.title)
    )
    return [dict(row._mapping) for row in result.all()]


@router.post(
    "/question-bank",
    response_model=QuestionBankItemOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_question_bank_item(
    payload: QuestionBankItemCreate,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    item = await add_question_bank_item(db, payload, user)
    await db.commit()
    return await _load_bank_item(db, item.id, user.organization_id)


async def add_question_bank_item(db: AsyncSession, payload: QuestionBankItemCreate, user: HRUser) -> QuestionBankItem:
    """Shared creation logic (manual creation and accepted AI suggestions). Flushes; the caller commits."""
    await _validate_category(db, payload.category_id, user.organization_id)
    item = QuestionBankItem(
        organization_id=user.organization_id,
        created_by=user.id,
        category_id=payload.category_id,
        text=payload.text.strip(),
        image_url=payload.image_url,
        score=payload.score,
        difficulty=payload.difficulty,
        question_type=payload.question_type,
        skill=payload.skill.strip() if payload.skill else None,
        is_active=True,
    )
    db.add(item)
    await db.flush()
    db.add_all([
        QuestionBankOption(
            question_id=item.id,
            text=option.text,
            image_url=option.image_url,
            display_order=option.display_order,
            is_correct=index == payload.correct_option_index,
        )
        for index, option in enumerate(payload.options)
    ])
    await db.flush()
    return item


@router.get("/question-bank/{item_id}", response_model=QuestionBankItemOut)
async def get_question_bank_item(
    item_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    return await _load_bank_item(db, item_id, user.organization_id)


@router.patch("/question-bank/{item_id}", response_model=QuestionBankItemOut)
async def update_question_bank_item(
    item_id: UUID,
    payload: QuestionBankItemUpdate,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    item = await _load_bank_item(db, item_id, user.organization_id)
    if not item.is_active:
        raise api_error("QUESTION_BANK_ITEM_ARCHIVED", "Archived question bank items cannot be edited.", status.HTTP_409_CONFLICT)

    data = payload.model_dump(exclude_unset=True)
    options_data = data.pop("options", None)
    correct_option_index = data.pop("correct_option_index", None)

    for field in ("text", "score", "difficulty", "question_type"):
        if field in data and data[field] is None:
            raise api_error("INVALID_QUESTION_BANK_UPDATE", f"{field} cannot be null.", status.HTTP_422_UNPROCESSABLE_ENTITY)

    if "category_id" in data:
        await _validate_category(db, data["category_id"], user.organization_id)

    for field, value in data.items():
        setattr(item, field, value.strip() if field in {"text", "skill"} and value else value)

    if options_data is not None:
        item.options.clear()
        await db.flush()
        db.add_all([
            QuestionBankOption(
                question_id=item.id,
                text=option.text,
                image_url=option.image_url,
                display_order=option.display_order,
                is_correct=index == correct_option_index,
            )
            for index, option in enumerate(options_data)
        ])

    await db.commit()
    return await _load_bank_item(db, item.id, user.organization_id)


@router.post("/question-bank/{item_id}/archive", response_model=QuestionBankItemOut)
async def archive_question_bank_item(
    item_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    item = await _load_bank_item(db, item_id, user.organization_id)
    item.is_active = False
    await db.commit()
    return await _load_bank_item(db, item.id, user.organization_id)


@router.post(
    "/exams/{exam_id}/questions/from-bank/{item_id}",
    response_model=QuestionHRView,
    status_code=status.HTTP_201_CREATED,
)
async def add_bank_item_to_exam(
    exam_id: UUID,
    item_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    exam = await get_owned_exam(db, exam_id, user)
    if exam.status != ExamStatus.CREATED:
        raise api_error("EXAM_NOT_EDITABLE", "Questions can only be added to a draft exam.", status.HTTP_409_CONFLICT)

    attempt_exists = await db.scalar(
        select(Attempt.id).where(Attempt.exam_id == exam.id).limit(1)
    )
    if attempt_exists:
        raise api_error("EXAM_HAS_ATTEMPTS", "Questions cannot be changed after an attempt has been created.", status.HTTP_409_CONFLICT)

    item = await _load_bank_item(db, item_id, user.organization_id)
    if not item.is_active:
        raise api_error("QUESTION_BANK_ITEM_ARCHIVED", "Archived questions cannot be added to an exam.", status.HTTP_409_CONFLICT)

    correct_index = next((index for index, option in enumerate(item.options) if option.is_correct), None)
    if correct_index is None:
        raise api_error("QUESTION_BANK_INVALID_ANSWER_KEY", "Question bank item has no correct option.", status.HTTP_409_CONFLICT)

    question = Question(
        exam_id=exam.id,
        bank_item_id=item.id,
        text=item.text,
        image_url=item.image_url,
        score=item.score,
    )
    db.add(question)
    await db.flush()
    options = [
        Option(
            question_id=question.id,
            text=option.text,
            image_url=option.image_url,
            display_order=option.display_order,
        )
        for option in item.options
    ]
    db.add_all(options)
    await db.flush()
    question.correct_option_id = options[correct_index].id
    await db.commit()
    result = await db.execute(
        select(Question)
        .where(Question.id == question.id)
        .options(selectinload(Question.options))
    )
    return result.scalar_one()


async def _copy_exam_question_to_bank(
    db: AsyncSession,
    question: Question,
    user: HRUser,
    *,
    category_id: UUID | None = None,
    difficulty: str = "MEDIUM",
    skill: str | None = None,
) -> QuestionBankItem:
    if question.bank_item_id:
        return await _load_bank_item(db, question.bank_item_id, user.organization_id)

    await _validate_category(db, category_id, user.organization_id)
    correct_index = next(
        (index for index, option in enumerate(question.options) if option.id == question.correct_option_id),
        None,
    )
    if correct_index is None:
        raise api_error("INVALID_CORRECT_OPTION", "Exam question has no valid correct option.", status.HTTP_409_CONFLICT)

    item = QuestionBankItem(
        organization_id=user.organization_id,
        created_by=user.id,
        category_id=category_id,
        text=question.text,
        image_url=question.image_url,
        score=question.score,
        difficulty=difficulty,
        question_type="SINGLE_CHOICE",
        skill=skill.strip() if skill else None,
        is_active=True,
    )
    db.add(item)
    await db.flush()
    db.add_all([
        QuestionBankOption(
            question_id=item.id,
            text=option.text,
            image_url=option.image_url,
            display_order=option.display_order,
            is_correct=index == correct_index,
        )
        for index, option in enumerate(question.options)
    ])
    question.bank_item_id = item.id
    return item


@router.post(
    "/exams/{exam_id}/questions/save-to-bank",
    response_model=QuestionBankBulkSaveResponse,
    status_code=status.HTTP_201_CREATED,
)
async def save_exam_questions_to_bank(
    exam_id: UUID,
    payload: QuestionBankBulkSaveRequest,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    exam = await get_owned_exam(db, exam_id, user)
    await _validate_category(db, payload.category_id, user.organization_id)
    result = await db.scalars(
        select(Question)
        .where(
            Question.exam_id == exam.id,
            Question.id.in_(payload.question_ids),
        )
        .options(selectinload(Question.options))
    )
    questions_by_id = {question.id: question for question in result.all()}
    missing = [question_id for question_id in payload.question_ids if question_id not in questions_by_id]
    if missing:
        raise api_error("QUESTION_NOT_FOUND", "One or more selected questions do not belong to this exam.", status.HTTP_404_NOT_FOUND)

    item_ids: list[UUID] = []
    for question_id in payload.question_ids:
        item = await _copy_exam_question_to_bank(
            db,
            questions_by_id[question_id],
            user,
            category_id=payload.category_id,
            difficulty=payload.difficulty,
            skill=payload.skill,
        )
        item_ids.append(item.id)

    await db.commit()
    items = [await _load_bank_item(db, item_id, user.organization_id) for item_id in item_ids]
    return QuestionBankBulkSaveResponse(saved_count=len(items), items=items)


@router.post(
    "/exams/{exam_id}/questions/{question_id}/save-to-bank",
    response_model=QuestionBankItemOut,
    status_code=status.HTTP_201_CREATED,
)
async def save_exam_question_to_bank(
    exam_id: UUID,
    question_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    exam = await get_owned_exam(db, exam_id, user)
    question = await db.scalar(
        select(Question)
        .where(Question.id == question_id, Question.exam_id == exam.id)
        .options(selectinload(Question.options))
    )
    if not question:
        raise api_error("QUESTION_NOT_FOUND", "Question not found in this exam.", status.HTTP_404_NOT_FOUND)

    item = await _copy_exam_question_to_bank(db, question, user)
    await db.commit()
    return await _load_bank_item(db, item.id, user.organization_id)
