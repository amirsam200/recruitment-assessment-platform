"""Question author agent + knowledge base routes (Spec 11).

An optional extra beyond the MVP that conflicts with okala-exam.pdf §7.6 / DD-21. AI_QUESTION_AGENT_ENABLED
is false by default; enable it explicitly to expose these routes. When disabled, every route below except
/hr/features returns 404 FEATURE_DISABLED. Organization-scoped like question_bank.py.
Nothing reaches the question bank without HR accepting a suggestion; it never touches exams or candidates.
"""

from datetime import datetime, timezone
from pathlib import PurePath
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import get_settings
from ...db import get_db
from ...dependencies import get_current_hr
from ...errors import api_error
from ...models import HRUser, KnowledgeChunk, KnowledgeDocument, QuestionBankItem, QuestionCategory, QuestionSuggestion
from ...schemas import (
    KnowledgeDocumentCreate,
    QuestionBankItemCreate,
    QuestionBankItemOut,
    QuestionSuggestionAccept,
    QuestionSuggestRequest,
)
from ...services.question_author.agent import AuthorRequest, author_questions
from ...services.question_author.knowledge import ALLOWED_EXTENSIONS, MAX_DOCUMENT_BYTES, add_document
from ...services.question_author.retriever import KeywordRetriever
from .question_bank import _load_bank_item, _validate_category, add_question_bank_item

EXCERPT_CHARS = 200


def require_question_agent() -> None:
    if not get_settings().AI_QUESTION_AGENT_ENABLED:
        raise api_error("FEATURE_DISABLED", "This feature is not enabled.", status.HTTP_404_NOT_FOUND)


features_router = APIRouter(prefix="/hr", tags=["features"])
# The flag dependency runs before authentication, so a disabled feature is indistinguishable from a missing one.
router = APIRouter(prefix="/hr", tags=["question-author"], dependencies=[Depends(require_question_agent)])


@features_router.get("/features")
async def hr_features(user: HRUser = Depends(get_current_hr)):
    return {"question_agent": bool(get_settings().AI_QUESTION_AGENT_ENABLED)}


# --- knowledge base ---

def _document_out(document: KnowledgeDocument, chunk_count: int) -> dict[str, Any]:
    return {
        "id": document.id,
        "title": document.title,
        "source_type": document.source_type,
        "char_count": document.char_count,
        "chunk_count": chunk_count,
        "is_active": document.is_active,
        "is_sample": document.is_sample,
        "created_at": document.created_at,
    }


def _invalid(code: str, message: str):
    return api_error(code, message, status.HTTP_422_UNPROCESSABLE_ENTITY)


async def _read_document_input(request: Request) -> tuple[str, str, str]:
    """(title, text, source_type) from a JSON body {title, text} or a multipart .txt/.md upload."""
    content_type = request.headers.get("content-type", "")
    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        upload = form.get("file")
        if upload is None or isinstance(upload, str) or not upload.filename:
            raise _invalid("KNOWLEDGE_FILE_REQUIRED", "A .txt or .md file is required.")
        suffix = PurePath(upload.filename).suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise _invalid("KNOWLEDGE_FILE_TYPE", "Only .txt and .md files are accepted.")
        raw = await upload.read(MAX_DOCUMENT_BYTES + 1)
        if len(raw) > MAX_DOCUMENT_BYTES:
            raise _invalid("KNOWLEDGE_FILE_TOO_LARGE", "The file must be at most 200 KB.")
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise _invalid("KNOWLEDGE_FILE_ENCODING", "The file must be UTF-8 text.")
        title = form.get("title")
        title = title if isinstance(title, str) and title.strip() else PurePath(upload.filename).stem
        payload_data = {"title": title[:200], "text": text}
        source_type = ALLOWED_EXTENSIONS[suffix]
    else:
        try:
            payload_data = await request.json()
        except ValueError:
            raise _invalid("KNOWLEDGE_DOCUMENT_INVALID", "Send JSON {title, text} or a .txt/.md file.")
        source_type = "TEXT"
    try:
        payload = KnowledgeDocumentCreate.model_validate(payload_data)
    except ValidationError:
        raise _invalid("KNOWLEDGE_DOCUMENT_INVALID", "Title and non-empty text (at most 200 KB) are required.")
    if len(payload.text.encode("utf-8")) > MAX_DOCUMENT_BYTES:
        raise _invalid("KNOWLEDGE_FILE_TOO_LARGE", "The text must be at most 200 KB.")
    return payload.title, payload.text, source_type


@router.post("/knowledge/documents", status_code=status.HTTP_201_CREATED)
async def create_knowledge_document(
    request: Request,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    title, text, source_type = await _read_document_input(request)
    try:
        document = await add_document(
            db, organization_id=user.organization_id, created_by=user.id,
            title=title, text=text, source_type=source_type,
        )
    except ValueError:
        raise _invalid("KNOWLEDGE_DOCUMENT_INVALID", "The document has no text.")
    chunk_count = len(document.chunks)
    await db.commit()
    await db.refresh(document)
    return _document_out(document, chunk_count)


@router.get("/knowledge/documents")
async def list_knowledge_documents(
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    chunk_counts = (
        select(KnowledgeChunk.document_id, func.count(KnowledgeChunk.id).label("n"))
        .where(KnowledgeChunk.organization_id == user.organization_id)
        .group_by(KnowledgeChunk.document_id)
        .subquery()
    )
    rows = await db.execute(
        select(KnowledgeDocument, func.coalesce(chunk_counts.c.n, 0))
        .outerjoin(chunk_counts, chunk_counts.c.document_id == KnowledgeDocument.id)
        .where(KnowledgeDocument.organization_id == user.organization_id, KnowledgeDocument.is_active.is_(True))
        .order_by(KnowledgeDocument.created_at.desc())
    )
    return [_document_out(document, count) for document, count in rows.all()]


@router.delete("/knowledge/documents/{document_id}")
async def deactivate_knowledge_document(
    document_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    document = await db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.organization_id == user.organization_id,
        )
    )
    if not document:
        raise api_error("KNOWLEDGE_DOCUMENT_NOT_FOUND", "Knowledge document not found.", status.HTTP_404_NOT_FOUND)
    document.is_active = False  # soft delete: its chunks are never retrieved again
    await db.commit()
    count = await db.scalar(select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == document.id))
    await db.refresh(document)
    return _document_out(document, count or 0)


# --- suggestions ---

async def _chunk_sources(db: AsyncSession, organization_id: UUID, chunk_ids: set[str]) -> dict[str, dict[str, str]]:
    ids = []
    for value in chunk_ids:
        try:
            ids.append(UUID(value))
        except ValueError:
            continue
    if not ids:
        return {}
    rows = await db.execute(
        select(KnowledgeChunk.id, KnowledgeChunk.text, KnowledgeDocument.title)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(KnowledgeChunk.id.in_(ids), KnowledgeChunk.organization_id == organization_id)
    )
    return {
        str(chunk_id): {"id": str(chunk_id), "document_title": title, "excerpt": text[:EXCERPT_CHARS]}
        for chunk_id, text, title in rows.all()
    }


def _suggestion_out(s: QuestionSuggestion, sources: dict[str, dict[str, str]]) -> dict[str, Any]:
    return {
        "id": s.id,
        "batch_id": s.batch_id,
        "status": s.status,
        "text": s.text,
        "options": s.options,
        "correct_option_index": s.correct_option_index,
        "rationale_fa": s.rationale_fa,
        "grounded": s.grounded,
        "sources": [sources[c] for c in s.source_chunk_ids if c in sources],
        "critique_fa": s.critique_fa,
        "difficulty": s.difficulty,
        "skill": s.skill,
        "category_id": s.category_id,
        "bank_item_id": s.bank_item_id,
        "model": s.model,
        "created_at": s.created_at,
        "decided_at": s.decided_at,
    }


@router.post("/question-author/suggest")
async def suggest_questions(
    payload: QuestionSuggestRequest,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    organization_id, user_id = user.organization_id, user.id
    category_name = None
    if payload.category_id is not None:
        await _validate_category(db, payload.category_id, organization_id)
        category_name = await db.scalar(select(QuestionCategory.name).where(QuestionCategory.id == payload.category_id))

    query = " ".join(p for p in (payload.brief, payload.skill, category_name) if p)
    retrieved = await KeywordRetriever(db).search(organization_id, query, k=5)
    # Compared locally for duplicates only; never sent to the model.
    bank_texts = list((await db.scalars(
        select(QuestionBankItem.text).where(
            QuestionBankItem.organization_id == organization_id, QuestionBankItem.is_active.is_(True)
        )
    )).all())
    await db.commit()  # do not hold a transaction open during the model calls

    result = await author_questions(
        AuthorRequest(brief=payload.brief, difficulty=payload.difficulty, count=payload.count,
                      skill=payload.skill, category_name=category_name),
        retrieved,
        bank_texts,
    )
    response: dict[str, Any] = {
        "status": result.status,
        "batch_id": None,
        "grounded": result.grounded,
        "model": result.model,
        "steps": result.steps,
        "suggestions": [],
        "dropped": result.dropped if result.status == "ok" else [],
    }
    if result.status != "ok":
        response["message_fa"] = result.message_fa
        return response

    batch_id = uuid4()
    rows = [
        QuestionSuggestion(
            organization_id=organization_id,
            requested_by=user_id,
            batch_id=batch_id,
            status="PENDING",
            text=draft.text,
            options=draft.options,
            correct_option_index=draft.correct_option_index,
            difficulty=draft.difficulty,
            skill=draft.skill,
            category_id=payload.category_id,
            rationale_fa=draft.rationale_fa,
            grounded=result.grounded,
            source_chunk_ids=[str(result.sources[ref].chunk_id) for ref in draft.source_refs],
            critique_fa=draft.critique_fa,
            model=(result.model or "")[:100],
        )
        for draft in result.drafts
    ]
    db.add_all(rows)
    await db.commit()
    for row in rows:
        await db.refresh(row)
    sources = {
        str(chunk.chunk_id): {"id": str(chunk.chunk_id), "document_title": chunk.document_title,
                              "excerpt": chunk.text[:EXCERPT_CHARS]}
        for chunk in result.sources.values()
    }
    response["batch_id"] = batch_id
    response["suggestions"] = [_suggestion_out(row, sources) for row in rows]
    return response


@router.get("/question-author/suggestions")
async def list_suggestions(
    status_filter: str | None = Query(default="PENDING", alias="status", pattern="^(PENDING|ACCEPTED|REJECTED)$"),
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(QuestionSuggestion).where(QuestionSuggestion.organization_id == user.organization_id)
    if status_filter:
        stmt = stmt.where(QuestionSuggestion.status == status_filter)
    rows = list((await db.scalars(stmt.order_by(QuestionSuggestion.created_at.desc()).limit(100))).all())
    sources = await _chunk_sources(db, user.organization_id, {c for row in rows for c in row.source_chunk_ids})
    return [_suggestion_out(row, sources) for row in rows]


async def _pending_suggestion(db: AsyncSession, suggestion_id: UUID, organization_id: UUID) -> QuestionSuggestion:
    suggestion = await db.scalar(
        select(QuestionSuggestion)
        .where(QuestionSuggestion.id == suggestion_id, QuestionSuggestion.organization_id == organization_id)
        .with_for_update()
    )
    if not suggestion:
        raise api_error("SUGGESTION_NOT_FOUND", "Question suggestion not found.", status.HTTP_404_NOT_FOUND)
    if suggestion.status != "PENDING":
        raise api_error("SUGGESTION_ALREADY_DECIDED", "This suggestion has already been decided.", status.HTTP_409_CONFLICT)
    return suggestion


@router.post("/question-author/suggestions/{suggestion_id}/accept")
async def accept_suggestion(
    suggestion_id: UUID,
    payload: QuestionSuggestionAccept,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    organization_id = user.organization_id
    suggestion = await _pending_suggestion(db, suggestion_id, organization_id)
    edits = payload.model_fields_set
    options = payload.options if payload.options is not None else list(suggestion.options)
    try:
        item_payload = QuestionBankItemCreate(
            text=payload.text if payload.text is not None else suggestion.text,
            score=payload.score,
            options=[{"text": text, "display_order": i} for i, text in enumerate(options, start=1)],
            correct_option_index=(payload.correct_option_index if payload.correct_option_index is not None
                                  else suggestion.correct_option_index),
            category_id=payload.category_id if "category_id" in edits else suggestion.category_id,
            difficulty=payload.difficulty or suggestion.difficulty,
            question_type="SINGLE_CHOICE",
            skill=payload.skill if "skill" in edits else suggestion.skill,
        )
    except ValidationError:
        raise _invalid("INVALID_SUGGESTION_EDIT", "The edited question is not a valid single-choice question.")

    item = await add_question_bank_item(db, item_payload, user)
    suggestion.status = "ACCEPTED"
    suggestion.bank_item_id = item.id
    suggestion.decided_at = datetime.now(timezone.utc)
    await db.commit()
    bank_item = await _load_bank_item(db, item.id, organization_id)
    sources = await _chunk_sources(db, organization_id, set(suggestion.source_chunk_ids))
    return {
        "suggestion": _suggestion_out(suggestion, sources),
        "bank_item": QuestionBankItemOut.model_validate(bank_item),
    }


@router.post("/question-author/suggestions/{suggestion_id}/reject")
async def reject_suggestion(
    suggestion_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    organization_id = user.organization_id
    suggestion = await _pending_suggestion(db, suggestion_id, organization_id)
    suggestion.status = "REJECTED"
    suggestion.decided_at = datetime.now(timezone.utc)
    await db.commit()
    sources = await _chunk_sources(db, organization_id, set(suggestion.source_chunk_ids))
    return _suggestion_out(suggestion, sources)
