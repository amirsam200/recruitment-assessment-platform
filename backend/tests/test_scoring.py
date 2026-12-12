"""Section 12 item 5 (score): calculate_score against a fake session, no database."""
import asyncio
from decimal import Decimal
from uuid import uuid4

from app.models import Answer, Attempt, AttemptQuestion, Question
from app.services.core import calculate_score


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows

    def scalars(self):
        return self


class _FakeDb:
    """Returns canned results in the order calculate_score runs its two queries."""

    def __init__(self, question_rows, answers):
        self._results = [_Result(question_rows), _Result(answers)]

    async def execute(self, statement):
        return self._results.pop(0)


def question(score: str) -> Question:
    return Question(id=uuid4(), score=Decimal(score), correct_option_id=uuid4())


def score_of(questions, answers):
    attempt = Attempt(id=uuid4())
    rows = [(AttemptQuestion(question_id=q.id, position=i), q) for i, q in enumerate(questions)]
    return asyncio.run(calculate_score(_FakeDb(rows, answers), attempt))


def answer(q: Question, correct: bool) -> Answer:
    return Answer(question_id=q.id, option_id=q.correct_option_id if correct else uuid4())


def test_score_counts_only_correct_answers_with_their_weight():
    q1, q2, q3, q4, q5 = question("1"), question("2"), question("3"), question("1.5"), question("2.5")
    # q1, q2, q4 correct; q3 wrong; q5 unanswered
    answers = [answer(q1, True), answer(q2, True), answer(q3, False), answer(q4, True)]

    assert score_of([q1, q2, q3, q4, q5], answers) == (Decimal("4.5"), Decimal("10"))


def test_no_answers_scores_zero_but_keeps_max_score():
    qs = [question("2"), question("3")]
    assert score_of(qs, []) == (Decimal("0"), Decimal("5"))


def test_all_correct_scores_max():
    qs = [question("1"), question("4")]
    assert score_of(qs, [answer(q, True) for q in qs]) == (Decimal("5"), Decimal("5"))


def test_answer_to_a_question_outside_the_attempt_is_ignored():
    q1, other = question("2"), question("7")
    assert score_of([q1], [answer(q1, True), answer(other, True)]) == (Decimal("2"), Decimal("2"))
