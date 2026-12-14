> **یادداشت آرشیوی، ۱۴ دسامبر ۲۰۲۶:** این فایل snapshot تاریخی Spec در شاخه‌ی توسعه‌ی قبلی است. وضعیت Done، تعداد تست‌ها، مسیرها و توصیف رفتار در متن به زمان نگارش مربوط‌اند و به‌تنهایی وضعیت جاری `main` یا Production را اثبات نمی‌کنند. برای وضعیت معتبر فعلی به `../PRD_TRACEABILITY.md`، `../TEST_EVIDENCE.md`، `../RELEASE_READINESS_AUDIT_FA.md` و `../DEFERRED_VALIDATION_REGISTER_FA.md` رجوع کنید. Migrationهای قدیمی نام‌برده‌شده در این Specها را جداگانه اجرا نکنید؛ ساختار فعلی در Migrationهای ثبت‌شده در `backend/migrations/` تجمیع شده است.

# Spec 04 — یک نشست فعال برای هر لینک (ConcurrentSessionBlocked)

- **وضعیت:** Done — AC1 تا AC6 در کامیت Spec 04؛ AC7 با اجرای واقعی Spec 06 پاس شد. (Approved: ۱۵ آذر، امیرسام — «همه را یک‌جا»)
- **شاخه:** `feat/backend-mvp-finish` (از `feat/backend-recording-pause`)
- **منبع:** بخش ۵.۳ («هم‌زمان فقط یک نشست فعال برای هر لینک مجاز است. نشست دوم رد می‌شود و رخداد آن ثبت می‌شود.»)، FR-11، DD-06 (ورود مجدد تا پیش از وضعیت پایانی مجاز؛ مهلت بازنشانی نمی‌شود)، بخش ۸ (`Reentered`، `ConcurrentSessionBlocked`)، معیار پذیرش ۸.

## ۱. مسئله و یافته‌ها
- کوکی داوطلب فقط `attempt_id` امضاشده است (`security.create_signed_session`). هر مرورگری که هویت را تأیید کند کوکی معتبر می‌گیرد → دو تب/دو دستگاه هم‌زمان کار می‌کنند.
- `verify_identity` هر بار کوکی تازه می‌دهد و نشست قبلی را باطل نمی‌کند.
- سختی کار: «نشست دوم هم‌زمان» (رد) باید از «ورود مجدد بعد از بستن مرورگر یا قطع شبکه» (مجاز) جدا شود. سرور نمی‌داند مرورگر بسته شده؛ پس از **آخرین فعالیت** (heartbeat) استفاده می‌کنیم. ضبط هر ۱۰ ثانیه یک تکه آپلود می‌کند → heartbeat طبیعی.

## ۲. رفتار
- ستون‌های تازه در `attempts`: `active_session_id VARCHAR(64) NULL`، `session_seen_at TIMESTAMPTZ NULL`. Migration: `migrations/003_attempt_session.sql` (با `IF NOT EXISTS`).
- ثابت `SESSION_STALE_AFTER = 30s` (فرض این Spec؛ ۳ برابر فاصله‌ی تکه‌ی ضبط). در Spec و API_CONTRACT به‌عنوان فرض ثبت شود.
- **کوکی:** payload شامل `sub` (attempt_id) **و** `sid` (شناسه‌ی تصادفی نشست، `secrets.token_urlsafe(16)`). تابع تازه یا گسترش `create_signed_session`/`verify_signed_session` طوری که HR بدون تغییر بماند.
- **فقط `verify_identity` نشست می‌سازد.** `start_attempt` (و هر جای دیگری که امروز `set_candidate_cookie` صدا می‌زند) کوکی را با **همان** `active_session_id` موجود دوباره می‌نویسد، نه `sid` تازه. در حالت `BLOCK` هیچ کوکی‌ای ست نمی‌شود.
- **`verify_identity`:** تصمیم با تابع خالص `session_decision(attempt, now) -> "NEW" | "REENTER" | "BLOCK"`:
  - تلاش `NOT_STARTED` یا بدون `active_session_id` → `NEW`: نشست تازه.
  - `IN_PROGRESS` و `session_seen_at` کمتر از ۳۰ ثانیه پیش → `BLOCK`: خطای `409 CONCURRENT_SESSION` («Another session is active for this link.»)، رخداد `CONCURRENT_SESSION_BLOCKED` ثبت شود، نشست اول دست نخورد.
  - `IN_PROGRESS` و نشست قدیمی (≥ ۳۰ ثانیه) → `REENTER`: `active_session_id` تازه، رخداد `REENTERED`، مهلت دست نمی‌خورد.
  - وضعیت پایانی → رفتار فعلی (صفحه‌ی پایان)؛ نشست ساخته می‌شود ولی تغییری ممکن نیست.
- **`get_candidate_attempt`:** اگر `sid` کوکی ≠ `attempt.active_session_id` → `401 SESSION_REPLACED` («This exam was opened in another session.»). اگر برابر بود → `session_seen_at = now` (و commit در همان درخواست). مسیر `upload_recording` هم از همین وابستگی رد می‌شود → heartbeat.
- **enum:** `EventType.REENTERED`، `EventType.CONCURRENT_SESSION_BLOCKED`. Postgres enum است → در `003` هم `ALTER TYPE <نام نوع enum> ADD VALUE IF NOT EXISTS ...` (نام واقعی نوع را با `\dT` یا از مدل پیدا کن). Excel: `Reentered`، `ConcurrentSessionBlocked` در `EVENT_NAMES` و `EXPECTED_EVENT_NAMES`.
- کوکی‌های قدیمی بدون `sid` (قبل از این تغییر) → `401 SESSION_REPLACED` (داوطلب دوباره هویت را تأیید می‌کند).

- **نکته‌ی آگاهانه:** در توقف FR-23 آپلود ضبط قطع است، پس بعد از ۳۰ ثانیه ورود از مرورگر دیگر REENTER حساب می‌شود و نشست اول کنار می‌رود. این مجاز است (هنوز فقط یک نشست فعال است) و در LIMITATIONS ثبت شود.

## ۳. خارج از محدوده
فرانت؛ تغییر نام بقیه‌ی enumها (L3)؛ قفل ردیف کامل برای هم‌زمانی دقیق.

## ۴. معیارهای پذیرش
- **AC1** ✅ `session_decision`: NOT_STARTED → NEW؛ IN_PROGRESS + seen ۱۰ ثانیه پیش → BLOCK؛ seen ۳۱ ثانیه پیش → REENTER؛ بدون active_session_id → NEW. (تست خالص با زمان ثابت)
- **AC2** ✅ کوکی: `sid` امضا و خوانده می‌شود؛ دست‌کاری `sid` امضا را باطل می‌کند؛ کوکی HR بدون تغییر کار می‌کند (تست‌های امنیت فعلی سبز).
- **AC3** ✅ `get_candidate_attempt` با `sid` اشتباه → `401 SESSION_REPLACED` (تست با mock یا تابع نگهبان خالص).
- **AC4** ✅ Excel نام دو رخداد تازه را دارد؛ تست پوشش enum سبز.
- **AC5** ✅ Migration ۰۰۳ اجرا شود روی دیتابیس محلی (`Get-Content .\migrations\003_attempt_session.sql | docker exec -i okala-postgres psql -U okala -d okala_exam`) و در README بخش Migration ثبت شود.
- **AC6** ✅ `API_CONTRACT.md`: `409 CONCURRENT_SESSION`، `401 SESSION_REPLACED`، دو رخداد تازه، فرض ۳۰ ثانیه.
- **AC7** ✅ (اجرای واقعی Spec 06، smoke 3: ۶/۶ پاس) سناریوی واقعی در اسکریپت Spec 06 (دو کلاینت هم‌زمان → دومی 409؛ اولی ادامه می‌دهد).

## ۵. یادداشت پیاده‌سازی
- **کوکی:** `create_signed_session(subject, ttl, sid=None)`؛ HR بدون `sid` همان قبلی است. `verify_candidate_session` جفت `(attempt_id, sid)` برمی‌گرداند؛ کوکی قدیمی `sid = None` دارد و `SESSION_REPLACED` می‌گیرد.
- **تصمیم نشست:** `app/services/candidate_session.py` (`session_decision`، `ensure_session_matches`، `SESSION_STALE_AFTER = 30s`). `IN_PROGRESS` با `session_seen_at = NULL` (مثلاً ردیف قدیمی) قدیمی حساب می‌شود → `REENTER`.
- **انحراف کوچک از متن Spec (امنیتی):** Spec گفته بود `consent` و `start` کوکی را با همان `active_session_id` «دوباره بنویسند». این دو مسیر فقط توکن لینک می‌خواهند؛ اگر بی‌شرط کوکی بدهند، مرورگر دوم بدون verify همان `sid` فعال را می‌گیرد و BLOCK دور زده می‌شود. پس `refresh_candidate_cookie` کوکی را فقط وقتی دوباره می‌دهد که درخواست همین الان کوکی معتبرِ همان نشست فعال را داشته باشد. هیچ‌جا `sid` تازه ساخته نمی‌شود (مطابق Spec).
- **محدودیت باقی‌مانده (از قبل):** `consent` و `start` خودشان نشست را چک نمی‌کنند؛ دارنده‌ی توکن لینک می‌تواند بدون کوکی وضعیت `consent`/`start` را تغییر دهد (کوکی نمی‌گیرد و نمی‌تواند پاسخ بدهد). خارج از محدوده‌ی این Spec؛ در LIMITATIONS ثبت شد.
- **Heartbeat:** `get_candidate_attempt` بعد از تطبیق `sid`، `session_seen_at = now` و `commit` می‌کند (یک UPDATE کوچک در هر درخواست داوطلب).
- **Migration:** نام نوع enum در Postgres `eventtype` است (با `\dT` تأیید شد). `003` روی دیتابیس محلی اجرا شد: دو ستون و دو مقدار enum اضافه شدند.
