import pytest

from app.enums import EventType
from app.schemas import EventCreate
from app.services.events import sanitize_event_metadata


@pytest.mark.parametrize(
    "event_type",
    [EventType.PERSON_NOT_DETECTED, EventType.PERSON_DETECTED],
)
def test_camera_presence_events_are_valid_api_events(event_type):
    payload = EventCreate(
        type=event_type,
        metadata={
            "analysis_model": "mediapipe-efficientdet-lite0-person",
            "condition": "DARK_OR_OBSCURED",
            "brightness_mean": 12,
            "person_confidence": None,
            "detections": 0,
        },
    )

    assert payload.type is event_type
    assert payload.metadata["condition"] == "DARK_OR_OBSCURED"


def test_camera_presence_metadata_is_safe_and_does_not_contain_frame_data():
    metadata = sanitize_event_metadata(
        {
            "analysis_model": "mediapipe-efficientdet-lite0-person",
            "condition": "DARK_OR_OBSCURED",
            "brightness_mean": 12,
            "person_confidence": None,
            "detections": 0,
            "image_frame": "must-not-be-stored",
            "image_quality": "LOW_VISUAL_INFORMATION",
        }
    )

    assert metadata == {
        "analysis_model": "mediapipe-efficientdet-lite0-person",
        "condition": "DARK_OR_OBSCURED",
        "brightness_mean": 12,
        "person_confidence": None,
        "detections": 0,
        "image_quality": "LOW_VISUAL_INFORMATION",
    }
