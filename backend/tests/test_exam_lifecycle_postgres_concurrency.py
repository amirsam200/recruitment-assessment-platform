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
from app.db import Base
from app.enums import AttemptStatus, ExamStatus
from app.models import Attempt, Candidate, CandidateLink, Exam, HRUser, Option, Question
from app.schemas import PreflightRequest, StartAttemptRequest
from app.security import hash_token


DATABASE_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set TEST_POSTGRES_URL to run real PostgreSQL concurrency tests.",
)


async def _seed(session_factory):
    token = f"race-test-{uuid4()}"
    async with session_factory() as db:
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

        person = Candidate(
            exam_id=exam.id,
            first_name="Race",
            last_name="Candidate",
            email="race@example.test",
        )
        db.add(person)
        await db.flush()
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
                assert persisted_attempt.status == AttemptStatus.NOT_STARTED
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_postgres_candidate_start_wins_race_and_cancellation_is_rejected(monkeypatch):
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
            with pytest.raises(HTTPException) as error:
                await cancellation
            assert error.value.detail["code"] == "ACTIVE_ATTEMPT_EXISTS"
            async with session_factory() as db:
                persisted_exam = await db.get(Exam, exam_id)
                persisted_attempt = await db.get(Attempt, attempt_id)
                assert started_attempt.status == AttemptStatus.IN_PROGRESS
                assert persisted_attempt.status == AttemptStatus.IN_PROGRESS
                assert persisted_exam.status == ExamStatus.PUBLISHED
        finally:
            await engine.dispose()

    asyncio.run(scenario())
