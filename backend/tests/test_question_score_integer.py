"""FR-02: a question score must be a positive integer in every write schema."""
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas import (
    QuestionBankItemCreate,
    QuestionBankItemUpdate,
    QuestionCreate,
    QuestionSuggestionAccept,
    QuestionUpdate,
)

OPTIONS = [{"text": "A", "display_order": 1}, {"text": "B", "display_order": 2}]


def build(schema, score):
    if schema in (QuestionCreate, QuestionBankItemCreate):
        return schema(text="Question", score=score, options=OPTIONS, correct_option_index=0)
    return schema(score=score)


SCHEMAS = [QuestionCreate, QuestionUpdate, QuestionBankItemCreate, QuestionBankItemUpdate, QuestionSuggestionAccept]


@pytest.mark.parametrize("schema", SCHEMAS)
@pytest.mark.parametrize("score", [1, 3, "2", "4.0", Decimal("5.00")])
def test_whole_positive_scores_are_accepted(schema, score):
    assert build(schema, score).score == Decimal(str(score))


@pytest.mark.parametrize("schema", SCHEMAS)
@pytest.mark.parametrize("score", [0, -1, 0.5, "2.5", "1.01", Decimal("0.25")])
def test_fractional_zero_or_negative_scores_are_rejected(schema, score):
    with pytest.raises(ValidationError):
        build(schema, score)


@pytest.mark.parametrize("schema", [QuestionUpdate, QuestionBankItemUpdate])
def test_updates_may_omit_the_score(schema):
    assert schema(text="Edited").score is None
