from __future__ import annotations

import json
from typing import Any

from ..enums import EventType
from ..errors import api_error

FORBIDDEN_METADATA_TERMS = {
    "question_text", "question", "answer", "correct", "answer_key", "token", "video", "image", "link_token"
}


def sanitize_event_metadata(metadata: dict[str, Any] | None) -> dict[str, Any] | None:
    if metadata is None:
        return None
    if len(json.dumps(metadata, ensure_ascii=False, default=str)) > 2048:
        raise api_error("EVENT_METADATA_TOO_LARGE", "Event metadata is too large.")
    cleaned: dict[str, Any] = {}
    for key, value in metadata.items():
        normalized = str(key).lower().replace("-", "_")
        # This is a scalar quality label, not image/frame content.
        if normalized != "image_quality" and any(term in normalized for term in FORBIDDEN_METADATA_TERMS):
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            cleaned[str(key)[:80]] = value
    return cleaned or None


def is_recording_interruption(event_type: EventType) -> bool:
    return event_type in {EventType.CAMERA_INTERRUPTED, EventType.SCREEN_INTERRUPTED}
