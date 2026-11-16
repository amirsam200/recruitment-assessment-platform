from app.models import Recording


def test_recording_has_segment_number_and_composite_uniqueness():
    table = Recording.__table__
    assert "segment_no" in table.c
    names = {constraint.name for constraint in table.constraints if constraint.name}
    assert "uq_recording_attempt_type_segment" in names
