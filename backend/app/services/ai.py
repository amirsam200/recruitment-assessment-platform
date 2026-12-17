from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from statistics import mean
from typing import Any, Iterable
from uuid import UUID

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..enums import AttemptStatus, EventType, RecordingStatus
from ..models import Attempt, Event, Recording
from .excel_export import EVENT_NAMES, EVENT_TIME_FORMAT, STATUS_LABELS, to_tehran
from .ai_usage import current_investigator_usage

SUPPORTED_INTENTS = {
    # Specific report intents must precede the generic count/status intent.
    "MOST_EVENTS": ["بیشترین رویداد", "بیشترین رخداد", "بیشترین تعداد رخداد", "بیشترین event", "most events", "event"],
    "INCOMPLETE_RECORDINGS": [
        "ضبط ناقص", "ضبط‌های ناقص", "ضبط های ناقص", "ضبطها ناقص", "ضبط ها ناقص", "ضبط ناتمام",
        "رکورد ناقص", "incomplete recording", "incomplete recordings",
    ],
    "SCORE_STATS": ["میانگین نمره", "حداقل نمره", "حداکثر نمره", "average score", "mean score", "score"],
    "STATUS_COUNT": ["status", "وضعیت", "تعداد", "چند نفر", "چند آزمون"],
}

# Recording-only questions are not one of the four supported report intents.
RECORDING_TERMS = ("ضبط", "رکورد", "recording")

# Fixed user-facing texts (Spec 05)
UNSUPPORTED_REASON = "خارج از گزارش‌های پشتیبانی‌شده"
NO_EVENTS_SUMMARY = "برای این تلاش رخدادی ثبت نشده است."
SUMMARY_UNAVAILABLE = "خلاصه در دسترس نیست؛ فهرست خام رخدادها را ببینید."

# AI-FR-01/05: the only fields of an event the model may see
SUMMARY_FIELDS = ("type", "started_at", "duration_ms")

# Criterion 16: a summary that states a cheating verdict is discarded
VERDICT_TERMS = ("تقلب کرد", "متقلب", "cheat", "fraud")


# Optional test hook: an httpx transport (MockTransport) instead of the network
_transport: httpx.AsyncBaseTransport | None = None


def classify_intent(question: str) -> str | None:
    q = question.lower().replace("‌", "").strip()
    has_incomplete_recording_intent = any(
        phrase.lower().replace("‌", "") in q
        for phrase in SUPPORTED_INTENTS["INCOMPLETE_RECORDINGS"]
    )
    if any(term in q for term in RECORDING_TERMS) and not has_incomplete_recording_intent:
        return None
    for intent, phrases in SUPPORTED_INTENTS.items():
        if any(p.lower().replace("‌", "") in q for p in phrases):
            return intent
    return None


# --- provider ---

def provider_configured() -> bool:
    settings = get_settings()
    return bool(settings.AI_BASE_URL and settings.AI_API_KEY)


async def _chat(system: str, user: str, timeout: float = 15, json_mode: bool = False,
                extra_user: str | None = None) -> str:
    """One OpenAI-compatible chat completion. Raises on any error.

    json_mode sends response_format=json_object. Provider errors are propagated so the
    caller can fall back without silently issuing a second completion.
    """
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.AI_API_KEY}", "Content-Type": "application/json"}
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if extra_user:
        messages.append({"role": "user", "content": extra_user})
    payload: dict[str, Any] = {"model": settings.AI_MODEL, "messages": messages, "temperature": 0}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    url = settings.AI_BASE_URL.rstrip("/") + "/chat/completions"
    usage = current_investigator_usage()
    if usage is not None:
        usage.request_started()
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=_transport) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            body = response.json()
        if usage is not None:
            usage.response_received(body.get("usage"), body.get("model") or settings.AI_MODEL)
        text = body["choices"][0]["message"]["content"]
    except Exception:
        if usage is not None:
            usage.request_failed()
        raise
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty model answer")
    return text.strip()


# --- event summary (AI-FR-01..03, AI-FR-05) ---

def build_event_summary_input(events: Iterable[Event]) -> list[dict[str, Any]]:
    """Type (section 8 name), Tehran start time and duration only; metadata never leaves."""
    ordered = sorted(events, key=lambda e: e.started_at)
    return [
        {
            "type": EVENT_NAMES[e.type],
            "started_at": to_tehran(e.started_at).strftime(EVENT_TIME_FORMAT),
            "duration_ms": e.duration_ms,
        }
        for e in ordered
    ]


SUMMARY_SYSTEM_PROMPT = (
    "تو دستیار منابع انسانی هستی و فقط فهرست رخدادهای یک آزمون را خلاصه می‌کنی.\n"
    "قواعد:\n"
    "- فقط از رخدادهای داده‌شده استفاده کن؛ رخداد تازه نساز.\n"
    "- به ترتیب زمانی بنویس، کوتاه و فارسی.\n"
    "- برای رخدادها علت حدس نزن.\n"
    "- هیچ رخدادی را حکم تقلب ندان و به داوطلب تقلب نسبت نده.\n"
    "- در پایان یادآوری کن که رخدادها فقط نشانه‌ی نیاز به بازبینی‌اند، نه اثبات؛ تصمیم با منابع انسانی است.\n"
    "- زمان‌ها به وقت تهران‌اند."
)


def _contains_event_label(text: str, label: str) -> bool:
    """Match an event name/label as a phrase, allowing Persian spacing variants."""
    parts = [re.escape(part) for part in re.split(r"[\s\u200c]+", label.strip()) if part]
    if not parts:
        return False
    phrase = r"[\s\u200c]+".join(parts)
    return re.search(rf"(?<!\w){phrase}(?!\w)", text, flags=re.IGNORECASE) is not None


def summary_is_safe(text: str, input_names: set[str]) -> bool:
    """Reject verdicts and every technical or Persian label for events absent from input."""
    lowered = text.lower()
    if any(term in lowered for term in VERDICT_TERMS):
        return False
    for event_type, canonical_name in EVENT_NAMES.items():
        if canonical_name in input_names or event_type.value in input_names:
            continue
        aliases = (canonical_name, event_type.value, EVENT_LABELS_FA.get(canonical_name))
        if any(alias and _contains_event_label(text, alias) for alias in aliases):
            return False
    return True


EVENT_LABELS_FA = {
    "TabHidden": "خروج از تب آزمون",
    "TabVisible": "بازگشت به تب آزمون",
    "CopyAttempt": "تلاش برای کپی",
    "PasteAttempt": "تلاش برای چسباندن",
    "CutAttempt": "تلاش برای برش متن",
    "Idle": "شروع عدم فعالیت",
    "IdleEnded": "پایان عدم فعالیت",
    "FullscreenExit": "خروج از حالت تمام‌صفحه",
    "CameraStopped": "قطع دوربین",
    "ScreenShareStopped": "قطع اشتراک صفحه",
    "RecordingGap": "ازسرگیری ضبط",
    "NetworkDisconnected": "قطع شبکه",
    "NetworkRestored": "اتصال مجدد شبکه",
    "Reentered": "ورود مجدد داوطلب",
    "ConcurrentSessionBlocked": "مسدودشدن ورود هم‌زمان",
    "PersonNotDetected": "عدم تشخیص انسان در تصویر",
    "PersonDetected": "تشخیص مجدد حضور انسان",
}


def _persian_number(value: int | float) -> str:
    raw = f"{value:g}" if isinstance(value, float) else str(value)
    return raw.translate(str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫"))


def summarize_events_with_rules(events: list[dict[str, Any]]) -> str:
    """Build a factual Persian summary using only event type, Tehran time and duration."""
    if not events:
        return NO_EVENTS_SUMMARY

    counts: dict[str, int] = {}
    for item in events:
        label = EVENT_LABELS_FA.get(item["type"], item["type"])
        counts[label] = counts.get(label, 0) + 1
    total = len(events)
    parts = [f"{label}: {_persian_number(count)}" for label, count in counts.items()]
    lines = [
        f"در مجموع {_persian_number(total)} رخداد نظارتی ثبت شده است.",
        "تفکیک رخدادها: " + "، ".join(parts) + ".",
    ]

    # Keep the narrative bounded for long attempts; the raw event list remains available.
    for item in events[:8]:
        label = EVENT_LABELS_FA.get(item["type"], item["type"])
        detail = f"{label} در ساعت {item['started_at']} ثبت شده است"
        duration = item.get("duration_ms")
        if duration is not None:
            seconds = round(max(0, duration) / 1000, 1)
            detail += f"؛ مدت ثبت‌شده {_persian_number(seconds)} ثانیه"
        lines.append(detail + ".")

    if total > 8:
        lines.append(f"{_persian_number(total - 8)} رخداد دیگر در فهرست کامل پایین صفحه قابل مشاهده است.")
    lines.append("این رخدادها به‌تنهایی اثبات‌کننده تخلف نیستند و صرفاً می‌توانند مبنای بازبینی انسانی باشند.")
    return "\n".join(lines)


async def summarize_events_with_optional_provider(
    events: list[dict[str, Any]],
) -> tuple[bool, str | None, str | None]:
    """Use deterministic rules by default; optionally use an LLM when explicitly configured."""
    safe_events = [{k: e.get(k) for k in SUMMARY_FIELDS} for e in events]
    if not safe_events:
        return True, NO_EVENTS_SUMMARY, None

    settings = get_settings()
    engine = getattr(settings, "AI_ENGINE", "rules")
    if engine != "provider":
        return True, summarize_events_with_rules(safe_events), None

    if not provider_configured():
        return True, summarize_events_with_rules(safe_events), None

    user = "رخدادها (JSON):\n" + json.dumps(safe_events, ensure_ascii=False)
    try:
        text = await _chat(SUMMARY_SYSTEM_PROMPT, user)
    except Exception:
        return True, summarize_events_with_rules(safe_events), None
    if not summary_is_safe(text, {e["type"] for e in safe_events}):
        return True, summarize_events_with_rules(safe_events), None
    return True, text, None

# --- report query (AI-FR-04) ---

def _num(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def template_answer(intent: str, result: dict[str, Any]) -> str:
    """Deterministic Persian sentence built only from the computed numbers."""
    if intent == "STATUS_COUNT":
        counts = result.get("counts_by_status") or {}
        if not counts:
            return "برای این آزمون هنوز تلاشی ثبت نشده است."
        parts = [f"{STATUS_LABELS[AttemptStatus(k)]}: {_num(v)}" for k, v in counts.items()]
        return f"تعداد تلاش‌ها بر اساس وضعیت — {'، '.join(parts)}."
    if intent == "SCORE_STATS":
        if not result.get("count"):
            return "هنوز تلاش نمره‌داری برای این آزمون ثبت نشده است."
        return (
            f"از {_num(result['count'])} تلاش نمره‌دار، میانگین نمره {_num(result['mean'])}، "
            f"کمترین {_num(result['min'])} و بیشترین {_num(result['max'])} است."
        )
    if intent == "MOST_EVENTS":
        rows = result.get("attempts") or []
        if not rows:
            return "برای این آزمون رخدادی ثبت نشده است."
        top = rows[0]
        return (
            f"بیشترین رخداد مربوط به تلاش {top['attempt_id']} با {_num(top['event_count'])} رخداد است "
            f"({len(rows)} تلاش در فهرست)."
        )
    if intent == "INCOMPLETE_RECORDINGS":
        rows = result.get("attempts") or []
        if not rows:
            return "برای این آزمون ضبط ناقصی ثبت نشده است."
        attempts = len({r["attempt_id"] for r in rows})
        return f"{attempts} تلاش ضبط ناقص دارند ({len(rows)} قطعه‌ی ضبط ناقص)."
    raise ValueError(f"unknown intent: {intent}")


REPORT_SYSTEM_PROMPT = (
    "تو فقط یک جمله‌ی کوتاه فارسی برای منابع انسانی می‌سازی.\n"
    "- فقط از اعداد و شناسه‌های داخل نتیجه‌ی داده‌شده استفاده کن.\n"
    "- عدد جدید نساز، حساب تازه نکن و چیزی حدس نزن.\n"
    "- درباره‌ی داوطلبان قضاوت نکن."
)


async def _compute(db: AsyncSession, exam_id: UUID, intent: str) -> dict[str, Any]:
    if intent == "STATUS_COUNT":
        result = await db.execute(
            select(Attempt.status, func.count(Attempt.id))
            .where(Attempt.exam_id == exam_id)
            .group_by(Attempt.status)
        )
        return {"counts_by_status": {status.value: count for status, count in result.all()}}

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
        return {
            "count": len(scores),
            "mean": round(mean(scores), 2) if scores else None,
            "min": min(scores) if scores else None,
            "max": max(scores) if scores else None,
        }

    if intent == "MOST_EVENTS":
        result = await db.execute(
            select(Event.attempt_id, func.count(Event.id).label("event_count"))
            .join(Attempt, Attempt.id == Event.attempt_id)
            .where(Attempt.exam_id == exam_id)
            .group_by(Event.attempt_id)
            .order_by(func.count(Event.id).desc())
            .limit(10)
        )
        return {"attempts": [{"attempt_id": str(a), "event_count": c} for a, c in result.all()]}

    result = await db.execute(
        select(Recording.attempt_id, Recording.type, Recording.status)
        .join(Attempt, Attempt.id == Recording.attempt_id)
        .where(Attempt.exam_id == exam_id, Recording.status != RecordingStatus.COMPLETE)
        .order_by(Recording.attempt_id)
    )
    return {
        "attempts": [
            {"attempt_id": str(a), "type": t.value, "status": s.value} for a, t, s in result.all()
        ]
    }


def report_answer_is_safe(text: str, result: dict[str, Any]) -> bool:
    """Reject unsupported numeric claims; identifier digits are never treated as report values."""
    lowered = text.lower()
    if any(term in lowered for term in VERDICT_TERMS):
        return False

    allowed_numbers: set[Decimal] = set()
    identifiers: set[str] = set()

    def collect(value: Any, key: str | None = None) -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, (int, float)):
            try:
                allowed_numbers.add(Decimal(str(value)))
            except InvalidOperation:
                pass
            return
        if isinstance(value, dict):
            for child_key, child in value.items():
                collect(child, str(child_key))
            return
        if isinstance(value, (list, tuple)):
            for child in value:
                collect(child)
            return
        if isinstance(value, str) and (key == "id" or (key and key.endswith("_id"))):
            identifiers.add(value)

    collect(result)

    # An identifier is exempt only when the answer explicitly labels it as an ID.
    # Masking every occurrence would let a bare ID such as "123" authorize a    # fabricated count in a sentence like "123 attempts were recorded".
    normalized_text = text.translate(str.maketrans(
        "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789."
    ))
    for identifier in sorted(identifiers, key=len, reverse=True):
        pattern = rf"(?i)(شناسه(?:‌[یٔ])?|id)\s*[:：#]?\s*{re.escape(identifier)}(?![A-Za-z0-9])"
        normalized_text = re.sub(pattern, r"\1 ", normalized_text)

    output_numbers = re.findall(r"\d+(?:[.,]\d+)?", normalized_text)
    for raw_number in output_numbers:
        try:
            if Decimal(raw_number.replace(",", ".")) not in allowed_numbers:
                return False
        except InvalidOperation:
            return False
    return True


async def answer_report(intent: str, result: dict[str, Any]) -> tuple[str, str]:
    """(answer, answer_source). Unsafe/error model output uses the deterministic template."""
    if getattr(get_settings(), "AI_ENGINE", "rules") == "provider" and provider_configured():
        user = f"نوع گزارش: {intent}\nنتیجه (JSON):\n" + json.dumps(result, ensure_ascii=False)
        try:
            answer = await _chat(REPORT_SYSTEM_PROMPT, user)
            if report_answer_is_safe(answer, result):
                return answer, "model"
        except Exception:
            pass
    return template_answer(intent, result), "template"


async def query_report(db: AsyncSession, exam_id: UUID, question: str) -> dict[str, Any]:
    intent = classify_intent(question)
    if not intent:
        # Criterion 17: no numbers outside the four supported reports
        return {
            "supported": False,
            "intent": None,
            "answer": None,
            "answer_source": None,
            "result": None,
            "reason": UNSUPPORTED_REASON,
        }
    result = await _compute(db, exam_id, intent)
    answer, source = await answer_report(intent, result)
    return {"supported": True, "intent": intent, "result": result, "answer": answer, "answer_source": source}
