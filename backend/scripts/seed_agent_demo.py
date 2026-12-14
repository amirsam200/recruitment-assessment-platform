"""Spec 08 §6: demo data for the HR investigator agent. Local database only.

    python scripts/seed_agent_demo.py           # create "Agent Demo" if it does not exist
    python scripts/seed_agent_demo.py --reset   # delete it (and its attempts) and create it again

Names are obviously fictional samples. No video files are created: the attempts carry a
recording status, but no recording segments.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import get_sessionmaker  # noqa: E402
from app.enums import AttemptStatus, EventType, ExamStatus, HRDecisionValue, RecordingStatus  # noqa: E402
from app.models import (  # noqa: E402
    Answer, Attempt, AttemptQuestion, Candidate, CandidateProfile, CandidateLink, Event, Exam, HRDecision, HRUser, Option, Question,
)
from app.security import generate_token, hash_token  # noqa: E402

EXAM_TITLE = "Agent Demo"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# Unequal scores so 70% exists (3+3+1) and the scenario 1 replan can show.
QUESTIONS = [
    ("سؤال نمونه ۱ (Agent Demo)", 3),
    ("سؤال نمونه ۲ (Agent Demo)", 3),
    ("سؤال نمونه ۳ (Agent Demo)", 2),
    ("سؤال نمونه ۴ (Agent Demo)", 1),
    ("سؤال نمونه ۵ (Agent Demo)", 1),
]
# Which questions (by index) are answered correctly for each score.
CORRECT_BY_PCT = {100: {0, 1, 2, 3, 4}, 90: {0, 1, 2, 3}, 80: {0, 1, 2}, 70: {0, 1, 3}, 60: {0, 1},
                  50: {0, 2}, 40: {0, 3}, 30: {0}}

C, I = RecordingStatus.COMPLETE, RecordingStatus.INCOMPLETE
S, T, X = AttemptStatus.SUBMITTED, AttemptStatus.TIMED_OUT, AttemptStatus.INTERRUPTED
# (first name, last name, status, pct, recording, events [(type, minute, duration_ms)], decision)
ATTEMPTS = [
    ("نمونه", "الف", S, 100, C, [], HRDecisionValue.ACCEPT),
    ("نمونه", "ب", S, 90, C, [(EventType.TAB_HIDDEN, m, None) for m in (2, 4, 6, 9, 12)]
     + [(EventType.TAB_VISIBLE, m + 1, None) for m in (2, 4, 6, 9, 12)], None),
    ("نمونه", "پ", S, 80, C, [(EventType.TAB_HIDDEN, 5, None), (EventType.TAB_VISIBLE, 6, None),
                              (EventType.TAB_HIDDEN, 11, None), (EventType.TAB_VISIBLE, 12, None)], None),
    ("نمونه", "ت", S, 70, I, [(EventType.CAMERA_INTERRUPTED, 7, None), (EventType.RECORDING_RESUMED, 7, 6000)], None),
    ("نمونه", "ث", S, 70, I, [(EventType.SCREEN_INTERRUPTED, 10, None), (EventType.RECORDING_RESUMED, 10, 9000)],
     None),
    ("نمونه", "ج", X, 40, I, [(EventType.CAMERA_INTERRUPTED, 8, None)], None),
    ("نمونه", "چ", S, 50, C, [(EventType.TAB_HIDDEN, m, None) for m in (1, 3, 5, 7, 9, 11, 13)]
     + [(EventType.COPY, 4, None), (EventType.COPY, 8, None)], None),
    ("نمونه", "ح", T, 60, C, [(EventType.IDLE_STARTED, 15, None), (EventType.IDLE_ENDED, 18, None)], None),
    ("نمونه", "خ", S, 90, C, [], HRDecisionValue.NEEDS_REVIEW),
    ("نمونه", "د", S, 30, C, [], None),
]


def require_local_database() -> None:
    host = make_url(get_settings().DATABASE_URL).host
    if host not in LOCAL_HOSTS:
        raise SystemExit(f"Refusing to seed: DATABASE_URL host is not local ({host!r}).")


async def delete_demo(db, exam: Exam) -> None:
    # PostgreSQL foreign keys cascade attempt-owned rows, including decisions,
    # answers, events, recordings and attempt-question snapshots.
    await db.execute(delete(Attempt).where(Attempt.exam_id == exam.id))
    await db.execute(delete(Exam).where(Exam.id == exam.id))
    await db.flush()


async def main(reset: bool) -> None:
    require_local_database()
    settings = get_settings()
    async with get_sessionmaker()() as db:
        admin = await db.scalar(select(HRUser).where(HRUser.username == settings.ADMIN_USERNAME))
        if not admin:
            raise SystemExit("Run the API once first so the HR admin user is seeded.")
        existing = await db.scalar(select(Exam).where(Exam.title == EXAM_TITLE))
        if existing and not reset:
            print(f"{EXAM_TITLE} already exists: {existing.id} (use --reset to recreate)")
            return
        if existing:
            await delete_demo(db, existing)
            print(f"deleted previous {EXAM_TITLE}: {existing.id}")

        now = datetime.now(timezone.utc)
        exam = Exam(title=EXAM_TITLE, duration_minutes=25, status=ExamStatus.PUBLISHED, created_by=admin.id,
                    link_start_at=now - timedelta(days=2), link_end_at=now + timedelta(days=14))
        db.add(exam)
        await db.flush()

        questions: list[tuple[Question, Option, Option]] = []
        for text, score in QUESTIONS:
            q = Question(exam_id=exam.id, text=text, score=Decimal(score))
            db.add(q)
            await db.flush()
            right = Option(question_id=q.id, text="گزینه درست نمونه", display_order=1)
            wrong = Option(question_id=q.id, text="گزینه نادرست نمونه", display_order=2)
            db.add_all([right, wrong])
            await db.flush()
            q.correct_option_id = right.id
            questions.append((q, right, wrong))
        max_score = sum((Decimal(s) for _, s in QUESTIONS), Decimal(0))

        for n, (first, last, status, pct, recording, events, decision) in enumerate(ATTEMPTS):
            profile = CandidateProfile(
                organization_id=admin.organization_id,
                created_by=admin.id,
                first_name=first,
                last_name=last,
                email=f"agent.demo.{n + 1}@example.com",
            )
            db.add(profile)
            await db.flush()
            candidate = Candidate(
                exam_id=exam.id,
                profile_id=profile.id,
                first_name=profile.first_name,
                last_name=profile.last_name,
                email=profile.email,
                phone=profile.phone,
            )
            db.add(candidate)
            await db.flush()
            link = CandidateLink(exam_id=exam.id, candidate_id=candidate.id, token_hash=hash_token(generate_token()))
            db.add(link)
            await db.flush()

            started = now - timedelta(hours=30 - n * 2)
            correct = CORRECT_BY_PCT[pct]
            score = sum((Decimal(QUESTIONS[i][1]) for i in correct), Decimal(0))
            finished = started + timedelta(minutes=25 if status == T else 18)
            paused = None
            if status == X:
                paused = started + timedelta(minutes=8)
                finished = paused + timedelta(seconds=120)
            attempt = Attempt(
                exam_id=exam.id, candidate_id=candidate.id, link_id=link.id, status=status,
                started_at=started, deadline_at=started + timedelta(minutes=25), finished_at=finished,
                paused_at=paused, current_question_index=len(QUESTIONS), score=score, max_score=max_score,
                recording_status=recording, consent_accepted=True, consent_version=settings.CONSENT_VERSION,
                consent_accepted_at=started,
            )
            db.add(attempt)
            await db.flush()
            for pos, (q, right, wrong) in enumerate(questions):
                db.add(AttemptQuestion(attempt_id=attempt.id, question_id=q.id, position=pos))
                db.add(Answer(attempt_id=attempt.id, question_id=q.id,
                              option_id=(right if pos in correct else wrong).id,
                              answered_at=started + timedelta(minutes=2 + pos * 3)))
            for kind, minute, duration in events:
                db.add(Event(attempt_id=attempt.id, type=kind, duration_ms=duration,
                             started_at=started + timedelta(minutes=minute, seconds=30)))
            if decision:
                db.add(HRDecision(attempt_id=attempt.id, decision=decision, decided_by=admin.id,
                                  decided_at=finished + timedelta(hours=1)))
        await db.commit()
        print(f"{EXAM_TITLE}: {exam.id} ({len(ATTEMPTS)} attempts)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="delete and recreate the Agent Demo exam")
    asyncio.run(main(parser.parse_args().reset))
