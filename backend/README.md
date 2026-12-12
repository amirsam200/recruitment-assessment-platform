# Okala Exam MVP Backend

این پوشه Backend نسخه MVP سامانه آزمون اُکالا را در بر می‌گیرد. راهنمای عملیاتی و وضعیت فعلی قابلیت‌ها در مستندات زیر آمده است.

## مستندات

- [معماری فعلی](docs/ARCHITECTURE.md)
- [راهنمای HR](docs/HR_GUIDE.md)
- [محدودیت‌ها و ملاحظات استقرار](docs/LIMITATIONS.md)
- [شواهد تست و اعتبارسنجی](docs/TEST_EVIDENCE.md)
- [نتایج Load Test و Smoke](docs/LOAD_TEST_RESULT.md)
- [قرارداد API](docs/API_CONTRACT.md)
- [مدل داده](docs/ERD.md)
- [یادداشت‌های پیاده‌سازی](docs/IMPLEMENTATION_NOTES.md)
- [یادداشت‌های یکپارچه‌سازی](docs/INTEGRATION_NOTES.md)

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
uvicorn app.main:app --reload --port 8000
```

در فایل `.env` حداقل `SECRET_KEY` و `ADMIN_PASSWORD` را تنظیم کنید. API در اولین startup جدول‌های لازم را ایجاد و کاربر HR اولیه را در صورت نیاز آماده می‌کند. ساختار جدول‌های موجود با `create_all` به‌روزرسانی نمی‌شود؛ برای تغییرات schema از Migration استفاده کنید.

### PostgreSQL

```bash
docker compose up -d
```

## Database migrations

Migrationهای SQL به‌ترتیب شماره اجرا می‌شوند. برای دیتابیس موجود، پیش از اجرای نسخه Backend که به آن‌ها وابسته است، Migrationهای اعمال‌نشده را اجرا کنید:

1. `migrations/001_add_option_image_url.sql`
2. `migrations/002_add_candidate_link_encrypted_token.sql`
3. `migrations/003_add_attempt_pause_and_session_fields.sql`

نمونه اجرای یک فایل در Windows PowerShell، از پوشه `backend`:

```powershell
Get-Content .\migrations\003_add_attempt_pause_and_session_fields.sql | docker exec -i okala-postgres psql -v ON_ERROR_STOP=1 -U okala -d okala_exam
```

نام و شماره Migrationها را مجدداً استفاده نکنید. برای schema تازه، ابتدا وضعیت ایجاد جدول‌ها و enumها را با نسخه جاری کد بررسی کنید.

## داده دمو

بعد از یک بار اجرای API:

```bash
python scripts/seed_demo.py
```

اسکریپت داده نمونه برای آزمون و داوطلب ایجاد می‌کند. لینک تولیدشده را مانند اطلاعات محرمانه نگهداری کنید.

## Auth و مرجعیت Backend

- HR و داوطلب با کوکی‌های HttpOnly امضاشده احراز هویت می‌شوند.
- برای لینک داوطلب، hash توکن جهت lookup نگهداری می‌شود و نسخه رمز‌شده نیز برای بازیابی امن لینک در گردش مدیریت لینک وجود دارد.
- Backend مرجع وضعیت آزمون و تلاش، deadline، ثبت پاسخ، ترتیب سؤال، نمره‌دهی، دسترسی HR، رخدادها و متادیتای ضبط است.
- شمارش‌گر مرورگر و امتیاز محاسبه‌شده در JavaScript مرجع تصمیم‌گیری نیستند.

## Image upload

- endpoint: `POST /api/v1/hr/images`
- `multipart/form-data` با فیلد `file`
- JPEG، PNG و WebP معتبر، حداکثر ۵ مگابایت
- ذخیره در مسیر `IMAGE_UPLOAD_DIR` و ارائه از مسیر `/uploads/{filename}`
- فقط HR احرازشده اجازه آپلود دارد.

## Recording

فایل‌های ضبط در MVP روی دیسک محلی و در مسیر `RECORDINGS_DIR` ذخیره می‌شوند. ضبط دوربین و صفحه segmentهای مستقل دارند. وضعیت segment ناقص نباید به‌عنوان COMPLETE گزارش شود. این پیاده‌سازی هنوز جایگزین object storage، پشتیبان‌گیری و سیاست نگهداری Production نیست.

## AI

- خلاصه رخداد به Provider سازگار با OpenAI Chat Completions و تنظیم `AI_BASE_URL` و `AI_API_KEY` وابسته است.
- بدون Provider، خلاصه در دسترس نیست اما جریان اصلی محصول کار می‌کند.
- پرسش گزارشی فقط چهار intent مشخص را پشتیبانی می‌کند: شمارش وضعیت، آمار نمره، بیشترین رخداد و ضبط ناقص.
- AI تصمیم استخدامی یا تشخیص تقلب انجام نمی‌دهد.

## تست

برای نصب وابستگی‌های توسعه و اجرای تست‌ها:

```bash
pip install -r requirements-dev.txt
pytest -q
python -m compileall -q app tests
```

برای اجرای اسکریپت بار و smoke از پوشه `backend`:

```bash
python scripts/load_test.py
python scripts/load_test.py --smoke
```

برای سناریوی طولانی توقف ۱۲۰ ثانیه‌ای:

```bash
python scripts/load_test.py --smoke --long
```

نتایج معتبر اجراها و دامنه هر تست در [TEST_EVIDENCE.md](docs/TEST_EVIDENCE.md) ثبت می‌شوند.

## Production security configuration

در Production:
- `APP_ENV=production`
- `SECRET_KEY` یکتا و حداقل ۳۲ کاراکتر
- `ADMIN_PASSWORD` یکتا و حداقل ۱۶ کاراکتر
- `DATABASE_URL` با اعتبارنامه غیرتوسعه‌ای
- `ALLOWED_ORIGINS` شامل Originهای HTTPS دقیق فرانت‌اند
- HTTPS برای کوکی‌های Secure
- پشتیبان‌گیری دیتابیس و فایل‌ها و پایش فضای دیسک

محدودسازی ورود ناموفق فعلی process-local است؛ استقرار چند worker یا چند instance به ذخیره‌ساز مشترک نیاز دارد. تغییر `ADMIN_PASSWORD` پس از ایجاد کاربر اولیه، گذرواژه کاربر موجود را خودکار عوض نمی‌کند.

جزئیات ریسک‌ها و محدودیت‌ها در [LIMITATIONS.md](docs/LIMITATIONS.md) آمده است.
