import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import models
from app.dependencies import get_current_hr
from app.db import Base, get_db
from app.enums import ExamStatus
from app.main import app
from app.models import (
    Candidate,
    CandidateProfile,
    Exam,
    HRUser,
    Option,
    Organization,
    Question,
)


DATABASE_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set TEST_POSTGRES_URL to run PostgreSQL bank API integration tests.",
)


async def _prepare_database(engine):
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)


async def _seed_workspace(session_factory, *, suffix):
    async with session_factory() as db:
        organization = Organization(
            id=uuid4(),
            name=f"Bank API Test {suffix}",
            slug=f"bank-api-{suffix}",
            is_active=True,
        )
        db.add(organization)
        await db.flush()
        user = HRUser(
            username=f"bank-api-{suffix}",
            password_hash="not-used",
            name="Bank API Tester",
            organization_id=organization.id,
        )
        db.add(user)
        await db.flush()
        now = datetime.now(timezone.utc)
        exam = Exam(
            title=f"Bank API Exam {suffix}",
            status=ExamStatus.CREATED,
            duration_minutes=25,
            link_start_at=now - timedelta(hours=1),
            link_end_at=now + timedelta(days=1),
            created_by=user.id,
            organization_id=organization.id,
        )
        db.add(exam)
        await db.commit()
        await db.refresh(user)
        await db.refresh(exam)
        return user, exam


def test_candidate_bank_api_create_update_exam_snapshot_and_organization_isolation():
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        previous_overrides = app.dependency_overrides.copy()
        try:
            await _prepare_database(engine)
            hr_user, exam = await _seed_workspace(session_factory, suffix=uuid4().hex[:8])
            other_user, _ = await _seed_workspace(session_factory, suffix=uuid4().hex[:8])
            current_user = {"value": hr_user}

            async def override_db():
                async with session_factory() as db:
                    yield db

            app.dependency_overrides[get_db] = override_db
            app.dependency_overrides[get_current_hr] = lambda: current_user["value"]

            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://test",
                headers={"Origin": "http://localhost:3000"},
            ) as client:
                created = await client.post(
                    "/api/v1/hr/candidate-bank",
                    json={
                        "first_name": "  Ada ",
                        "last_name": " Lovelace  ",
                        "email": "ada@example.com",
                    },
                )
                assert created.status_code == 201, created.text
                profile = created.json()
                assert profile["first_name"] == "Ada"
                assert profile["last_name"] == "Lovelace"

                listed = await client.get("/api/v1/hr/candidate-bank?search=ada")
                assert listed.status_code == 200
                assert [row["id"] for row in listed.json()] == [profile["id"]]

                added = await client.post(
                    f"/api/v1/hr/exams/{exam.id}/candidates/from-bank/{profile['id']}"
                )
                assert added.status_code == 201, added.text
                membership = added.json()
                assert membership["profile_id"] == profile["id"]
                assert membership["first_name"] == "Ada"

                duplicate = await client.post(
                    f"/api/v1/hr/exams/{exam.id}/candidates/from-bank/{profile['id']}"
                )
                assert duplicate.status_code == 409
                assert duplicate.json()["error"]["code"] == "CANDIDATE_ALREADY_IN_EXAM"

                updated = await client.patch(
                    f"/api/v1/hr/candidate-bank/{profile['id']}",
                    json={"first_name": "Augusta"},
                )
                assert updated.status_code == 200, updated.text
                assert updated.json()["first_name"] == "Augusta"

                async with session_factory() as db:
                    snapshot = await db.scalar(
                        select(Candidate).where(Candidate.id == UUID(membership["id"]))
                    )
                    assert snapshot.first_name == "Ada"
                    assert snapshot.profile_id == UUID(profile["id"])

                current_user["value"] = other_user
                other_org_list = await client.get("/api/v1/hr/candidate-bank")
                assert other_org_list.status_code == 200
                assert other_org_list.json() == []

                cross_org_read = await client.get(
                    f"/api/v1/hr/candidate-bank/{profile['id']}"
                )
                assert cross_org_read.status_code == 404
                assert cross_org_read.json()["error"]["code"] == "CANDIDATE_PROFILE_NOT_FOUND"
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous_overrides)
            await engine.dispose()

    asyncio.run(scenario())


def test_question_bank_api_create_copy_archive_and_organization_isolation():
    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        previous_overrides = app.dependency_overrides.copy()
        try:
            await _prepare_database(engine)
            hr_user, exam = await _seed_workspace(session_factory, suffix=uuid4().hex[:8])
            other_user, other_exam = await _seed_workspace(session_factory, suffix=uuid4().hex[:8])
            current_user = {"value": hr_user}

            async def override_db():
                async with session_factory() as db:
                    yield db

            app.dependency_overrides[get_db] = override_db
            app.dependency_overrides[get_current_hr] = lambda: current_user["value"]

            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://test",
                headers={"Origin": "http://localhost:3000"},
            ) as client:
                category_response = await client.post(
                    "/api/v1/hr/question-categories",
                    json={"name": "استدلال منطقی", "slug": f"logical-{uuid4().hex[:8]}"},
                )
                assert category_response.status_code == 201, category_response.text
                category_id = category_response.json()["id"]

                created = await client.post(
                    "/api/v1/hr/question-bank",
                    json={
                        "text": "کدام گزینه عدد اول است؟",
                        "score": "2",
                        "category_id": category_id,
                        "difficulty": "MEDIUM",
                        "options": [
                            {"text": "9", "display_order": 1},
                            {"text": "11", "display_order": 2},
                        ],
                        "correct_option_index": 1,
                    },
                )
                assert created.status_code == 201, created.text
                item = created.json()
                assert item["options"][1]["is_correct"] is True
                assert item["options"][0]["is_correct"] is False

                listed = await client.get(
                    f"/api/v1/hr/question-bank?category_id={category_id}"
                )
                assert listed.status_code == 200
                assert [row["id"] for row in listed.json()] == [item["id"]]

                copied = await client.post(
                    f"/api/v1/hr/exams/{exam.id}/questions/from-bank/{item['id']}"
                )
                assert copied.status_code == 201, copied.text
                question = copied.json()
                assert question["text"] == item["text"]
                assert question["correct_option_id"]
                assert len(question["options"]) == 2

                async with session_factory() as db:
                    persisted = await db.get(Question, UUID(question["id"]))
                    options = (
                        await db.scalars(
                            select(Option).where(Option.question_id == persisted.id)
                        )
                    ).all()
                    assert persisted.bank_item_id is not None
                    assert len(options) == 2
                    assert persisted.correct_option_id in {option.id for option in options}

                archived = await client.post(
                    f"/api/v1/hr/question-bank/{item['id']}/archive"
                )
                assert archived.status_code == 200
                assert archived.json()["is_active"] is False

                archived_copy = await client.post(
                    f"/api/v1/hr/exams/{exam.id}/questions/from-bank/{item['id']}"
                )
                assert archived_copy.status_code == 409
                assert archived_copy.json()["error"]["code"] == "QUESTION_BANK_ITEM_ARCHIVED"

                current_user["value"] = other_user
                other_org_list = await client.get("/api/v1/hr/question-bank")
                assert other_org_list.status_code == 200
                assert other_org_list.json() == []

                cross_org_read = await client.get(
                    f"/api/v1/hr/question-bank/{item['id']}"
                )
                assert cross_org_read.status_code == 404
                assert cross_org_read.json()["error"]["code"] == "QUESTION_BANK_ITEM_NOT_FOUND"

                cross_org_copy = await client.post(
                    f"/api/v1/hr/exams/{other_exam.id}/questions/from-bank/{item['id']}"
                )
                assert cross_org_copy.status_code == 404
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous_overrides)
            await engine.dispose()

    asyncio.run(scenario())
