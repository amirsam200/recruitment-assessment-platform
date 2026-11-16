from __future__ import annotations

import re
from collections import Counter
from statistics import mean
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..enums import AttemptStatus, RecordingStatus
from ..models import Attempt, Event, Recording

SUPPORTED_INTENTS = {
    "STATUS_COUNT": ["status", "وضعیت", "تعداد", "چند نفر", "چند آزمون"],
    "SCORE_STATS": ["میانگین نمره", "حداقل نمره", "حداکثر نمره", "average score", "mean score", "score"],
    "MOST_EVENTS": ["بیشترین رویداد", "بیشترین event", "most events", "event"],
    "INCOMPLETE_RECORDINGS": ["ضبط", "رکورد ناقص", "incomplete recording", "recording"],
}


def classify_intent(question: str) -> str | None:
    q = question.lower().replace("\u200c", "").strip()
    for intent, phrases in SUPPORTED_INTENTS.items():
        if any(p.lower() in q for p in phrases):
            return intent
    return None


async def query_report(db: AsyncSession, exam_id: UUID, question: str) -> dict[str, Any]:
    intent = classify_intent(question)
    if not intent:
        return {
            "supported": False,
            "intent": None,
            "answer": None,
            "result": None,
            "reason": "Only four report categories are supported in the MVP.",
        }

    if intent == "STATUS_COUNT":
        result = await db.execute(
            select(Attempt.status, func.count(Attempt.id))
            .where(Attempt.exam_id == exam_id)
            .group_by(Attempt.status)
        )
        counts = {status.value: count for status, count in result.all()}
        return {"supported": True, "intent": intent, "result": {"counts_by_status": counts}, "answer": None}

    if intent == "SCORE_STATS":
        result = await db.execute(
            select(Attempt.score)
            .where(
                Attempt.exam_id == exam_id,
                Attempt.status.in_([AttemptStatus.SUBMITTED, AttemptStatus.TIMED_OUT, AttemptStatus.INTERRUPTED]),
                Attempt.score.is_not(None),
            )
        )
        scores = [float(x) for x in result.scalars().all()]
        data = {
            "count": len(scores),
            "mean": round(mean(scores), 2) if scores else None,
            "min": min(scores) if scores else None,
            "max": max(scores) if scores else None,
        }
        return {"supported": True, "intent": intent, "result": data, "answer": None}

    if intent == "MOST_EVENTS":
        result = await db.execute(
            select(Event.attempt_id, func.count(Event.id).label("event_count"))
            .join(Attempt, Attempt.id == Event.attempt_id)
            .where(Attempt.exam_id == exam_id)
            .group_by(Event.attempt_id)
            .order_by(func.count(Event.id).desc())
            .limit(10)
        )
        rows = [{"attempt_id": str(attempt_id), "event_count": count} for attempt_id, count in result.all()]
        return {"supported": True, "intent": intent, "result": {"attempts": rows}, "answer": None}

    result = await db.execute(
        select(Recording.attempt_id, Recording.type, Recording.status)
        .join(Attempt, Attempt.id == Recording.attempt_id)
        .where(
            Attempt.exam_id == exam_id,
            Recording.status != RecordingStatus.COMPLETE,
        )
        .order_by(Recording.attempt_id)
    )
    rows = [
        {"attempt_id": str(attempt_id), "type": recording_type.value, "status": status.value}
        for attempt_id, recording_type, status in result.all()
    ]
    return {"supported": True, "intent": intent, "result": {"attempts": rows}, "answer": None}


async def summarize_events_with_optional_provider(events: list[dict[str, Any]]) -> tuple[bool, str | None, str | None]:
    settings = get_settings()
    if not settings.AI_BASE_URL or not settings.AI_API_KEY:
        return False, None, "AI provider is not configured."

    prompt = (
        "Summarize only the supplied candidate event log. Do not invent events, do not call anything proof of cheating, "
        "and do not mention information not present in the log. Keep the result concise and factual.\n\n"
        + str(events)
    )
    headers = {"Authorization": f"Bearer {settings.AI_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": settings.AI_MODEL,
        "messages": [
            {"role": "system", "content": "You summarize HR exam event logs conservatively."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(settings.AI_BASE_URL.rstrip("/") + "/chat/completions", headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            text = data["choices"][0]["message"]["content"]
            return True, text, None
    except Exception as exc:
        return False, None, f"AI provider unavailable: {type(exc).__name__}"
