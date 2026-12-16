"""Spec 11 AC2, AC3, AC7, AC8 against PostgreSQL (set TEST_POSTGRES_URL to a disposable database)."""

import asyncio
import json
import os
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import get_settings
from app.db import Base, get_db
from app.dependencies import get_current_hr
from app.main import app
from app.models import HRUser, KnowledgeChunk, Organization, QuestionBankItem, QuestionSuggestion
from app.services import ai

DATABASE_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="Set TEST_POSTGRES_URL to run PostgreSQL question author tests.")

DOC_TEXT = """# دریافت کالای مرجوعی

کالای مرجوعی ابتدا با شماره‌ی سفارش و فاکتور مرجوعی تطبیق داده می‌شود. اگر بسته آسیب دیده باشد، کارشناس انبار
از آن عکس می‌گیرد و گزارش آسیب ثبت می‌کند. کالای تطبیق‌شده به قفسه‌ی قرنطینه منتقل می‌شود.

# ارسال سفارش

بسته‌های آماده‌ی ارسال باید پیش از ساعت ۱۶ به پیک تحویل داده شوند و برچسب مقصد روی بسته نصب شود."""

QUESTION = {
    "text": "کالای مرجوعی پس از تطبیق با فاکتور به کدام بخش انبار منتقل می‌شود؟",
    "options": ["قفسه‌ی قرنطینه", "قفسه‌ی فروش", "اسکله‌ی ارسال", "دفتر مالی"],
    "correct_option_index": 0, "rationale_fa": "طبق دستورالعمل.", "source_ids": ["K1"],
    "difficulty": "MEDIUM", "skill": "انبارداری",
}


async def _seed_org(session_factory, suffix):
    async with session_factory() as db:
        org = Organization(id=uuid4(), name=f"QA {suffix}", slug=f"qa-{suffix}", is_active=True)
        db.add(org)
        await db.flush()
        user = HRUser(username=f"qa-{suffix}", password_hash="not-used", name="QA", organization_id=org.id)
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


def _provider(monkeypatch, script, calls):
    monkeypatch.setattr(get_settings(), "AI_BASE_URL", "http://ai.test/v1")
    monkeypatch.setattr(get_settings(), "AI_API_KEY", "sk-test-key")
    monkeypatch.setattr(get_settings(), "AI_ENGINE", "provider")
    monkeypatch.setattr(get_settings(), "AI_MODEL", "test-model")

    def handler(request):
        calls.append(json.loads(request.content))
        item = script.pop(0)
        if isinstance(item, int):
            return httpx.Response(item)
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(item, ensure_ascii=False)}}]})

    monkeypatch.setattr(ai, "_transport", httpx.MockTransport(handler))


def test_question_author_end_to_end_isolation_accept_and_reject(monkeypatch):
    monkeypatch.setattr(get_settings(), "AI_QUESTION_AGENT_ENABLED", True)
    calls: list[dict] = []
    script: list = []
    _provider(monkeypatch, script, calls)

    async def scenario():
        engine = create_async_engine(DATABASE_URL, pool_size=5, max_overflow=0)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        previous = app.dependency_overrides.copy()
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)
            user_a = await _seed_org(session_factory, uuid4().hex[:8])
            user_b = await _seed_org(session_factory, uuid4().hex[:8])
            current = {"user": user_a}

            async def override_db():
                async with session_factory() as db:
                    yield db

            app.dependency_overrides[get_db] = override_db
            app.dependency_overrides[get_current_hr] = lambda: current["user"]
            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(transport=transport, base_url="http://test",
                                         headers={"Origin": "http://localhost:3000"}) as client:
                # Org A: manual bank item (also proves the shared helper) and a knowledge doc (upload).
                manual = await client.post("/api/v1/hr/question-bank", json={
                    "text": "زمان تحویل بسته‌ها به پیک چه زمانی است؟", "score": 2,
                    "options": [{"text": t, "display_order": i} for i, t in enumerate(["۱۲", "۱۶", "۱۸", "۲۰"], 1)],
                    "correct_option_index": 1, "difficulty": "MEDIUM", "question_type": "SINGLE_CHOICE",
                })
                assert manual.status_code == 201, manual.text
                up = await client.post("/api/v1/hr/knowledge/documents",
                                       files={"file": ("انبار.md", DOC_TEXT.encode("utf-8"), "text/markdown")})
                assert up.status_code == 201, up.text
                doc = up.json()
                assert doc["source_type"] == "MARKDOWN" and doc["chunk_count"] >= 1 and doc["title"] == "انبار"
                listed = (await client.get("/api/v1/hr/knowledge/documents")).json()
                assert [d["id"] for d in listed] == [doc["id"]] and "text" not in listed[0]

                # AC3 through the API: grounded, PENDING rows, sources are real chunk ids of org A.
                script.extend([{"questions": [QUESTION]}, {"reviews": [{"index": 0, "ok": True, "issues_fa": ""}]}])
                body = {"brief": "روال کالای مرجوعی و قرنطینه در انبار", "skill": "انبارداری",
                        "difficulty": "MEDIUM", "count": 1}
                out = await client.post("/api/v1/hr/question-author/suggest", json=body)
                assert out.status_code == 200, out.text
                data = out.json()
                assert data["status"] == "ok" and data["grounded"] is True and data["model"] == "test-model"
                assert [s["kind"] for s in data["steps"]] == ["retrieve", "generate", "validate", "critique", "done"]
                [suggestion] = data["suggestions"]
                assert suggestion["status"] == "PENDING" and suggestion["sources"]
                assert suggestion["sources"][0]["document_title"] == "انبار"
                assert len(suggestion["sources"][0]["excerpt"]) <= 200
                # The existing bank question never reaches the model.
                assert all("زمان تحویل بسته‌ها به پیک" not in json.dumps(c, ensure_ascii=False) for c in calls)
                async with session_factory() as db:
                    row = await db.get(QuestionSuggestion, suggestion["id"])
                    chunk = await db.get(KnowledgeChunk, row.source_chunk_ids[0])
                    assert chunk is not None and chunk.organization_id == user_a.organization_id
                    assert str(row.batch_id) == data["batch_id"] and row.grounded is True

                # AC2: org B sees nothing of org A and cannot act on it.
                current["user"] = user_b
                assert (await client.get("/api/v1/hr/knowledge/documents")).json() == []
                assert (await client.get("/api/v1/hr/question-author/suggestions")).json() == []
                assert (await client.delete(f"/api/v1/hr/knowledge/documents/{doc['id']}")).status_code == 404
                sid = suggestion["id"]
                assert (await client.post(f"/api/v1/hr/question-author/suggestions/{sid}/accept",
                                          json={"score": 1})).status_code == 404
                assert (await client.post(f"/api/v1/hr/question-author/suggestions/{sid}/reject")).status_code == 404
                script.extend([{"questions": [dict(QUESTION, source_ids=[])]},
                           {"reviews": [{"index": 0, "ok": True, "issues_fa": ""}]}])
                b_out = (await client.post("/api/v1/hr/question-author/suggest", json=body)).json()
                assert b_out["grounded"] is False  # org A's chunks are not retrievable by org B
                assert "قرنطینه" not in json.dumps(calls[-2], ensure_ascii=False).split("منابع:")[1]
                current["user"] = user_a

                # AC7: provider down -> unavailable, HTTP 200, no rows.
                async with session_factory() as db:
                    before = await db.scalar(select(func.count(QuestionSuggestion.id)))
                script.extend([503])
                down = await client.post("/api/v1/hr/question-author/suggest", json=body)
                assert down.status_code == 200 and down.json()["status"] == "unavailable"
                assert down.json()["suggestions"] == [] and down.json()["message_fa"]
                monkeypatch.setattr(get_settings(), "AI_ENGINE", "rules")
                rules = (await client.post("/api/v1/hr/question-author/suggest", json=body)).json()
                assert rules["status"] == "unavailable" and "نیاز دارد" in rules["message_fa"]
                monkeypatch.setattr(get_settings(), "AI_ENGINE", "provider")
                async with session_factory() as db:
                    assert await db.scalar(select(func.count(QuestionSuggestion.id))) == before

                # AC8: accept creates a bank item identical to manual creation; second accept 409.
                accepted = await client.post(f"/api/v1/hr/question-author/suggestions/{sid}/accept",
                                             json={"score": "2.5"})
                assert accepted.status_code == 200, accepted.text
                item = accepted.json()["bank_item"]
                assert accepted.json()["suggestion"]["status"] == "ACCEPTED"
                assert accepted.json()["suggestion"]["bank_item_id"] == item["id"]
                assert [o["text"] for o in item["options"]] == QUESTION["options"]
                assert [o["display_order"] for o in item["options"]] == [1, 2, 3, 4]
                assert [o["is_correct"] for o in item["options"]] == [True, False, False, False]
                assert Decimal(item["score"]) == Decimal("2.5") and item["skill"] == "انبارداری"
                async with session_factory() as db:
                    bank = await db.get(QuestionBankItem, item["id"])
                    assert bank.organization_id == user_a.organization_id and bank.created_by == user_a.id
                    assert bank.is_active and bank.question_type == "SINGLE_CHOICE"
                fetched = (await client.get(f"/api/v1/hr/question-bank/{item['id']}")).json()
                manual_item = manual.json()
                assert set(fetched) == set(manual_item)
                again = await client.post(f"/api/v1/hr/question-author/suggestions/{sid}/accept", json={"score": 1})
                assert again.status_code == 409
                assert (await client.post(f"/api/v1/hr/question-author/suggestions/{sid}/reject")).status_code == 409

                # Accept with HR edits; invalid edits are 422 and change nothing.
                script.extend([{"questions": [dict(QUESTION, text="کارشناس انبار پیش از انتقال کالای مرجوعی چه چیزی را کنترل می‌کند؟")]},
                           {"reviews": [{"index": 0, "ok": True, "issues_fa": ""}]}])
                second = (await client.post("/api/v1/hr/question-author/suggest", json=body)).json()
                sid2 = second["suggestions"][0]["id"]
                bad = await client.post(f"/api/v1/hr/question-author/suggestions/{sid2}/accept",
                                        json={"score": 1, "correct_option_index": 5})
                assert bad.status_code == 422
                edited = await client.post(f"/api/v1/hr/question-author/suggestions/{sid2}/accept", json={
                    "score": 3, "text": "متن ویرایش‌شده‌ی سؤال توسط HR برای کالای مرجوعی؟",
                    "options": ["الف", "ب", "ج"], "correct_option_index": 2, "difficulty": "HARD",
                })
                assert edited.status_code == 200, edited.text
                edited_item = edited.json()["bank_item"]
                assert edited_item["text"].startswith("متن ویرایش‌شده") and edited_item["difficulty"] == "HARD"
                assert [o["is_correct"] for o in edited_item["options"]] == [False, False, True]

                # Reject works; listing by status.
                script.extend([{"questions": [dict(QUESTION, text="برچسب مقصد در کدام مرحله روی بسته‌ی سفارش نصب می‌شود؟")]},
                           {"reviews": [{"index": 0, "ok": True, "issues_fa": ""}]}])
                third = (await client.post("/api/v1/hr/question-author/suggest", json=body)).json()
                sid3 = third["suggestions"][0]["id"]
                rejected = await client.post(f"/api/v1/hr/question-author/suggestions/{sid3}/reject")
                assert rejected.status_code == 200 and rejected.json()["status"] == "REJECTED"
                pending = (await client.get("/api/v1/hr/question-author/suggestions?status=PENDING")).json()
                assert sid3 not in [s["id"] for s in pending]
                rejected_list = (await client.get("/api/v1/hr/question-author/suggestions?status=REJECTED")).json()
                assert [s["id"] for s in rejected_list] == [sid3]

                # Soft delete: an inactive document is never retrieved.
                gone = await client.delete(f"/api/v1/hr/knowledge/documents/{doc['id']}")
                assert gone.status_code == 200 and gone.json()["is_active"] is False
                assert (await client.get("/api/v1/hr/knowledge/documents")).json() == []
                script.extend([{"questions": [dict(QUESTION, source_ids=[])]},
                           {"reviews": [{"index": 0, "ok": True, "issues_fa": ""}]}])
                after_delete = (await client.post("/api/v1/hr/question-author/suggest", json=body)).json()
                assert after_delete["grounded"] is False
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous)
            await engine.dispose()

    asyncio.run(scenario())
