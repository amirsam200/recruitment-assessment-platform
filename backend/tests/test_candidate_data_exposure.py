
from datetime import datetime, timezone
from uuid import uuid4

from app.enums import AttemptStatus
from app.api.routes.candidate import identity_matches_registered_contacts
from app.schemas import IdentityVerifyRequest
from app.schemas import (
    AttemptDetailOut,
    AttemptOut,
    AttemptStateOut,
    CandidateAttemptOut,
)


def make_attempt_data():
    now = datetime.now(timezone.utc)

    return {
        "id": uuid4(),
        "exam_id": uuid4(),
        "candidate_id": uuid4(),
        "status": AttemptStatus.SUBMITTED,
        "started_at": now,
        "deadline_at": now,
        "finished_at": now,
        "current_question_index": 3,
        "score": 85,
        "max_score": 100,
        "recording_status": "COMPLETED",
    }


def test_identity_requires_all_registered_contact_fields():
    candidate = type("Candidate", (), {"email": "person@example.com", "phone": "+989121234567"})()

    assert identity_matches_registered_contacts(
        candidate,
        IdentityVerifyRequest(email="person@example.com", phone="+989121234567"),
    )
    assert not identity_matches_registered_contacts(
        candidate,
        IdentityVerifyRequest(email="person@example.com"),
    )
    assert not identity_matches_registered_contacts(
        candidate,
        IdentityVerifyRequest(email="person@example.com", phone="+989121234568"),
    )


def test_identity_accepts_the_only_contact_registered_by_hr():
    candidate = type("Candidate", (), {"email": None, "phone": "09121234567"})()
    assert identity_matches_registered_contacts(
        candidate,
        IdentityVerifyRequest(phone="09121234567"),
    )


def test_candidate_attempt_response_excludes_sensitive_fields():
    attempt_data = make_attempt_data()

    candidate_attempt = CandidateAttemptOut.model_validate(attempt_data)
    response = candidate_attempt.model_dump()

    assert "score" not in response
    assert "max_score" not in response
    assert "recording_status" not in response


def test_hr_attempt_response_keeps_sensitive_fields():
    attempt_data = make_attempt_data()

    hr_attempt = AttemptOut.model_validate(attempt_data)
    response = hr_attempt.model_dump()

    assert response["score"] == 85
    assert response["max_score"] == 100
    assert response["recording_status"] == "COMPLETED"


def test_attempt_state_uses_candidate_attempt_schema():
    attempt_data = make_attempt_data()

    state = AttemptStateOut(
        attempt=attempt_data,
        current_question=None,
        answers=[],
        total_questions=3,
    )

    response = state.model_dump()

    assert isinstance(state.attempt, CandidateAttemptOut)
    assert "score" not in response["attempt"]
    assert "max_score" not in response["attempt"]
    assert "recording_status" not in response["attempt"]


def test_hr_attempt_detail_keeps_hr_attempt_schema():
    attempt_data = make_attempt_data()

    detail = AttemptDetailOut(
        attempt=attempt_data,
        candidate={
            "id": uuid4(),
            "first_name": "Test",
            "last_name": "Candidate",
            "email": None,
            "phone": None,
        },
        events=[],
        recordings=[],
        decision=None,
        answers=[],
    )

    response = detail.model_dump()

    assert isinstance(detail.attempt, AttemptOut)
    assert response["attempt"]["score"] == 85
    assert response["attempt"]["max_score"] == 100
    assert response["attempt"]["recording_status"] == "COMPLETED"
