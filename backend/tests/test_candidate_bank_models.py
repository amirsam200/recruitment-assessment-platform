from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models import Candidate, CandidateProfile
from app.schemas import CandidateProfileCreate, CandidateProfileUpdate


def test_candidate_profile_is_organization_scoped_and_has_contact_indexes():
    table = CandidateProfile.__table__
    assert "organization_id" in table.c
    assert "is_active" in table.c
    index_names = {index.name for index in table.indexes}
    assert "ix_candidate_profiles_org_active" in index_names
    assert "ix_candidate_profiles_org_email" in index_names
    assert "ix_candidate_profiles_org_phone" in index_names


def test_exam_candidate_membership_keeps_profile_and_exam_snapshot():
    table = Candidate.__table__
    assert table.c.profile_id.nullable is False
    assert table.c.first_name.nullable is False
    constraints = {constraint.name for constraint in table.constraints if constraint.name}
    assert "uq_candidate_exam_profile" in constraints
    assert "fk_candidates_profile" in constraints


def test_candidate_profile_requires_at_least_one_contact_method():
    with pytest.raises(ValidationError):
        CandidateProfileCreate(first_name="Test", last_name="Person")
    payload = CandidateProfileCreate(
        first_name="  Test ",
        last_name=" Person  ",
        email="test@example.com",
    )
    assert payload.first_name == "Test"
    assert payload.last_name == "Person"


def test_candidate_profile_update_requires_a_real_change():
    with pytest.raises(ValidationError):
        CandidateProfileUpdate()
    with pytest.raises(ValidationError):
        CandidateProfileUpdate(first_name="   ")
    payload = CandidateProfileUpdate(is_active=False)
    assert payload.is_active is False


def test_candidate_profile_id_is_a_required_candidate_reference():
    candidate = Candidate.__table__
    foreign_keys = {fk.parent.name: fk.target_fullname for fk in candidate.foreign_keys}
    assert foreign_keys["profile_id"] == "candidate_profiles.id"
