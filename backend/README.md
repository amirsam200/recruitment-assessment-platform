# Okala Exam MVP Backend

این پوشه Backend نسخه MVP سامانه آزمون اُکالا را در بر می‌گیرد. راهنمای عملیاتی و وضعیت فعلی قابلیت‌ها در مستندات زیر آمده است.

## مستندات

- [معماری فعلی](docs/ARCHITECTURE.md)
- [راهنمای HR](docs/HR_GUIDE.md)
- [محدودیت‌ها و ملاحظات استقرار](docs/LIMITATIONS.md)
- [راهنمای عملیات ذخیره‌سازی و ممیزی فایل‌ها](docs/STORAGE_OPERATIONS.md)
- [راهنمای تحویل فنی و تصمیم‌های استقرار اُکالا](docs/DEPLOYMENT_HANDOVER_FA.md)
- [راهنمای عملیاتی انقضای تلاش‌ها](docs/ATTEMPT_EXPIRY_RUNBOOK.md)
- [ممیزی جامع آمادگی انتشار و بازبینی PRD](docs/RELEASE_READINESS_AUDIT_FA.md)
- [گزارش بازبینی ایستای کد و زنجیره PRها](docs/REMOTE_CODE_REVIEW_FA.md)
- [دفتر ثبت آزمون‌های معوق محیط محلی و پذیرش](docs/DEFERRED_VALIDATION_REGISTER_FA.md)
- [بسته آزمون پذیرش مرورگر و جریان داوطلب](docs/ACCEPTANCE_TEST_PACK_FA.md)
- [ماتریس جامع انطباق با PRD](docs/PRD_TRACEABILITY.md)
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
docker compose up -d
python -m app.migrate
uvicorn app.main:app --reload --port 8000
```

در فایل `.env` حداقل `SECRET_KEY` و `ADMIN_PASSWORD` را تنظیم کنید. برای فعال‌سازی پنل عملیات، `OPS_ADMIN_USERNAME` و `OPS_ADMIN_PASSWORD` را نیز با مقادیر یکتا و قوی تنظیم کنید؛ این حساب از حساب HR و کوکی نشست آن جداست. در Production این دو متغیر الزامی‌اند. پیش از اجرای API، فرمان `python -m app.migrate` را اجرا کنید. این فرمان جدول‌های پایه‌ایِ ایجادنشده را می‌سازد و Migrationهای SQL را به‌ترتیب اعمال و در `schema_migrations` ثبت می‌کند. API هنگام Startup دیگر Schema را تغییر نمی‌دهد و حساب HR اولیه، فضای کاری پیش‌فرض و در صورت پیکربندی حساب System Admin را آماده می‌کند.

### PostgreSQL

```bash
docker compose up -d
```

## Database migrations

Migrationهای SQL به‌ترتیب شماره و با فرمان `python -m app.migrate` اجرا می‌شوند. تاریخچه، نام فایل و SHA-256 هر Migration در جدول `schema_migrations` ذخیره می‌شود. اجرای مجدد فرمان بی‌خطر است: Migrationهای ثبت‌شده دوباره اجرا نمی‌شوند و اگر محتوای Migration اعمال‌شده تغییر کرده باشد، اجرا متوقف می‌شود. برای دیتابیس موجود نیز همین فرمان را یک‌بار پیش از انتشار نسخه Backend اجرا کنید؛ Migrationهای فعلی با `IF NOT EXISTS` نوشته شده‌اند تا بتوان تاریخچه اجرای دستی قبلی را بدون تغییر دوباره Schema ثبت کرد:

1. `migrations/001_add_option_image_url.sql`
2. `migrations/002_add_candidate_link_encrypted_token.sql`
3. `migrations/003_add_attempt_pause_and_session_fields.sql`
4. `migrations/004_organizations_and_system_admins.sql`
5. `migrations/005_question_bank.sql`
5. `migrations/005_question_bank.sql`

برای استقرار Production، این فرمان را به‌عنوان مرحله مستقل و فقط یک‌بار در هر Release، پیش از بالا آوردن Workerهای جدید اجرا کنید. قفل Advisory در PostgreSQL اجرای هم‌زمان Migrationها را سریالی می‌کند. اجرای فرمان به اتصال دیتابیس با مجوز ایجاد جدول و تغییر Schema نیاز دارد.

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

## Storage adapter

- قرارداد `StorageBackend` و دو Adapter آن، `LocalFilesystemStorage` و `S3CompatibleStorage`، در `app/services/storage.py` قرار دارند.
- جریان Candidate، پخش HR، آپلود/تحویل تصویر، Retention و Storage Audit از طریق Adapter اجرا می‌شوند.
- Local Filesystem پیش‌فرض است. برای AWS S3 یا سرویس S3-compatible، با `STORAGE_BACKEND=s3` و تنظیم `S3_*` می‌توان Adapter ابری را فعال کرد. Bucket، IAM، endpoint، Backup/Restore و Lifecycle باید در محیط مقصد پیکربندی شوند.

## Image upload

- endpoint: `POST /api/v1/hr/images`
- `multipart/form-data` با فیلد `file`
- JPEG، PNG و WebP معتبر، حداکثر ۵ مگابایت
- ذخیره در مسیر مطلق و canonical `IMAGE_UPLOAD_DIR` و ارائه از مسیر `GET /uploads/{filename}`
- در Production با Storage محلی، هر دو مسیر `RECORDINGS_DIR` و `IMAGE_UPLOAD_DIR` باید صریحاً به‌صورت مطلق تنظیم شوند. با S3، تنظیمات `S3_*` جایگزین این مسیرها می‌شوند.
- فقط HR احرازشده اجازه آپلود دارد؛ دریافت تصویر مانند رفتار قبلی StaticFiles با داشتن URL عمومی است.

## Recording

با `STORAGE_BACKEND=local` فایل‌های ضبط روی دیسک محلی در `RECORDINGS_DIR` ذخیره می‌شوند. با `STORAGE_BACKEND=s3` ضبط‌ها و تصاویر در Bucket خصوصی نگهداری می‌شوند و فایل نهایی با URL امضاشده تحویل داده می‌شود. هیچ Provider یا Bucket واقعی در مخزن پیکربندی نشده است؛ راهنمای کامل در `docs/STORAGE_OPERATIONS.md` آمده است.

برای گزارش فقط‌خواندنیِ تطابق فایل‌ها و رکوردهای دیتابیس، از پوشه `backend` اجرا کنید:

```bash
python -m scripts.storage_audit
python -m scripts.storage_audit --json
```

این ابزار فقط‌خواندنی است و ضبط‌ها، Chunkها، فایل‌های موقت و تصاویر سؤال/گزینه را با مرجع دیتابیس تطبیق می‌دهد. فایل‌های مفقود، یتیم، مسیرهای نامعتبر و فایل‌های موقت قدیمی‌تر از ۲۴ ساعت را گزارش می‌کند. کد خروجی ۱ به معنی وجود مورد نیازمند بررسی است. راهنمای کامل در `docs/STORAGE_OPERATIONS.md` آمده است.

پاک‌سازی فایل‌های موقت ضبط نیز Dry Run پیش‌فرض دارد:

```powershell
.\.venv\Scripts\python.exe -m scripts.cleanup_recording_temp_files
.\.venv\Scripts\python.exe -m scripts.cleanup_recording_temp_files --apply
```

در حالت محلی، فقط فایل‌های موقت شناخته‌شده قدیمی‌تر از ۲۴ ساعت حذف می‌شوند؛ در حالت S3، Multipart Uploadهای ناقص قدیمی Abort می‌شوند. فایل‌های ضبط نهایی و تصاویر آزمون حذف نمی‌شوند.

## AI و ایجنت‌های هوشمند

- حالت پیش‌فرض `AI_ENGINE=provider` است: اگر `AI_BASE_URL` و `AI_API_KEY` برای یک Provider سازگار با OpenAI Chat Completions تنظیم شده باشند، خلاصه رخدادها، پاسخ متنی گزارش‌ها و برنامه‌ریز HR Investigator ابتدا از مدل زبانی استفاده می‌کنند.
- اگر اعتبارنامه‌ها تنظیم نشده باشند، Provider در دسترس نباشد، درخواست timeout/error بدهد یا خروجی مدل از اعتبارسنجی عبور نکند، هر قابلیت به fallback قطعی خودش برمی‌گردد؛ خلاصه رخداد قاعده‌محور، پاسخ گزارش قالبی و Investigator با RuleBasedPlanner ادامه می‌دهد.
- برای غیرفعال‌کردن فراخوانی مدل و اجبار حالت قطعی، `AI_ENGINE=rules` را در `backend/.env` تنظیم کنید. پس از تغییر تنظیمات، Backend را restart کنید.
- مدل فقط برای تولید/تنظیم متن و انتخاب ابزارهای read-only استفاده می‌شود. محاسبه نمره و آمار، داده‌های شاهد، مجوزها، وضعیت آزمون و تصمیم HR در کد قطعی باقی می‌مانند. سؤال/گزینه/کلید/پاسخ آزمون و فایل‌های ضبط به مدل ارسال نمی‌شوند.
- پرسش گزارشی فقط چهار intent مشخص را پشتیبانی می‌کند: شمارش وضعیت، آمار نمره، بیشترین رخداد و ضبط ناقص.
- AI تصمیم استخدامی یا تشخیص تقلب انجام نمی‌دهد. خروجی مدل کمکی است و تصمیم نهایی با HR است.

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
- پشتیبان‌گیری دیتابیس و هر دو مسیر فایل، تست Restore و پایش فضای دیسک

محدودسازی ورود ناموفق فعلی process-local است؛ استقرار چند worker یا چند instance به ذخیره‌ساز مشترک نیاز دارد. تغییر `ADMIN_PASSWORD` پس از ایجاد کاربر اولیه، گذرواژه کاربر موجود را خودکار عوض نمی‌کند.

جزئیات ریسک‌ها و محدودیت‌ها در [LIMITATIONS.md](docs/LIMITATIONS.md) آمده است.
