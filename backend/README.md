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
.venv\Scripts\activate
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

### Database migrations

فایل‌های Migration در پوشه `migrations/` قرار دارند.

برای دیتابیس‌های موجود، Migrationها را پس از بالا آمدن PostgreSQL و پیش از اجرای نسخه جدید API اجرا کنید.

**Windows PowerShell**

از پوشه `backend` پروژه اجرا کنید:

```powershell
Get-Content .\migrations\001_add_option_image_url.sql | docker exec -i okala-postgres psql -U okala -d okala_exam
```

**Linux/macOS**

از پوشه `backend` پروژه اجرا کنید:

```bash
docker exec -i okala-postgres psql -U okala -d okala_exam < migrations/001_add_option_image_url.sql
```

این Migration ستون nullable به نام `image_url` را به جدول `options` اضافه می‌کند. اجرای مجدد آن نیز بی‌خطر است.

در دیتابیس‌های تازه، ستون موردنیاز به‌صورت خودکار از طریق مدل‌های فعلی SQLAlchemy هنگام ساخت جدول ایجاد می‌شود.

## داده دمو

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

## Image upload

- HR می‌تواند برای سؤال‌ها و گزینه‌های پاسخ تصویر آپلود کند.
- endpoint آپلود تصویر: `POST /api/v1/hr/images`
- آپلود از طریق `multipart/form-data` با فیلد `file` انجام می‌شود.
- فرمت‌های مجاز: JPEG، PNG و WebP
- حداکثر حجم فایل: ۵ مگابایت
- تصاویر در مسیر تعریف‌شده توسط `IMAGE_UPLOAD_DIR` ذخیره می‌شوند.
- آدرس نسبی تصویر در فیلد `image_url` ذخیره می‌شود.
- تصاویر از مسیر `/uploads/{filename}` برای نمایش در رابط کاربری کاندیدا ارائه می‌شوند.
- endpoint آپلود نیازمند احراز هویت HR است.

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

برای نصب وابستگی‌های توسعه و اجرای تست‌ها:

```bash
pip install -r requirements-dev.txt
```

سپس:

```bash
pytest -q
python -m compileall -q app tests
```

در محیط توسعه فعلی اتصال واقعی PostgreSQL قابل اجرا نیست چون Docker/PostgreSQL در دسترس نیست؛ بنابراین smoke testهای pure-Python و import/compile اجرا شده‌اند. روی محیط تیم، پس از `pip install -r requirements.txt` و بالا آمدن PostgreSQL باید integration testها اجرا شوند.

## Production security configuration

Set `ALLOWED_ORIGINS` to a comma-separated list of exact frontend origins (scheme and host, no paths). State-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) require a matching `Origin` or `Referer`; configure the deployed frontend origin before enabling the API. HR login is throttled after 5 failed attempts per IP/username pair and 30 failed attempts per IP within 15 minutes. The current throttle is process-local; multi-worker or multi-instance deployments should move this counter to a shared store such as Redis before public exposure.


Before deploying, set `APP_ENV=production` and provide:
- A unique `SECRET_KEY` with at least 32 characters.
- A unique `ADMIN_PASSWORD` with at least 16 characters.
- A production `DATABASE_URL` that does not use the development credentials.

The API refuses to start in production when the known development secret, default admin password, or default database URL is still configured. HR and candidate session cookies are marked `Secure` automatically when `APP_ENV=production`; use HTTPS in production. Changing `ADMIN_PASSWORD` after the initial HR user has already been created does not reset that existing user's password, so rotate existing credentials separately.

## Security notes

- Candidate API هیچ correct option، answer key یا question score را در schema عمومی برنمی‌گرداند.
- Event metadata فیلدهای حساس مثل answer/question/token/video را ذخیره نمی‌کند.
- Recording URL قابل حدس نیست و فایل‌ها public listing ندارند.
- HR endpointها بدون session قابل دسترسی نیست.
- HR تصمیم فقط برای `SUBMITTED`، `TIMED_OUT` و `INTERRUPTED` ثبت می‌شود.