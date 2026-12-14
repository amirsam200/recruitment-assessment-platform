from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas import (
    QuestionBankItemCreate,
    QuestionBankItemUpdate,
    QuestionCategoryCreate,
)


def valid_payload():
    return {
        "text": "هزینه فرصت چیست؟",
        "score": "2",
        "options": [
            {"text": "ارزش بهترین گزینه از دست‌رفته", "display_order": 1},
            {"text": "هزینه ثابت", "display_order": 2},
            {"text": "هزینه متغیر", "display_order": 3},
        ],
        "correct_option_index": 0,
        "difficulty": "MEDIUM",
        "question_type": "SINGLE_CHOICE",
    }


def test_question_bank_item_schema_accepts_single_choice_question():
    item = QuestionBankItemCreate(**valid_payload())
    assert item.score == Decimal("2")
    assert len(item.options) == 3
    assert item.correct_option_index == 0


def test_question_bank_item_rejects_correct_option_outside_options():
    payload = valid_payload()
    payload["correct_option_index"] = 3
    with pytest.raises(ValidationError):
        QuestionBankItemCreate(**payload)


def test_question_bank_item_rejects_duplicate_option_orders():
    payload = valid_payload()
    payload["options"][1]["display_order"] = 1
    with pytest.raises(ValidationError):
        QuestionBankItemCreate(**payload)


def test_question_bank_update_requires_correct_index_when_replacing_options():
    with pytest.raises(ValidationError):
        QuestionBankItemUpdate(options=[{"text": "A", "display_order": 1}, {"text": "B", "display_order": 2}])


def test_question_category_rejects_blank_names_and_accepts_parent():
    with pytest.raises(ValidationError):
        QuestionCategoryCreate(name="   ", slug="general")
    parent_id = uuid4()
    category = QuestionCategoryCreate(name="  هوش منطقی  ", slug="logic", parent_id=parent_id)
    assert category.name == "هوش منطقی"
    assert category.parent_id == parent_id



def test_question_bank_rejects_blank_option_text():
    payload = valid_payload()
    payload["options"][0]["text"] = "   "
    with pytest.raises(ValidationError):
        QuestionBankItemCreate(**payload)
