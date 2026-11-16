# Okala Exam MVP Backend

این نسخه، اسکلت اولیه را به یک Backend قابل اجرا برای MVP نزدیک کرده است.

## Stack
- FastAPI
- PostgreSQL + asyncpg
- SQLAlchemy 2.x
- Pydantic 2.x
- OpenPyXL برای Excel

## اجرا

```bash
python -m venv .venv
# Windows
.venv\\Scripts\\activate
# Linux/macOS
# source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env   # Windows
# cp .env.example .env   # Linux/macOS
uvicorn app.main:app --reload
```

در اولین startup، جدول‌ها ساخته می‌شوند و کاربر HR اولیه از `.env` ایجاد می‌شود.

### PostgreSQL

```bash
docker compose up -d
```

سپس API را اجرا کنید.

### داده دمو

بعد از یک بار اجرای API:

```bash
python scripts/seed_demo.py
```

اسکریپت یک آزمون ۵ سوالی، یک candidate و یک لینک واقعی تولید می‌کند و لینک را در خروجی چاپ می‌کند.

## Auth

- HR با HttpOnly signed cookie احراز هویت می‌شود.
- Candidate بعد از identity verification یک HttpOnly signed cookie برای attempt دریافت می‌کند.
- Candidate token در DB فقط به شکل SHA-256 hash ذخیره می‌شود.

## Backend ownership

Backend مرجع authoritative برای این موارد است:

- exam state
- attempt state
- deadline
- answer persistence
- question order
- scoring
- HR access control
- event persistence
- recording metadata

Browser countdown و JavaScript امتیاز مرجع نیستند.

## Recording

MVP برای demo یک local storage adapter دارد:

1. `POST /candidate/attempts/{attempt_id}/recordings/start`
2. فایل با URL برگشتی upload می‌شود.
3. `POST /candidate/recordings/{recording_id}/complete`

فایل‌ها در `RECORDINGS_DIR` ذخیره می‌شوند. در deployment واقعی می‌توان همین interface را به object storage و signed URL متصل کرد.

## AI

- Event summary فقط در صورت تنظیم `AI_BASE_URL` و `AI_API_KEY` به یک provider سازگار با OpenAI Chat Completions متصل می‌شود.
- بدون provider، هسته محصول همچنان کار می‌کند و endpoint صریحاً `available=false` برمی‌گرداند.
- Report query فقط چهار دسته مجاز را پاسخ می‌دهد: status counts، score stats، most events، incomplete recordings.

## تست و محدودیت محیط فعلی

```bash
pytest -q
python -m compileall -q app tests
```

در محیط توسعه فعلی اتصال واقعی PostgreSQL قابل اجرا نیست چون Docker/PostgreSQL در دسترس نیست؛ بنابراین smoke testهای pure-Python و import/compile اجرا شده‌اند. روی محیط تیم، پس از `pip install -r requirements.txt` و بالا آمدن PostgreSQL باید integration testها اجرا شوند.

## Security notes

- Candidate API هیچ correct option، answer key یا question score را در schema عمومی برنمی‌گرداند.
- Event metadata فیلدهای حساس مثل answer/question/token/video را ذخیره نمی‌کند.
- Recording URL قابل حدس نیست و فایل‌ها public listing ندارند.
- HR endpointها بدون session قابل دسترسی نیستند.
- HR تصمیم فقط برای `SUBMITTED`، `TIMED_OUT` و `INTERRUPTED` ثبت می‌شود.
