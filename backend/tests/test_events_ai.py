from app.services.ai import classify_intent
from app.services.events import sanitize_event_metadata


def test_supported_ai_intents():
    assert classify_intent("تعداد وضعیت آزمون‌ها چقدر است؟") == "STATUS_COUNT"
    assert classify_intent("میانگین نمره چقدر است؟") == "SCORE_STATS"
    assert classify_intent("کدام تلاش بیشترین رویداد را دارد؟") == "MOST_EVENTS"
    assert classify_intent("کدام تلاش بیشترین رخداد نظارتی را داشته است؟") == "MOST_EVENTS"
    assert classify_intent("کدام تلاش بیشترین تعداد رخداد را دارد؟") == "MOST_EVENTS"
    assert classify_intent("کدام ضبط‌ها ناقص هستند؟") == "INCOMPLETE_RECORDINGS"
    assert classify_intent("برایم یک تحلیل آزاد از شخصیت داوطلب بده") is None


def test_event_metadata_does_not_store_forbidden_fields():
    data = sanitize_event_metadata({"source": "browser", "answer": "secret", "question_text": "hidden", "count": 2})
    assert data == {"source": "browser", "count": 2}
