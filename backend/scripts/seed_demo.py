import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.config import get_settings
from app.db import get_sessionmaker
from app.enums import ExamStatus
from app.models import Candidate, CandidateProfile, CandidateLink, Exam, HRUser, Option, Question
from app.security import generate_token, hash_token


async def main():
    settings = get_settings()
    async with get_sessionmaker()() as db:
        admin = await db.scalar(select(HRUser).where(HRUser.username == settings.ADMIN_USERNAME))
        if not admin:
            raise RuntimeError("Run the API once first so the demo admin user is seeded.")

        existing = await db.scalar(select(Exam).where(Exam.title == "Okala Demo Exam"))
        if existing:
            print("Demo exam already exists:", existing.id)
            return

        now = datetime.now(timezone.utc)
        exam = Exam(
            title="Okala Demo Exam",
            duration_minutes=25,
            link_start_at=now - timedelta(hours=1),
            link_end_at=now + timedelta(days=14),  # long enough to seed a few days before Demo Day
            status=ExamStatus.CREATED,
            created_by=admin.id,
        )
        db.add(exam)
        await db.flush()

        questions = [
            ("کدام گزینه برای تحلیل عملکرد کسب‌وکار مناسب‌تر است؟", ["KPI", "تصادف", "حدس", "رنگ لوگو"], 0),
            ("کدام مورد نمونه‌ای از داده ساختاریافته است؟", ["جدول فروش", "ویدئو", "صوت خام", "عکس"], 0),
            ("هدف اصلی داشبورد مدیریتی چیست؟", ["تصمیم‌گیری سریع‌تر", "افزایش حجم فایل", "حذف داده", "کاهش خوانایی"], 0),
            ("کدام مورد یک ریسک عملیاتی است؟", ["قطعی سرویس", "نام برند", "رنگ سایت", "عنوان شغلی"], 0),
            ("در یک آزمایش A/B چه چیزی مقایسه می‌شود؟", ["دو نسخه از یک تجربه", "دو دیتابیس تصادفی", "دو رمز عبور", "دو فایل PDF"], 0),
        ]
        for text, options, correct_idx in questions:
            q = Question(exam_id=exam.id, text=text, score=2)
            db.add(q)
            await db.flush()
            created = []
            for i, option_text in enumerate(options, start=1):
                option = Option(question_id=q.id, text=option_text, display_order=i)
                db.add(option)
                created.append(option)
            await db.flush()
            q.correct_option_id = created[correct_idx].id

        profile = CandidateProfile(
            organization_id=admin.organization_id,
            created_by=admin.id,
            first_name="Demo",
            last_name="Candidate",
            email="demo.candidate@example.com",
            phone="09120000000",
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
        exam.status = ExamStatus.PUBLISHED
        await db.flush()

        raw = generate_token()
        db.add(CandidateLink(exam_id=exam.id, candidate_id=candidate.id, token_hash=hash_token(raw)))
        await db.commit()
        print("Demo exam:", exam.id)
        print("Candidate email: demo.candidate@example.com")
        print("Candidate link:", f"{settings.CANDIDATE_BASE_URL.rstrip('/')}/{raw}")
        print("Link valid until (UTC):", exam.link_end_at.isoformat(timespec="minutes"))


if __name__ == "__main__":
    asyncio.run(main())
