from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import UUID
from decimal import Decimal

from fastapi import APIRouter, Depends, Request, Response, UploadFile, status, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...config import get_settings
from ...services.storage import LocalFilesystemStorage, get_storage, run_storage
from ...db import get_db
from ...dependencies import get_candidate_attempt
from ...enums import AttemptStatus, EventType, ExamStatus, RecordingStatus, RecordingType
from ...errors import api_error
from ...models import Answer, Attempt, AttemptQuestion, Candidate, CandidateLink, Event, Exam, Option, Question, Recording
from ...schemas import (
    AnswerOut,
    AnswerUpsert,
    CandidateAttemptOut,
    AttemptQuestionOut,
    AttemptStateOut,
    CandidateLinkPublicOut,
    ConsentRequest,
    ConsentResponse,
    EventCreate,
    EventOut,
    IdentityVerifyRequest,
    IdentityVerifyResponse,
    PreflightRequest,
    RecordingCompleteRequest,
    RecordingOut,
    RecordingStartRequest,
    RecordingStartResponse,
    StartAttemptRequest,
    SubmitAttemptResponse,
    QuestionCandidateView
)
from ...security import create_signed_session, hash_token, new_session_id, verify_candidate_session
from ...services.core import close_open_recordings, expire_if_needed, finalize_attempt, load_attempt_graph, utcnow
from ...services.events import is_recording_interruption, sanitize_event_metadata
from ...services.candidate_session import session_decision
from ...services.recording_pause import effective_deadline, ensure_not_paused, pause_attempt, resume_attempt
from ...services.recording_chunks import RecordingChunkConflict

router = APIRouter(tags=["candidate"])

MAX_RECORDING_CHUNK_BYTES = 20 * 1024 * 1024
MAX_RECORDING_TOTAL_BYTES = 500 * 1024 * 1024
MAX_ATTEMPT_RECORDING_BYTES = 1024 * 1024 * 1024


def recording_storage_bytes(directory: Path, recordings: list[Recording]) -> int:
    """Compatibility helper retained for existing tests and callers.

    Candidate upload flow uses StorageBackend.recording_storage_bytes directly.
    """
    root = Path(directory).resolve()
    storage = LocalFilesystemStorage(root, root)
    total = 0
    for item in recordings:
        stored_bytes = 0
        if item.storage_key:
            target = (root / item.storage_key).resolve()
            if target.parent != root:
                raise api_error(
                    "INVALID_RECORDING_STORAGE_KEY",
                    "Invalid recording storage reference.",
                    status.HTTP_500_INTERNAL_SERVER_ERROR,
                )
            if target.is_file():
                stored_bytes = target.stat().st_size
        recording_id = getattr(item, "id", None)
        pending_bytes = storage.recording_chunk_bytes(recording_id) if recording_id is not None else 0
        total += max(stored_bytes, pending_bytes)
    return total


def normalize_phone(value: str | None) -> str | None:
    if not value:
        return None
    return "".join(ch for ch in value if ch.isdigit() or ch == "+")


def identity_matches_registered_contacts(candidate: Candidate, payload: IdentityVerifyRequest) -> bool:
    """Require every contact method registered by HR to match."""
    if not candidate.email and not candidate.phone:
        return False
    email_matches = not candidate.email or bool(
        payload.email and payload.email.lower() == candidate.email.lower()
    )
    phone_matches = not candidate.phone or bool(
        payload.phone and normalize_phone(payload.phone) == normalize_phone(candidate.phone)
    )
    return email_matches and phone_matches


async def get_link(db: AsyncSession, token: str, *, for_update: bool = False) -> CandidateLink:
    stmt = (
        select(CandidateLink)
        .where(CandidateLink.token_hash == hash_token(token))
        .options(
            selectinload(CandidateLink.exam).selectinload(Exam.questions).selectinload(Question.options),
            selectinload(CandidateLink.candidate),
            selectinload(CandidateLink.attempt),
        )
    )
    if for_update:
        stmt = stmt.with_for_update()
    link = await db.scalar(stmt)
    if not link:
        raise api_error("INVALID_LINK", "Candidate link is invalid.", status.HTTP_404_NOT_FOUND)
    return link


IDENTITY_MAX_FAILURES = 5
IDENTITY_LOCK_MINUTES = 15


def register_identity_failure(link: CandidateLink, now: datetime) -> None:
    """Count a failed identity check and lock after five (FR-11)."""
    # An expired lock starts a fresh count instead of re-locking on the next failure.
    if link.locked_until and now >= link.locked_until:
        link.failed_attempts = 0
        link.locked_until = None
    link.failed_attempts += 1
    if link.failed_attempts >= IDENTITY_MAX_FAILURES:
        link.locked_until = now + timedelta(minutes=IDENTITY_LOCK_MINUTES)


def ensure_link_open(link: CandidateLink) -> None:
    now = utcnow()
    if link.exam.status != ExamStatus.PUBLISHED:
        raise api_error("EXAM_UNAVAILABLE", "This exam is not currently available.")
    if now < link.exam.link_start_at:
        raise api_error("LINK_NOT_STARTED", "The exam link is not active yet.")
    if now > link.exam.link_end_at:
        raise api_error("LINK_EXPIRED", "The exam link has expired.")
    if link.locked_until and now < link.locked_until:
        raise api_error("LINK_LOCKED", "Identity verification is temporarily locked.", status.HTTP_429_TOO_MANY_REQUESTS)


async def lock_link_exam(db: AsyncSession, link: CandidateLink) -> Exam:
    """Lock and refresh the exam row before a candidate lifecycle transition.

    Cancellation takes the same row lock. This makes the published-state check
    and attempt activation/creation mutually exclusive with cancellation.
    """
    exam = await db.scalar(
        select(Exam)
        .where(Exam.id == link.exam_id)
        .options(selectinload(Exam.questions).selectinload(Question.options))
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    if not exam:
        raise api_error("EXAM_NOT_FOUND", "Exam not found.", status.HTTP_404_NOT_FOUND)
    return exam


def set_candidate_cookie(response: Response, attempt_id: UUID, sid: str | None = None) -> None:
    settings = get_settings()
    ttl = settings.CANDIDATE_SESSION_TTL_SECONDS
    response.set_cookie(
        settings.CANDIDATE_SESSION_COOKIE,
        create_signed_session(attempt_id, ttl, sid=sid),
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=ttl,
    )


def refresh_candidate_cookie(request: Request, response: Response, attempt: Attempt) -> None:
    session = verify_candidate_session(request.cookies.get(get_settings().CANDIDATE_SESSION_COOKIE))
    if not session or session[0] != attempt.id or not session[1] or session[1] != attempt.active_session_id:
        raise api_error("SESSION_REPLACED", "This exam was opened in another session.", status.HTTP_401_UNAUTHORIZED)
    set_candidate_cookie(response, attempt.id, attempt.active_session_id)


@router.get("/candidate-links/{token}", response_model=CandidateLinkPublicOut)
async def inspect_link(token: str, db: AsyncSession = Depends(get_db)):
    link = await get_link(db, token)
    try:
        ensure_link_open(link)
    except HTTPException:
        return CandidateLinkPublicOut(valid=False)
    return CandidateLinkPublicOut(
        valid=True,
        exam_title=link.exam.title,
        candidate_name=f"{link.candidate.first_name} {link.candidate.last_name}",
    )


@router.post("/candidate-links/{token}/verify", response_model=IdentityVerifyResponse)
async def verify_identity(
    token: str, payload: IdentityVerifyRequest, request: Request,
    response: Response, db: AsyncSession = Depends(get_db)
):
    # Lock the invitation row before checking failures or creating/replacing a session.
    # This serializes first-attempt creation and concurrent browser verification.
    link = await get_link(db, token, for_update=True)
    await lock_link_exam(db, link)
    ensure_link_open(link)
    if not payload.email and not payload.phone:
        raise api_error("IDENTITY_REQUIRED", "Email or phone is required.")

    email_match = bool(payload.email and link.candidate.email and payload.email.lower() == link.candidate.email.lower())
    phone_match = bool(payload.phone and link.candidate.phone and normalize_phone(payload.phone) == normalize_phone(link.candidate.phone))
    if not identity_matches_registered_contacts(link.candidate, payload):
        register_identity_failure(link, utcnow())
        await db.commit()
        raise api_error("IDENTITY_MISMATCH", "Identity information does not match the invitation.", status.HTTP_403_FORBIDDEN)

    link.failed_attempts = 0
    link.locked_until = None
    attempt = await db.scalar(
        select(Attempt).where(Attempt.link_id == link.id).execution_options(populate_existing=True).with_for_update()
    )
    if not attempt:
        attempt = Attempt(exam_id=link.exam_id, candidate_id=link.candidate_id, link_id=link.id)
        db.add(attempt)
        await db.flush()

    current = verify_candidate_session(request.cookies.get(get_settings().CANDIDATE_SESSION_COOKIE))
    presented_sid = current[1] if current and current[0] == attempt.id else None
    now = utcnow()
    decision = session_decision(attempt, now, presented_sid)
    if decision == "BLOCK":
        db.add(Event(attempt_id=attempt.id, type=EventType.CONCURRENT_SESSION_BLOCKED, started_at=now))
        await db.commit()
        raise api_error("CONCURRENT_SESSION", "Another session is active for this link.", status.HTTP_409_CONFLICT)
    if decision == "REENTER":
        db.add(Event(attempt_id=attempt.id, type=EventType.REENTERED, started_at=now))

    attempt.active_session_id = new_session_id()
    attempt.session_seen_at = now
    await db.commit()
    set_candidate_cookie(response, attempt.id, attempt.active_session_id)
    return IdentityVerifyResponse(verified=True)


@router.post("/candidate-links/{token}/consent", response_model=ConsentResponse)
async def consent(token: str, payload: ConsentRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    link = await get_link(db, token)
    await lock_link_exam(db, link)
    ensure_link_open(link)
    if not link.attempt:
        raise api_error("IDENTITY_REQUIRED", "Identity verification must be completed first.", status.HTTP_403_FORBIDDEN)
    # Refresh and lock the attempt after the exam lock so consent and start
    # observe a consistent state when requests arrive concurrently.
    attempt = await db.scalar(
        select(Attempt)
        .where(Attempt.id == link.attempt.id)
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    if not attempt:
        raise api_error("IDENTITY_REQUIRED", "Identity verification must be completed first.", status.HTTP_403_FORBIDDEN)
    if not payload.accepted:
        raise api_error("CONSENT_REQUIRED", "Recording consent is required before the exam can start.", status.HTTP_403_FORBIDDEN)
    if payload.consent_version != get_settings().CONSENT_VERSION:
        raise api_error("CONSENT_VERSION_UNSUPPORTED", "The consent version is not supported.")
    attempt.consent_accepted = True
    attempt.consent_version = payload.consent_version
    attempt.consent_accepted_at = utcnow()
    await db.commit()
    refresh_candidate_cookie(request, response, attempt)
    return ConsentResponse(accepted=True, consent_version=payload.consent_version, accepted_at=attempt.consent_accepted_at)


@router.post("/candidate-links/{token}/start", response_model=CandidateAttemptOut)
async def start_attempt(token: str, payload: StartAttemptRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    link = await get_link(db, token)
    await lock_link_exam(db, link)
    ensure_link_open(link)
    if not link.attempt:
        raise api_error("IDENTITY_REQUIRED", "Identity verification must be completed first.", status.HTTP_403_FORBIDDEN)

    # Re-read the attempt under a row lock after acquiring the exam lock.
    # This also serializes two near-simultaneous start requests for one link.
    attempt = await db.scalar(
        select(Attempt)
        .where(Attempt.id == link.attempt.id)
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    if not attempt:
        raise api_error("IDENTITY_REQUIRED", "Identity verification must be completed first.", status.HTTP_403_FORBIDDEN)
    if not attempt.consent_accepted:
        raise api_error("CONSENT_REQUIRED", "Recording consent is required before the exam can start.", status.HTTP_403_FORBIDDEN)
    if not payload.preflight.browser_supported:
        raise api_error("UNSUPPORTED_BROWSER", "Use a current stable Chrome or Edge browser on Windows desktop.")
    if not payload.preflight.camera_granted or not payload.preflight.screen_granted:
        raise api_error("RECORDING_PERMISSION_REQUIRED", "Camera and screen permissions are required.")

    if attempt.status == AttemptStatus.IN_PROGRESS:
        refresh_candidate_cookie(request, response, attempt)
        return CandidateAttemptOut.model_validate(attempt)
    if attempt.status != AttemptStatus.NOT_STARTED:
        raise api_error("ATTEMPT_ALREADY_FINISHED", "This attempt cannot be started again.")

    questions = list(link.exam.questions)
    if not questions:
        raise api_error("NO_QUESTIONS", "The exam has no questions.")

    import random
    random.shuffle(questions)
    attempt_questions = [AttemptQuestion(attempt_id=attempt.id, question_id=q.id, position=i) for i, q in enumerate(questions)]
    db.add_all(attempt_questions)
    now = utcnow()
    attempt.status = AttemptStatus.IN_PROGRESS
    attempt.started_at = now
    attempt.deadline_at = now + timedelta(minutes=link.exam.duration_minutes)
    attempt.current_question_index = 0
    attempt.max_score = sum((q.score for q in questions), start=Decimal("0"))
    attempt.preflight = payload.preflight.model_dump()
    await db.commit()
    await db.refresh(attempt)
    refresh_candidate_cookie(request, response, attempt)
    return CandidateAttemptOut.model_validate(attempt)


async def build_attempt_state(db: AsyncSession, attempt: Attempt) -> AttemptStateOut:
    loaded = await load_attempt_graph(db, attempt.id)
    if not loaded:
        raise api_error("ATTEMPT_NOT_FOUND", "Attempt not found.", status.HTTP_404_NOT_FOUND)

    await expire_if_needed(db, loaded)

    # Reload the graph after expiration/finalization.
    loaded = await load_attempt_graph(db, loaded.id)
    if not loaded:
        raise api_error("ATTEMPT_NOT_FOUND", "Attempt not found.", status.HTTP_404_NOT_FOUND)

    current = None
    if loaded.status == AttemptStatus.IN_PROGRESS and loaded.current_question_index < len(loaded.attempt_questions):
        aq = loaded.attempt_questions[loaded.current_question_index]
        current = AttemptQuestionOut(
            position=aq.position,
            question=QuestionCandidateView.model_validate(aq.question),
            selected_option_id=next(
                (a.option_id for a in loaded.answers if a.question_id == aq.question_id),
                None,
            ),
        )

    answers = [AnswerOut.model_validate(a) for a in loaded.answers]

    return AttemptStateOut(
        attempt=CandidateAttemptOut.model_validate(loaded),
        current_question=current,
        answers=answers,
        total_questions=len(loaded.attempt_questions),
    )


@router.get("/candidate/attempts/{attempt_id}", response_model=AttemptStateOut)
async def get_attempt(attempt: Attempt = Depends(get_candidate_attempt), db: AsyncSession = Depends(get_db)):
    return await build_attempt_state(db, attempt)


@router.put("/candidate/attempts/{attempt_id}/answers/{question_id}", response_model=AnswerOut)
async def save_answer(
    question_id: UUID,
    payload: AnswerUpsert,
    attempt: Attempt = Depends(get_candidate_attempt),
    db: AsyncSession = Depends(get_db),
):
    attempt = await lock_active_attempt(db, attempt)

    aq_result = await db.execute(
        select(AttemptQuestion).where(AttemptQuestion.attempt_id == attempt.id, AttemptQuestion.question_id == question_id)
    )
    aq = aq_result.scalar_one_or_none()
    if not aq:
        raise api_error("QUESTION_NOT_IN_ATTEMPT", "Question does not belong to this attempt.", status.HTTP_404_NOT_FOUND)

    # FR-06/FR-19: only the current question is writable; earlier ones stay locked.
    if aq.position != attempt.current_question_index:
        raise api_error("BACK_NAVIGATION_BLOCKED", "Only the current question can be answered.", status.HTTP_409_CONFLICT)

    option = await db.scalar(select(Option).where(Option.id == payload.option_id, Option.question_id == question_id))
    if not option:
        raise api_error("INVALID_OPTION", "Selected option does not belong to this question.")
    # Upsert: the candidate may change the choice while still on this question.
    # Saving never advances; POST next-question does.
    answer = await db.scalar(select(Answer).where(Answer.attempt_id == attempt.id, Answer.question_id == question_id))
    if answer:
        answer.option_id = payload.option_id
        answer.answered_at = utcnow()
    else:
        answer = Answer(attempt_id=attempt.id, question_id=question_id, option_id=payload.option_id)
        db.add(answer)
    await db.commit()
    await db.refresh(answer)
    return answer


async def lock_active_attempt(db: AsyncSession, attempt: Attempt) -> Attempt:
    """Lock the attempt row and require it to be in progress, within time and not paused."""
    locked = await db.scalar(
        select(Attempt)
        .where(Attempt.id == attempt.id)
        .options(selectinload(Attempt.attempt_questions))
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    attempt = locked or attempt
    await expire_if_needed(db, attempt)
    if attempt.status != AttemptStatus.IN_PROGRESS:
        raise api_error("ATTEMPT_NOT_ACTIVE", "The attempt is not in progress.")
    deadline = effective_deadline(attempt, utcnow())
    if deadline and utcnow() >= deadline:
        await finalize_attempt(db, attempt, AttemptStatus.TIMED_OUT)
        await db.commit()
        raise api_error("ATTEMPT_TIMED_OUT", "The attempt deadline has passed.", status.HTTP_409_CONFLICT)
    ensure_not_paused(attempt)
    return attempt


def current_attempt_question(attempt: Attempt) -> AttemptQuestion:
    current = next(
        (item for item in attempt.attempt_questions if item.position == attempt.current_question_index),
        None,
    )
    if current is None:
        raise api_error("NO_CURRENT_QUESTION", "There is no current question.", status.HTTP_409_CONFLICT)
    return current


@router.post("/candidate/attempts/{attempt_id}/next-question", response_model=AttemptStateOut)
async def next_question(
    attempt: Attempt = Depends(get_candidate_attempt),
    db: AsyncSession = Depends(get_db),
):
    """Move past the answered current question; there is no way back (FR-06)."""
    attempt = await lock_active_attempt(db, attempt)
    current = current_attempt_question(attempt)
    answered = await db.scalar(
        select(Answer.id).where(Answer.attempt_id == attempt.id, Answer.question_id == current.question_id)
    )
    if not answered:
        raise api_error(
            "CURRENT_QUESTION_UNANSWERED",
            "Answer the current question or skip it without an answer.",
            status.HTTP_409_CONFLICT,
        )
    attempt.current_question_index += 1
    await db.commit()
    return await build_attempt_state(db, attempt)


@router.post("/candidate/attempts/{attempt_id}/skip-current", response_model=AttemptStateOut)
async def skip_current_question(
    attempt: Attempt = Depends(get_candidate_attempt),
    db: AsyncSession = Depends(get_db),
):
    attempt = await lock_active_attempt(db, attempt)
    current = current_attempt_question(attempt)
    existing = await db.scalar(
        select(Answer).where(
            Answer.attempt_id == attempt.id,
            Answer.question_id == current.question_id,
        )
    )
    if existing:
        raise api_error("QUESTION_ALREADY_ANSWERED", "The current question has already been answered.")
    attempt.current_question_index += 1
    await db.commit()
    return await build_attempt_state(db, attempt)


@router.post("/candidate/attempts/{attempt_id}/submit", response_model=SubmitAttemptResponse)
async def submit_attempt(
    attempt: Attempt = Depends(get_candidate_attempt),
    db: AsyncSession = Depends(get_db),
):
    locked = await db.scalar(
        select(Attempt)
        .where(Attempt.id == attempt.id)
        .options(selectinload(Attempt.recordings))
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    attempt = locked or attempt

    await expire_if_needed(db, attempt)
    if attempt.status == AttemptStatus.IN_PROGRESS:
        # Submission is allowed during a pause; submitting ends that pause.
        attempt.paused_at = None
        await finalize_attempt(db, attempt, AttemptStatus.SUBMITTED)
    elif attempt.status not in {
        AttemptStatus.SUBMITTED,
        AttemptStatus.TIMED_OUT,
        AttemptStatus.INTERRUPTED,
    }:
        raise api_error(
            "ATTEMPT_NOT_SUBMITTABLE",
            "The attempt cannot be submitted in its current state.",
        )

    await db.commit()

    return SubmitAttemptResponse(
        status=attempt.status,
        finished_at=attempt.finished_at or utcnow(),
    )


@router.post("/candidate/attempts/{attempt_id}/events", response_model=EventOut)
async def create_event(payload: EventCreate, attempt: Attempt = Depends(get_candidate_attempt), db: AsyncSession = Depends(get_db)):
    locked = await db.scalar(select(Attempt).where(Attempt.id == attempt.id).execution_options(populate_existing=True).with_for_update())
    attempt = locked or attempt
    await expire_if_needed(db, attempt)
    if attempt.status not in {AttemptStatus.IN_PROGRESS, AttemptStatus.SUBMITTED, AttemptStatus.TIMED_OUT, AttemptStatus.INTERRUPTED}:
        raise api_error("INVALID_ATTEMPT_STATE", "Events cannot be recorded for this attempt.")
    metadata = sanitize_event_metadata(payload.metadata)
    now = utcnow()
    is_stop = is_recording_interruption(payload.type)
    is_resume = payload.type == EventType.RECORDING_RESUMED
    duration_ms = payload.duration_ms
    if is_resume:
        if attempt.status != AttemptStatus.IN_PROGRESS:
            raise api_error("ATTEMPT_NOT_ACTIVE", "Only an active attempt can resume recording.")
        if attempt.paused_at is None:
            raise api_error(
                "RECORDING_NOT_PAUSED",
                "There is no active recording interruption to resume.",
                status.HTTP_409_CONFLICT,
            )
        active_types = set((await db.scalars(
            select(Recording.type).where(
                Recording.attempt_id == attempt.id,
                Recording.status == RecordingStatus.RECORDING,
            )
        )).all())
        if active_types != {RecordingType.CAMERA, RecordingType.SCREEN}:
            raise api_error(
                "RECORDING_NOT_RESTORED",
                "Both camera and screen recordings must be active before resuming the exam.",
                status.HTTP_409_CONFLICT,
            )
        gap = resume_attempt(attempt, now)
        if gap is None:
            raise api_error(
                "RECORDING_NOT_PAUSED",
                "There is no active recording interruption to resume.",
                status.HTTP_409_CONFLICT,
            )
        duration_ms = int(gap.total_seconds() * 1000)
    event = Event(
        attempt_id=attempt.id,
        type=payload.type,
        started_at=now if (is_stop or is_resume) else (payload.started_at or now),
        duration_ms=duration_ms,
        event_metadata=metadata,
    )
    db.add(event)
    if is_stop:
        pause_attempt(attempt, now)
    await db.commit()
    await db.refresh(event)
    return EventOut(
        id=event.id,
        type=event.type,
        started_at=event.started_at,
        duration_ms=event.duration_ms,
        metadata=event.event_metadata,
    )


@router.post("/candidate/attempts/{attempt_id}/recordings/start", response_model=RecordingStartResponse)
async def start_recording(
    payload: RecordingStartRequest,
    attempt: Attempt = Depends(get_candidate_attempt),
    db: AsyncSession = Depends(get_db),
):
    # Serialize segment creation per attempt. A previous browser page may have
    # disappeared before it could upload its final chunk and call /complete.
    locked_attempt = await db.scalar(
        select(Attempt).where(Attempt.id == attempt.id).execution_options(populate_existing=True).with_for_update()
    )
    attempt = locked_attempt or attempt
    await expire_if_needed(db, attempt)
    if attempt.status != AttemptStatus.IN_PROGRESS:
        raise api_error("ATTEMPT_NOT_ACTIVE", "Recording can only start during an active attempt.")

    now = utcnow()
    abandoned = list((await db.scalars(
        select(Recording)
        .where(
            Recording.attempt_id == attempt.id,
            Recording.type == payload.type,
            Recording.status == RecordingStatus.RECORDING,
        )
        .with_for_update()
    )).all())
    close_open_recordings(abandoned, now)
    # A browser reload can abandon an open segment before its track-ended event
    # reaches the server. Treat that server-observed orphan as an interruption.
    if abandoned:
        # The first orphaned stream establishes the shared pause timestamp.
        # Still record each stream type independently when the second start
        # request discovers its own abandoned segment during the same reload.
        pause_attempt(attempt, now)
        interruption_type = (
            EventType.CAMERA_INTERRUPTED
            if payload.type == RecordingType.CAMERA
            else EventType.SCREEN_INTERRUPTED
        )
        db.add(Event(attempt_id=attempt.id, type=interruption_type, started_at=now))

    last_segment = await db.scalar(
        select(Recording.segment_no)
        .where(Recording.attempt_id == attempt.id, Recording.type == payload.type)
        .order_by(Recording.segment_no.desc())
        .limit(1)
    )
    next_segment = (last_segment or 0) + 1
    recording = Recording(
        attempt_id=attempt.id,
        type=payload.type,
        segment_no=next_segment,
        started_at=now,
        status=RecordingStatus.RECORDING,
        is_complete=False,
    )
    db.add(recording)
    attempt.recording_status = RecordingStatus.RECORDING
    await db.commit()
    await db.refresh(recording)
    return RecordingStartResponse(
        recording_id=recording.id,
        type=recording.type,
        upload_url=f"{get_settings().RECORDING_UPLOAD_BASE_URL.rstrip('/')}/{recording.id}/upload",
    )


@router.post("/candidate/recordings/{recording_id}/upload", response_model=RecordingOut)
async def upload_recording(
    recording_id: UUID,
    file: UploadFile,
    request: Request,
    response: Response,
    sequence: int,
    chunk_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    recording = await db.get(Recording, recording_id)
    if not recording:
        raise api_error("RECORDING_NOT_FOUND", "Recording not found.", status.HTTP_404_NOT_FOUND)
    candidate_attempt = await get_candidate_attempt(recording.attempt_id, request, response, db)
    locked_attempt = await db.scalar(
        select(Attempt).where(Attempt.id == candidate_attempt.id).execution_options(populate_existing=True).with_for_update()
    )
    candidate_attempt = locked_attempt or candidate_attempt
    recording = await db.scalar(select(Recording).where(Recording.id == recording_id).with_for_update())
    await expire_if_needed(db, candidate_attempt)
    if candidate_attempt.status != AttemptStatus.IN_PROGRESS:
        raise api_error("ATTEMPT_NOT_ACTIVE", "Recording upload is closed.")
    if recording.status != RecordingStatus.RECORDING:
        raise api_error("RECORDING_CLOSED", "This recording segment is already closed.", status.HTTP_409_CONFLICT)
    if sequence < 0:
        raise api_error("INVALID_RECORDING_CHUNK", "Chunk sequence must be non-negative.")

    content = await file.read(MAX_RECORDING_CHUNK_BYTES + 1)
    await file.close()
    if not content:
        raise api_error("EMPTY_RECORDING_CHUNK", "The uploaded recording chunk is empty.", status.HTTP_400_BAD_REQUEST)
    if len(content) > MAX_RECORDING_CHUNK_BYTES:
        raise api_error("RECORDING_CHUNK_TOO_LARGE", "Recording chunks must not exceed 20 MB.", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)

    storage = get_storage()
    safe_name = f"{recording.attempt_id}_{recording.type.value.lower()}_segment_{recording.segment_no}.webm"
    current_size = await run_storage(storage.recording_size, recording.storage_key or safe_name)
    pending_size = await run_storage(storage.recording_chunk_bytes, recording.id)
    is_retry = await run_storage(storage.recording_chunk_matches, recording.id, sequence, chunk_id, content)
    additional_bytes = 0 if is_retry else len(content)
    if max(current_size, pending_size) + additional_bytes > MAX_RECORDING_TOTAL_BYTES:
        raise api_error("RECORDING_TOO_LARGE", "A recording segment must not exceed 500 MB.", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)

    attempt_recordings = list((await db.scalars(
        select(Recording).where(Recording.attempt_id == candidate_attempt.id)
    )).all())
    used_bytes = await run_storage(storage.recording_storage_bytes, attempt_recordings)
    if not is_retry and used_bytes + len(content) > MAX_ATTEMPT_RECORDING_BYTES:
        raise api_error("ATTEMPT_RECORDING_QUOTA_EXCEEDED", "Total recordings for this attempt must not exceed 1 GB.", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)

    try:
        await run_storage(storage.store_recording_chunk, recording.id, sequence, chunk_id, content)
    except RecordingChunkConflict as exc:
        raise api_error("RECORDING_CHUNK_CONFLICT", str(exc), status.HTTP_409_CONFLICT)
    recording.storage_key = safe_name
    await db.commit()
    await db.refresh(recording)
    return RecordingOut.model_validate(recording)


@router.post("/candidate/recordings/{recording_id}/complete", response_model=RecordingOut)
async def complete_recording(recording_id: UUID, payload: RecordingCompleteRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    recording = await db.get(Recording, recording_id)
    if not recording:
        raise api_error("RECORDING_NOT_FOUND", "Recording not found.", status.HTTP_404_NOT_FOUND)
    candidate_attempt = await get_candidate_attempt(recording.attempt_id, request, response, db)
    locked_attempt = await db.scalar(
        select(Attempt).where(Attempt.id == candidate_attempt.id).execution_options(populate_existing=True).with_for_update()
    )
    candidate_attempt = locked_attempt or candidate_attempt
    await expire_if_needed(db, candidate_attempt)
    recording = await db.scalar(
        select(Recording).where(Recording.id == recording_id).with_for_update()
    )
    # Completion is idempotent, but a segment already closed as abandoned must
    # never be upgraded to COMPLETE by a late request from the old page.
    if recording.status != RecordingStatus.RECORDING:
        return RecordingOut.model_validate(recording)
    recording.ended_at = payload.ended_at or utcnow()
    storage = get_storage()
    safe_name = recording.storage_key or f"{recording.attempt_id}_{recording.type.value.lower()}_segment_{recording.segment_no}.webm"
    try:
        assembled = await run_storage(storage.assemble_recording_chunks, recording.id, safe_name)
    except (RecordingChunkConflict, ValueError) as exc:
        raise api_error("RECORDING_CHUNKS_INCOMPLETE", str(exc), status.HTTP_409_CONFLICT)
    if assembled:
        recording.storage_key = safe_name
    recording.status = RecordingStatus.COMPLETE if recording.storage_key and (
        assembled > 0 or await run_storage(storage.recording_exists, recording.storage_key)
    ) else RecordingStatus.INCOMPLETE
    recording.is_complete = recording.status == RecordingStatus.COMPLETE
    await db.commit()
    await db.refresh(recording)
    if recording.status == RecordingStatus.COMPLETE:
        await run_storage(storage.cleanup_recording_chunks, recording.id)
    return recording


@router.post("/candidate/attempts/{attempt_id}/recording-events", response_model=EventOut)
async def recording_event(payload: EventCreate, attempt: Attempt = Depends(get_candidate_attempt), db: AsyncSession = Depends(get_db)):
    if payload.type not in {EventType.CAMERA_INTERRUPTED, EventType.SCREEN_INTERRUPTED, EventType.RECORDING_RESUMED}:
        raise api_error("INVALID_RECORDING_EVENT", "Only recording interruption/resume events are accepted here.")
    return await create_event(payload, attempt, db)
