import asyncio
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException, Response
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.requests import Request

from app import models
from app.api.routes import candidate as candidate_routes
from app.api.routes import exams as exam_routes
from app.api.routes import hr_review as hr_review_routes
from app.db import Base
from app.enums import AttemptStatus, EventType, ExamStatus, HRDecisionValue, RecordingStatus, RecordingType
from app.models import Answer, Attempt, AttemptQuestion, Candidate, CandidateLink, Event, Exam, HRDecision, HRUser, Option, Organization, Question, Recording
from app.schemas import HRDecisionRequest, PreflightRequest, StartAttemptRequest
from app.security import hash_token
from app.services import retention


DATABASE_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set TEST_POSTGRES_URL to run real PostgreSQL concurrency tests.",
)


async def _seed(session_factory):
    token = f"race-test-{uuid4()}"
    async with session_factory() as db:
        db.add(
            Organization(
                id=models.DEFAULT_ORGANIZATION_ID,
                name="Default Test Workspace",
                slug="default",
                is_active=True,
            )
        )
        await db.flush()
        user = HRUser(username=f"race-{uuid4()}", password_hash="not-used", name="Race Test")
        db.add(user)
        await db.flush()

        now = datetime.now(timezone.utc)
        exam = Exam(
            title="Lifecycle race integration",
            status=ExamStatus.PUBLISHED,
            duration_minutes=25,
            link_start_at=now - timedelta(minutes=1),
            link_end_at=now + timedelta(hours=1),
            created_by=user.id,
        )
        db.add(exam)
        await db.flush()

        question = Question(exam_id=exam.id, text="Question", score=Decimal("1"))
        db.add(question)
        await db.flush()
        option = Option(question_id=question.id, text="Option", display_order=1)
        db.add(option)
        await db.flush()
        question.correct_option_id = option.id

        person = await _create_candidate(
            db, exam.id, user.id, first_name="Race", last_name="Candidate", email="race@example.com",
        )
        link = CandidateLink(
            exam_id=exam.id,
            candidate_id=person.id,
            token_hash=hash_token(token),
        )
        db.add(link)
        await db.flush()
        attempt = Attempt(
            exam_id=exam.id,
            candidate_id=person.id,
            link_id=link.id,
            status=AttemptStatus.NOT_STARTED,
            consent_accepted=True,
        )
        db.add(attempt)
        await db.commit()
        return exam.id, user.id, token, attempt.id


async def _create_candidate(db, exam_id, created_by, *, first_name, last_name, email):
    exam = await db.get(Exam, exam_id)
    profile = models.CandidateProfile(
        organization_id=exam.organization_id,
        created_by=created_by,
        first_name=first_name,
        last_name=last_name,
        email=email,
    )
    db.add(profile)
    await db.flush()

    candidate = Candidate(
        exam_id=exam_id,
        profile_id=profile.id,
        first_name=first_name,
        last_name=last_name,
        email=email,
    )
    db.add(candidate)
    await db.flush()
    return candidate


def _request():
    return Request({"type": "http", "method": "POST", "path": "/", "headers": []})


def _start_payload():
    return StartAttemptRequest(
        preflight=PreflightRequest(
            browser_supported=True,
            camera_granted=True,
            screen_granted=True,
        )
    )


async def _wait_for_exam_lock_wait(db, waiting_task):
    async def poll():
        while True:
            if waiting_task.done():
                # Surface the candidate/cancellation exception rather than
                # reporting a misleading lock-observation timeout.
                waiting_task.result()
                raise AssertionError("Lifecycle request completed before blocking on the exam row lock.")

            blocked = await db.scalar(
                text(
                    "SELECT EXISTS ("
                    "SELECT 1 FROM pg_stat_activity "
                    "WHERE pid <> pg_backend_pid() "
                    "AND cardinality(pg_blocking_pids(pid)) > 0"
                    ")"
                )
            )
            if blocked:
                return
            await asyncio.sleep(0.01)

    # pg_blocking_pids() directly reports the blocking backend relationship.
    # This is more reliable than inferring a row-lock wait from wait_event_type.
    await asyncio.wait_for(poll(), timeout=10)


def test_postgres_cancellation_wins_race_and_candidate_start_is_rejected(monkeypatch):
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, user_id, token, attempt_id = await _seed(session_factory)
            locked = asyncio.Event()
            release = asyncio.Event()
            original = exam_routes.get_owned_exam

            async def hold_cancellation_lock(db, requested_exam_id, user, *, for_update=False):
                result = await original(db, requested_exam_id, user, for_update=for_update)
                if for_update:
                    locked.set()
                    await release.wait()
                return result

            monkeypatch.setattr(exam_routes, "get_owned_exam", hold_cancellation_lock)
            monkeypatch.setattr(candidate_routes, "refresh_candidate_cookie", lambda *args: None)

            async def cancel():
                async with session_factory() as db:
                    user = await db.get(HRUser, user_id)
                    return await exam_routes.cancel_exam(exam_id, user, db)

            async def start():
                async with session_factory() as db:
                    return await candidate_routes.start_attempt(
                        token, _start_payload(), _request(), Response(), db
                    )

            cancellation = asyncio.create_task(cancel())
            await asyncio.wait_for(locked.wait(), timeout=5)
            candidate_start = asyncio.create_task(start())
            async with session_factory() as observer:
                await _wait_for_exam_lock_wait(observer, candidate_start)
            assert not candidate_start.done(), "candidate start should wait for the exam row lock"
            release.set()
            cancelled_exam = await cancellation
            with pytest.raises(HTTPException) as error:
                await candidate_start
            assert error.value.detail["code"] == "EXAM_UNAVAILABLE"
            async with session_factory() as db:
                persisted_exam = await db.get(Exam, exam_id)
                persisted_attempt = await db.get(Attempt, attempt_id)
                assert cancelled_exam.status == ExamStatus.CANCELLED
                assert persisted_exam.status == ExamStatus.CANCELLED
                assert persisted_attempt.status == AttemptStatus.CANCELLED
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_postgres_candidate_start_wins_race_then_cancellation_cancels_attempt(monkeypatch):
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, user_id, token, attempt_id = await _seed(session_factory)
            locked = asyncio.Event()
            release = asyncio.Event()
            original = candidate_routes.lock_link_exam

            async def hold_candidate_lock(db, link):
                result = await original(db, link)
                locked.set()
                await release.wait()
                return result

            monkeypatch.setattr(candidate_routes, "lock_link_exam", hold_candidate_lock)
            monkeypatch.setattr(candidate_routes, "refresh_candidate_cookie", lambda *args: None)

            async def start():
                async with session_factory() as db:
                    return await candidate_routes.start_attempt(
                        token, _start_payload(), _request(), Response(), db
                    )

            async def cancel():
                async with session_factory() as db:
                    user = await db.get(HRUser, user_id)
                    return await exam_routes.cancel_exam(exam_id, user, db)

            candidate_start = asyncio.create_task(start())
            await asyncio.wait_for(locked.wait(), timeout=5)
            cancellation = asyncio.create_task(cancel())
            async with session_factory() as observer:
                await _wait_for_exam_lock_wait(observer, cancellation)
            release.set()
            started_attempt = await candidate_start
            cancelled_exam = await cancellation
            async with session_factory() as db:
                persisted_exam = await db.get(Exam, exam_id)
                persisted_attempt = await db.get(Attempt, attempt_id)
                # The start transaction commits before cancellation acquires the exam lock.
                # A concurrent cancellation may commit before start_attempt's final
                # refresh, so the response can already reflect CANCELLED. The
                # durable invariant is that the start was created, then cancellation
                # terminalized the persisted attempt.
                assert started_attempt.id == attempt_id
                assert started_attempt.started_at is not None
                assert cancelled_exam.status == ExamStatus.CANCELLED
                assert persisted_exam.status == ExamStatus.CANCELLED
                assert persisted_attempt.status == AttemptStatus.CANCELLED
        finally:
            await engine.dispose()

    asyncio.run(scenario())



def test_postgres_cancellation_cancels_both_open_attempt_states_and_preserves_terminal_history():
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, user_id, _, not_started_id = await _seed(session_factory)
            async with session_factory() as db:
                user = await db.get(HRUser, user_id)
                exam = await db.get(Exam, exam_id)
                now = datetime.now(timezone.utc)

                active_candidate = await _create_candidate(
                    db, exam_id, user.id, first_name="Active", last_name="Candidate",
                    email="active@example.test",
                )
                terminal_candidate = await _create_candidate(
                    db, exam_id, user.id, first_name="Finished", last_name="Candidate",
                    email="finished@example.test",
                )
                active_link = CandidateLink(
                    exam_id=exam_id, candidate_id=active_candidate.id,
                    token_hash=hash_token(f"active-{uuid4()}"),
                )
                terminal_link = CandidateLink(
                    exam_id=exam_id, candidate_id=terminal_candidate.id,
                    token_hash=hash_token(f"terminal-{uuid4()}"),
                )
                db.add_all([active_link, terminal_link])
                await db.flush()
                active_attempt = Attempt(
                    exam_id=exam_id, candidate_id=active_candidate.id, link_id=active_link.id,
                    status=AttemptStatus.IN_PROGRESS, started_at=now,
                    deadline_at=now + timedelta(minutes=25), active_session_id="active-session",
                )
                terminal_attempt = Attempt(
                    exam_id=exam_id, candidate_id=terminal_candidate.id, link_id=terminal_link.id,
                    status=AttemptStatus.SUBMITTED, started_at=now - timedelta(minutes=5),
                    finished_at=now, score=Decimal("1"), max_score=Decimal("1"),
                )
                db.add_all([active_attempt, terminal_attempt])
                await db.flush()
                decision = HRDecision(
                    attempt_id=terminal_attempt.id,
                    decision=HRDecisionValue.ACCEPT,
                    decided_by=user.id,
                )
                db.add(decision)
                await db.commit()
                active_attempt_id = active_attempt.id
                terminal_attempt_id = terminal_attempt.id

            async with session_factory() as db:
                user = await db.get(HRUser, user_id)
                await exam_routes.cancel_exam(exam_id, user, db)

            async with session_factory() as db:
                assert (await db.get(Attempt, not_started_id)).status == AttemptStatus.CANCELLED
                assert (await db.get(Attempt, active_attempt_id)).status == AttemptStatus.CANCELLED
                terminal = await db.get(Attempt, terminal_attempt_id)
                assert terminal.status == AttemptStatus.SUBMITTED
                assert terminal.score == Decimal("1")
                persisted_decision = await db.scalar(
                    select(HRDecision).where(HRDecision.attempt_id == terminal_attempt_id)
                )
                assert persisted_decision.decision == HRDecisionValue.ACCEPT
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_postgres_unpublish_keeps_not_started_attempt_but_rejects_started_attempt():
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, user_id, _, attempt_id = await _seed(session_factory)
            async with session_factory() as db:
                user = await db.get(HRUser, user_id)
                reverted = await exam_routes.unpublish_exam(exam_id, user, db)
                assert reverted.status == ExamStatus.CREATED

            async with session_factory() as db:
                persisted = await db.get(Attempt, attempt_id)
                assert persisted.status == AttemptStatus.NOT_STARTED

            async with session_factory() as db:
                exam = await db.get(Exam, exam_id)
                exam.status = ExamStatus.PUBLISHED
                attempt = await db.get(Attempt, attempt_id)
                attempt.status = AttemptStatus.IN_PROGRESS
                attempt.started_at = datetime.now(timezone.utc)
                await db.commit()

            async with session_factory() as db:
                user = await db.get(HRUser, user_id)
                with pytest.raises(HTTPException) as error:
                    await exam_routes.unpublish_exam(exam_id, user, db)
                assert error.value.detail["code"] == "EXAM_ALREADY_STARTED"
        finally:
            await engine.dispose()

    asyncio.run(scenario())



def test_postgres_dd14_retention_dry_run_and_apply_preserve_score_and_hr_decision(monkeypatch, tmp_path):
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, user_id, _, attempt_id = await _seed(session_factory)
            now = datetime.now(timezone.utc)
            async with session_factory() as db:
                exam = await db.get(Exam, exam_id)
                exam.link_start_at = now - timedelta(days=92)
                exam.link_end_at = now - timedelta(days=91)
                attempt = await db.get(Attempt, attempt_id)
                attempt.status = AttemptStatus.SUBMITTED
                attempt.started_at = now - timedelta(days=92)
                attempt.finished_at = now - timedelta(days=92)
                attempt.score = Decimal("1")
                attempt.max_score = Decimal("1")
                attempt.deadline_at = now - timedelta(days=92)
                attempt.paused_at = now - timedelta(days=92)
                attempt.active_session_id = "retention-session"
                attempt.session_seen_at = now - timedelta(days=92)
                attempt.current_question_index = 1
                attempt.consent_accepted = True
                attempt.consent_version = "v1"
                attempt.consent_accepted_at = now - timedelta(days=92)
                attempt.preflight = {"browser": "Chrome", "camera": True, "screen": True}
                attempt.recording_status = RecordingStatus.COMPLETE
                candidate = await db.get(Candidate, attempt.candidate_id)
                link = await db.get(CandidateLink, attempt.link_id)
                link.token_encrypted = "recoverable-encrypted-token"
                question = await db.scalar(select(Question).where(Question.exam_id == exam_id))
                option = await db.scalar(select(Option).where(Option.question_id == question.id))
                question.image_url = "/uploads/retained-question.png"
                option.image_url = "/uploads/retained-option.webp"
                question_image_id = question.id
                option_image_id = option.id
                db.add(AttemptQuestion(attempt_id=attempt_id, question_id=question.id, position=0))
                db.add(Answer(attempt_id=attempt_id, question_id=question.id, option_id=option.id))
                db.add(Event(attempt_id=attempt_id, type=EventType.TAB_HIDDEN))
                db.add(Recording(
                    attempt_id=attempt_id, type=RecordingType.CAMERA, segment_no=1,
                    storage_key="camera.webm", status=RecordingStatus.COMPLETE, is_complete=True,
                ))
                db.add(HRDecision(
                    attempt_id=attempt_id, decision=HRDecisionValue.ACCEPT, decided_by=user_id,
                ))
                await db.commit()
                candidate_id = candidate.id
                old_token_hash = link.token_hash

            storage_root = tmp_path / "recordings"
            storage_root.mkdir()
            image_root = tmp_path / "uploads"
            image_root.mkdir()
            (image_root / "retained-question.png").write_bytes(b"question-image")
            (image_root / "retained-option.webp").write_bytes(b"option-image")
            (storage_root / "camera.webm").write_bytes(b"recording")
            recording_id = None
            async with session_factory() as db:
                recording_id = await db.scalar(select(Recording.id).where(Recording.attempt_id == attempt_id))
            chunk_dir = storage_root / ".recording-chunks" / str(recording_id)
            chunk_dir.mkdir(parents=True)
            (chunk_dir / "0000000000-chunk.part").write_bytes(b"chunk")
            from app.services.storage import LocalFilesystemStorage

            monkeypatch.setattr(
                retention,
                "get_storage",
                lambda: LocalFilesystemStorage(storage_root, image_root),
            )

            async with session_factory() as db:
                preview = await retention.cleanup_expired_data(db, now=now, apply=False)
                assert preview["eligible_exams"] == 1
                assert preview["answers"] == 1
                assert preview["attempt_questions"] == 1
                assert preview["events"] == 1
                assert preview["recordings"] == 1
                assert preview["candidate_links"] == 1
                assert preview["deleted_files"] == 0
                assert (storage_root / "camera.webm").exists()

            async with session_factory() as db:
                applied = await retention.cleanup_expired_data(db, now=now, apply=True)
                assert applied["dry_run"] is False
                assert applied["eligible_exams"] == 1
                assert applied["attempt_questions"] == 1
                assert applied["candidate_links"] == 1
                assert applied["deleted_files"] == 2

            async with session_factory() as db:
                candidate = await db.get(Candidate, candidate_id)
                attempt = await db.get(Attempt, attempt_id)
                link = await db.get(CandidateLink, attempt.link_id)
                assert candidate.first_name == retention.ANONYMIZED_FIRST_NAME
                assert candidate.last_name == retention.ANONYMIZED_LAST_NAME
                assert candidate.email is None
                assert candidate.phone is None
                assert applied["anonymized_candidates"] == 1
                assert attempt.score == Decimal("1")
                assert attempt.max_score == Decimal("1")
                assert attempt.status == AttemptStatus.SUBMITTED
                assert attempt.started_at is None
                assert attempt.deadline_at is None
                assert attempt.paused_at is None
                assert attempt.finished_at is None
                assert attempt.active_session_id is None
                assert attempt.session_seen_at is None
                assert attempt.current_question_index == 0
                assert attempt.consent_accepted is False
                assert attempt.consent_version is None
                assert attempt.consent_accepted_at is None
                assert attempt.preflight is None
                assert attempt.recording_status is None
                assert await db.scalar(select(AttemptQuestion.id).where(AttemptQuestion.attempt_id == attempt_id)) is None
                assert await db.scalar(select(Answer.id).where(Answer.attempt_id == attempt_id)) is None
                assert await db.scalar(select(Event.id).where(Event.attempt_id == attempt_id)) is None
                assert await db.scalar(select(Recording.id).where(Recording.attempt_id == attempt_id)) is None
                assert link.token_encrypted is None
                assert link.token_hash != old_token_hash
                retained_question = await db.get(Question, question_image_id)
                retained_option = await db.get(Option, option_image_id)
                assert retained_question.image_url == "/uploads/retained-question.png"
                assert retained_option.image_url == "/uploads/retained-option.webp"
                assert (image_root / "retained-question.png").read_bytes() == b"question-image"
                assert (image_root / "retained-option.webp").read_bytes() == b"option-image"
                decision = await db.scalar(select(HRDecision).where(HRDecision.attempt_id == attempt_id))
                assert decision.decision == HRDecisionValue.ACCEPT
                assert not (storage_root / "camera.webm").exists()
                assert not chunk_dir.exists()
        finally:
            await engine.dispose()

    asyncio.run(scenario())



def test_postgres_hr_attempt_filters_cover_status_recording_and_decision():
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, user_id, _, not_started_id = await _seed(session_factory)
            async with session_factory() as db:
                user = await db.get(HRUser, user_id)
                candidates = [
                    await _create_candidate(
                        db, exam_id, user.id, first_name="Complete", last_name="Candidate",
                        email="complete@example.com",
                    ),
                    await _create_candidate(
                        db, exam_id, user.id, first_name="Incomplete", last_name="Candidate",
                        email="incomplete@example.com",
                    ),
                ]
                links = [
                    CandidateLink(exam_id=exam_id, candidate_id=candidates[0].id, token_hash=hash_token(f"complete-{uuid4()}")),
                    CandidateLink(exam_id=exam_id, candidate_id=candidates[1].id, token_hash=hash_token(f"incomplete-{uuid4()}")),
                ]
                db.add_all(links)
                await db.flush()
                complete_attempt = Attempt(
                    exam_id=exam_id, candidate_id=candidates[0].id, link_id=links[0].id,
                    status=AttemptStatus.SUBMITTED, recording_status=RecordingStatus.COMPLETE,
                    score=Decimal("1"), max_score=Decimal("1"),
                )
                incomplete_attempt = Attempt(
                    exam_id=exam_id, candidate_id=candidates[1].id, link_id=links[1].id,
                    status=AttemptStatus.INTERRUPTED, recording_status=RecordingStatus.INCOMPLETE,
                )
                db.add_all([complete_attempt, incomplete_attempt])
                await db.flush()
                db.add_all([
                    Recording(
                        attempt_id=complete_attempt.id, type=RecordingType.CAMERA, segment_no=1,
                        status=RecordingStatus.COMPLETE, is_complete=True,
                    ),
                    Recording(
                        attempt_id=incomplete_attempt.id, type=RecordingType.CAMERA, segment_no=1,
                        status=RecordingStatus.INCOMPLETE, is_complete=False,
                    ),
                    HRDecision(
                        attempt_id=complete_attempt.id, decision=HRDecisionValue.ACCEPT, decided_by=user.id,
                    ),
                    HRDecision(
                        attempt_id=incomplete_attempt.id, decision=HRDecisionValue.NEEDS_REVIEW, decided_by=user.id,
                    ),
                ])
                await db.commit()
                complete_id = complete_attempt.id
                incomplete_id = incomplete_attempt.id

            async with session_factory() as db:
                user = await db.get(HRUser, user_id)
                by_status = await hr_review_routes.list_attempts(
                    exam_id=exam_id, attempt_status=AttemptStatus.SUBMITTED, user=user, db=db
                )
                by_complete = await hr_review_routes.list_attempts(
                    exam_id=exam_id, recording_complete=True, user=user, db=db
                )
                by_incomplete = await hr_review_routes.list_attempts(
                    exam_id=exam_id, recording_complete=False, user=user, db=db
                )
                by_unset = await hr_review_routes.list_attempts(
                    exam_id=exam_id, decision="UNSET", user=user, db=db
                )
                by_accept = await hr_review_routes.list_attempts(
                    exam_id=exam_id, decision="ACCEPT", user=user, db=db
                )
                by_review = await hr_review_routes.list_attempts(
                    exam_id=exam_id, decision="NEEDS_REVIEW", user=user, db=db
                )
                assert [item.attempt.id for item in by_status] == [complete_id]
                assert [item.attempt.id for item in by_complete] == [complete_id]
                assert {item.attempt.id for item in by_incomplete} == {not_started_id, incomplete_id}
                assert [item.attempt.id for item in by_unset] == [not_started_id]
                assert [item.attempt.id for item in by_accept] == [complete_id]
                assert [item.attempt.id for item in by_review] == [incomplete_id]
        finally:
            await engine.dispose()

    asyncio.run(scenario())



def test_postgres_candidate_skip_advances_without_answer_and_rejects_invalid_states():
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, _, _, attempt_id = await _seed(session_factory)
            now = datetime.now(timezone.utc)
            async with session_factory() as db:
                attempt = await db.get(Attempt, attempt_id)
                attempt.status = AttemptStatus.IN_PROGRESS
                attempt.started_at = now
                attempt.deadline_at = now + timedelta(minutes=20)
                first_question = await db.scalar(select(Question).where(Question.exam_id == exam_id))
                second_question = Question(exam_id=exam_id, text="Second question", score=Decimal("1"))
                db.add(second_question)
                await db.flush()
                second_option = Option(question_id=second_question.id, text="Second option", display_order=1)
                db.add(second_option)
                await db.flush()
                second_question.correct_option_id = second_option.id
                db.add_all([
                    AttemptQuestion(attempt_id=attempt_id, question_id=first_question.id, position=0),
                    AttemptQuestion(attempt_id=attempt_id, question_id=second_question.id, position=1),
                ])
                await db.commit()
                first_question_id = first_question.id
                second_question_id = second_question.id

            async with session_factory() as db:
                attempt = await db.get(Attempt, attempt_id)
                state = await candidate_routes.skip_current_question(attempt, db)
                assert state.total_questions == 2
                assert state.current_question is not None
                assert state.current_question.position == 1
                assert state.current_question.question.id == second_question_id
                assert state.answers == []
                persisted = await db.get(Attempt, attempt_id)
                assert persisted.current_question_index == 1
                assert await db.scalar(
                    select(Answer.id).where(
                        Answer.attempt_id == attempt_id,
                        Answer.question_id == first_question_id,
                    )
                ) is None

            async with session_factory() as db:
                attempt = await db.get(Attempt, attempt_id)
                state = await candidate_routes.skip_current_question(attempt, db)
                assert state.current_question is None
                assert state.total_questions == 2
                persisted = await db.get(Attempt, attempt_id)
                assert persisted.current_question_index == 2

            async with session_factory() as db:
                attempt = await db.get(Attempt, attempt_id)
                attempt.current_question_index = 0
                db.add(Answer(
                    attempt_id=attempt_id,
                    question_id=first_question_id,
                    option_id=(await db.scalar(select(Option.id).where(Option.question_id == first_question_id))),
                ))
                await db.commit()
                with pytest.raises(HTTPException) as error:
                    await candidate_routes.skip_current_question(attempt, db)
                assert error.value.detail["code"] == "QUESTION_ALREADY_ANSWERED"
                await db.rollback()

            async with session_factory() as db:
                attempt = await db.get(Attempt, attempt_id)
                attempt.current_question_index = 1
                attempt.paused_at = datetime.now(timezone.utc)
                await db.commit()
                with pytest.raises(HTTPException) as error:
                    await candidate_routes.skip_current_question(attempt, db)
                assert error.value.detail["code"] == "RECORDING_PAUSED"
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_postgres_answer_is_editable_on_current_question_and_next_question_locks_it():
    """FR-06/FR-19: PUT upserts without advancing; next-question advances; earlier answers stay locked."""
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, _, _, attempt_id = await _seed(session_factory)
            now = datetime.now(timezone.utc)
            async with session_factory() as db:
                attempt = await db.get(Attempt, attempt_id)
                attempt.status = AttemptStatus.IN_PROGRESS
                attempt.started_at = now
                attempt.deadline_at = now + timedelta(minutes=20)
                first = await db.scalar(select(Question).where(Question.exam_id == exam_id))
                first_a = await db.scalar(select(Option.id).where(Option.question_id == first.id))
                first_b_option = Option(question_id=first.id, text="Other", display_order=2)
                second = Question(exam_id=exam_id, text="Second question", score=Decimal("1"))
                db.add_all([first_b_option, second])
                await db.flush()
                second_option = Option(question_id=second.id, text="Second option", display_order=1)
                db.add(second_option)
                await db.flush()
                second.correct_option_id = second_option.id
                db.add_all([
                    AttemptQuestion(attempt_id=attempt_id, question_id=first.id, position=0),
                    AttemptQuestion(attempt_id=attempt_id, question_id=second.id, position=1),
                ])
                await db.commit()
                first_id, first_b, second_id, second_opt = first.id, first_b_option.id, second.id, second_option.id

            async def call(fn, *args):
                async with session_factory() as db:
                    attempt = await db.get(Attempt, attempt_id)
                    return await fn(*args, attempt=attempt, db=db) if args else await fn(attempt=attempt, db=db)

            async def put(question_id, option_id):
                async with session_factory() as db:
                    attempt = await db.get(Attempt, attempt_id)
                    return await candidate_routes.save_answer(
                        question_id, candidate_routes.AnswerUpsert(option_id=option_id), attempt=attempt, db=db
                    )

            async def index_and_answers():
                async with session_factory() as db:
                    persisted = await db.get(Attempt, attempt_id)
                    rows = (await db.execute(select(Answer.question_id, Answer.option_id).where(Answer.attempt_id == attempt_id))).all()
                    return persisted.current_question_index, {q: o for q, o in rows}

            # Next before answering is refused (the UI uses skip-current instead).
            with pytest.raises(HTTPException) as error:
                await call(candidate_routes.next_question)
            assert error.value.detail["code"] == "CURRENT_QUESTION_UNANSWERED"

            # Answer, then change the answer: one row, latest option, no advance.
            await put(first_id, first_a)
            assert await index_and_answers() == (0, {first_id: first_a})
            await put(first_id, first_b)
            assert await index_and_answers() == (0, {first_id: first_b})

            # Answering a later question before reaching it is blocked.
            with pytest.raises(HTTPException) as error:
                await put(second_id, second_opt)
            assert error.value.detail["code"] == "BACK_NAVIGATION_BLOCKED"

            state = await call(candidate_routes.next_question)
            assert state.current_question.question.id == second_id
            assert state.current_question.selected_option_id is None
            assert (await index_and_answers())[0] == 1

            # The previous answer is now locked.
            with pytest.raises(HTTPException) as error:
                await put(first_id, first_a)
            assert error.value.detail["code"] == "BACK_NAVIGATION_BLOCKED"
            assert (await index_and_answers())[1][first_id] == first_b

            await put(second_id, second_opt)
            state = await call(candidate_routes.next_question)
            assert state.current_question is None
            with pytest.raises(HTTPException) as error:
                await call(candidate_routes.next_question)
            assert error.value.detail["code"] == "NO_CURRENT_QUESTION"
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_postgres_hr_status_filter_expires_due_attempt_before_filter_and_refreshes_dashboard():
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, user_id, _, attempt_id = await _seed(session_factory)
            now = datetime.now(timezone.utc)
            async with session_factory() as db:
                attempt = await db.get(Attempt, attempt_id)
                attempt.status = AttemptStatus.IN_PROGRESS
                attempt.started_at = now - timedelta(minutes=26)
                attempt.deadline_at = now - timedelta(minutes=1)
                await db.commit()

                user = await db.get(HRUser, user_id)
                timed_out = await hr_review_routes.list_attempts(
                    exam_id=exam_id,
                    attempt_status=AttemptStatus.TIMED_OUT,
                    recording_complete=None,
                    decision=None,
                    user=user,
                    db=db,
                )
                assert len(timed_out) == 1
                assert timed_out[0].attempt.status == AttemptStatus.TIMED_OUT

                in_progress = await hr_review_routes.list_attempts(
                    exam_id=exam_id,
                    attempt_status=AttemptStatus.IN_PROGRESS,
                    recording_complete=None,
                    decision=None,
                    user=user,
                    db=db,
                )
                assert in_progress == []

                summary = await hr_review_routes.dashboard_summary(user=user, db=db)
                assert summary["completed_attempts"] == 1
                assert summary["pending_decisions"] == 1
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_postgres_expired_recording_pause_becomes_interrupted_before_hr_filter():
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, user_id, _, attempt_id = await _seed(session_factory)
            now = datetime.now(timezone.utc)
            async with session_factory() as db:
                attempt = await db.get(Attempt, attempt_id)
                attempt.status = AttemptStatus.IN_PROGRESS
                attempt.started_at = now - timedelta(minutes=5)
                attempt.deadline_at = now + timedelta(minutes=10)
                attempt.paused_at = now - timedelta(seconds=121)
                await db.commit()

                user = await db.get(HRUser, user_id)
                interrupted = await hr_review_routes.list_attempts(
                    exam_id=exam_id,
                    attempt_status=AttemptStatus.INTERRUPTED,
                    recording_complete=None,
                    decision=None,
                    user=user,
                    db=db,
                )
                assert len(interrupted) == 1
                assert interrupted[0].attempt.status == AttemptStatus.INTERRUPTED
                assert interrupted[0].attempt.recording_status == RecordingStatus.INCOMPLETE
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_postgres_concurrent_hr_decisions_after_expiry_commit_are_serialized(monkeypatch):
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)

            exam_id, user_id, _, attempt_id = await _seed(session_factory)
            now = datetime.now(timezone.utc)
            async with session_factory() as db:
                attempt = await db.get(Attempt, attempt_id)
                attempt.status = AttemptStatus.IN_PROGRESS
                attempt.started_at = now - timedelta(minutes=26)
                attempt.deadline_at = now - timedelta(seconds=1)
                second_user = HRUser(
                    username=f"race-second-hr-{uuid4()}",
                    password_hash="not-used",
                    name="Second Race Reviewer",
                )
                db.add(second_user)
                await db.commit()
                second_user_id = second_user.id

            original_expire = hr_review_routes.expire_if_needed
            arrivals = 0
            both_expiry_checks_complete = asyncio.Event()
            arrivals_lock = asyncio.Lock()

            async def expire_then_synchronize(db, attempt, *, now=None):
                nonlocal arrivals
                result = await original_expire(db, attempt, now=now)
                async with arrivals_lock:
                    arrivals += 1
                    if arrivals == 2:
                        both_expiry_checks_complete.set()
                await asyncio.wait_for(both_expiry_checks_complete.wait(), timeout=10)
                return result

            # Both requests pass expiry handling before either takes the final
            # decision lock. The first expiry call commits TIMED_OUT, deliberately
            # exercising the lock-release window that the endpoint must handle.
            monkeypatch.setattr(hr_review_routes, "expire_if_needed", expire_then_synchronize)

            async def decide(reviewer_id, value):
                async with session_factory() as db:
                    reviewer = await db.get(HRUser, reviewer_id)
                    return await hr_review_routes.set_decision(
                        attempt_id=attempt_id,
                        payload=HRDecisionRequest(decision=value),
                        user=reviewer,
                        db=db,
                    )

            first, second = await asyncio.wait_for(
                asyncio.gather(
                    decide(user_id, HRDecisionValue.ACCEPT),
                    decide(second_user_id, HRDecisionValue.REJECT),
                ),
                timeout=20,
            )

            async with session_factory() as db:
                persisted_attempt = await db.get(Attempt, attempt_id)
                decisions = list((await db.scalars(
                    select(HRDecision).where(HRDecision.attempt_id == attempt_id)
                )).all())
                assert persisted_attempt.status == AttemptStatus.TIMED_OUT
                assert len(decisions) == 1
                assert decisions[0].decision in {HRDecisionValue.ACCEPT, HRDecisionValue.REJECT}
                assert first.decision in {HRDecisionValue.ACCEPT, HRDecisionValue.REJECT}
                assert second.decision in {HRDecisionValue.ACCEPT, HRDecisionValue.REJECT}
        finally:
            await engine.dispose()

    asyncio.run(scenario())
