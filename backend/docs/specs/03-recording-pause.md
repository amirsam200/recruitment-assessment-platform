> **یادداشت آرشیوی، ۱۴ دسامبر ۲۰۲۶:** این فایل snapshot تاریخی Spec در شاخه‌ی توسعه‌ی قبلی است. وضعیت Done، تعداد تست‌ها، مسیرها و توصیف رفتار در متن به زمان نگارش مربوط‌اند و به‌تنهایی وضعیت جاری `main` یا Production را اثبات نمی‌کنند. برای وضعیت معتبر فعلی به `../PRD_TRACEABILITY.md`، `../TEST_EVIDENCE.md`، `../RELEASE_READINESS_AUDIT_FA.md` و `../DEFERRED_VALIDATION_REGISTER_FA.md` رجوع کنید. Migrationهای قدیمی نام‌برده‌شده در این Specها را جداگانه اجرا نکنید؛ ساختار فعلی در Migrationهای ثبت‌شده در `backend/migrations/` تجمیع شده است.

# Spec 03 — توقف و بازیابی ضبط طبق FR-23 (Recording Pause)

- **وضعیت:** Done — قدم ۱ تا ۷ پیاده شد؛ ۱۴۰ تست سبز. (Approved: ۱۵ آذر، امیرسام)
- **مسئول:** امیرسام
- **شاخه:** `feat/backend-recording-pause` (از `feat/backend-excel-export`)
- **منبع در سند:** FR-23 (قطع شبکه و قطع ضبط)، DD-09 (۱۲۰ ثانیه)، بخش ۸ (CameraStopped، ScreenShareStopped، RecordingGap)، بخش ۶.۲ (In Progress → Interrupted)، معیار پذیرش ۱۰ سند، FR-26 و FR-28 (اثر روی Excel).

## ۱. مسئله
FR-23: «اگر دوربین یا اشتراک صفحه قطع شود، تایمر و پذیرش پاسخ جدید متوقف می‌شود و داوطلب ۱۲۰ ثانیه فرصت بازیابی دارد. این مهلت را سرور از همان رخداد می‌سنجد؛ آفلاین بودن کلاینت آن را متوقف نمی‌کند. بازیابی موفق، مهلت را به اندازه مدت توقف جلو می‌برد و یک رخداد فاصله ضبط با مدت واقعی ثبت می‌شود. اگر در ۱۲۰ ثانیه برنگردد، تلاش Interrupted می‌شود، پاسخ‌های ذخیره‌شده می‌ماند و ضبط ناقص علامت می‌خورد.»

## ۲. یافته‌ها (Investigate) — در کد تأیید شده
- **F1:** تایمر نمی‌ایستد و `deadline_at` هیچ‌وقت تمدید نمی‌شود.
- **F2:** در حالت قطع، `save_answer` پاسخ را می‌پذیرد.
- **F3:** ۱۲۰ ثانیه از `duration_ms` **کلاینت** خوانده می‌شود (`create_event`، شرط `>= 120_000`). اگر کلاینت آفلاین شود، تلاش هرگز Interrupted نمی‌شود (L1، L2).
- **F4:** `RECORDING_RESUMED` با `duration_ms` کلاینت ذخیره می‌شود؛ Excel همین را برای مدت قطعی می‌خواند.
- **F5:** `expire_if_needed` (ارزیابی تنبل) در مسیرهای داوطلب و HR صدا زده می‌شود: `candidate.py` (state، answer)، `hr_review.py` (فهرست، جزئیات، تصمیم، Excel). `submit_attempt` و `save_answer` چک مهلت درون‌خطی هم دارند.
- **F6:** فرانت (`useAttemptRecorder.ts`) بعد از ۱۲۰ ثانیه یک `*_INTERRUPTED` دوم با `duration_ms` می‌فرستد. این رفتار عوض نمی‌شود و باید بی‌اثر و بی‌خطا بماند.

## ۳. محدوده
**داخل:** `paused_at`، توقف/بازیابی/Interrupted با زمان سرور، مهلت مؤثر، بستن پاسخ در حالت توقف، سازگاری Excel، افزودن `paused_at` به `AttemptOut`، تست‌ها، `API_CONTRACT.md`.
**خارج:** تغییر نام enum رخدادها (L3)؛ نشست دوم (معیار ۸)؛ Job پس‌زمینه؛ تغییر فرانت؛ تغییر `finished_at` تلاش Timed Out.

## ۴. رفتار

### ۴.۱ توقف — ✅ انجام شد (کامیت‌های `198546b`، `6747700`)
- ستون `attempts.paused_at TIMESTAMPTZ NULL` + `migrations/002_add_attempt_paused_at.sql`.
- `app/services/recording_pause.py`: `PAUSE_LIMIT = 120s`، `pause_attempt(attempt, now)`.
- رخداد `CAMERA_/SCREEN_INTERRUPTED`: `started_at` = زمان سرور؛ اگر `IN_PROGRESS` و `paused_at` خالی → `paused_at = now`. قطع دوم زمان اول را عوض نمی‌کند.

### ۴.۲ مهلت مؤثر و انقضای تنبل
- تابع خالص `effective_deadline(attempt, now)`: اگر `paused_at` پر است → `deadline_at + (now - paused_at)`، وگرنه `deadline_at`. (تایمر در توقف نمی‌شمارد.)
- `expire_if_needed`، به این ترتیب:
  1. `IN_PROGRESS` و `paused_at` پر و `now >= paused_at + PAUSE_LIMIT` → `finalize_attempt(..., INTERRUPTED, now=paused_at + PAUSE_LIMIT)` و `recording_status = INCOMPLETE`. `paused_at` **پاک نمی‌شود** (شروع قطعی بی‌بازگشت را نگه می‌دارد).
  2. وگرنه `IN_PROGRESS` و `now >= effective_deadline` → TIMED_OUT (رفتار فعلی).
- چک‌های درون‌خطی مهلت در `save_answer` و `submit_attempt` و `ensure_attempt_active` از `effective_deadline` استفاده کنند (یا حذف شوند اگر `expire_if_needed` قبلش صدا زده می‌شود).
- `create_event` و `recording_event` قبل از هر کاری `expire_if_needed` را صدا بزنند (رخداد تأخیری بعد از ۱۲۰ ثانیه، تلاش را Interrupted می‌بیند).
- شاخه‌ی قدیمی `duration_ms >= 120_000` در `create_event` حذف می‌شود؛ رخداد کلاینت فقط ذخیره می‌شود.

### ۴.۳ پاسخ در حالت توقف
- `save_answer`: اگر `paused_at` پر است → خطای `409` با کد `RECORDING_PAUSED` («Answers are paused until recording resumes.»). پاسخ قبلاً ذخیره‌شده دست نمی‌خورد.
- `submit_attempt` در حالت توقف **مجاز** است (سند منع نکرده؛ داوطلب می‌تواند آزمون را تمام کند) و `paused_at` را پاک می‌کند.

### ۴.۴ بازیابی
- تابع خالص `resume_attempt(attempt, now) -> timedelta | None`: اگر `IN_PROGRESS` و `paused_at` پر → `gap = now - paused_at`، `deadline_at += gap`، `paused_at = None`، برگرداندن `gap`؛ وگرنه `None`.
- در `create_event` برای `RECORDING_RESUMED`: `started_at = now` (سرور) و اگر `gap` برگشت، `duration_ms = int(gap.total_seconds() * 1000)` (مقدار کلاینت نادیده). اگر `None` برگشت، رخداد با مقدار کلاینت ذخیره می‌شود (مثل امروز).
- یک `RECORDING_RESUMED` توقف را تمام می‌کند، حتی اگر دوربین و صفحه هر دو قطع شده بودند (ساده‌سازی؛ در بخش ۷ ثبت).

### ۴.۵ Excel
- `_unrecovered_intervals`: اگر تلاش Interrupted است و `paused_at` پر → بازه‌ی `(paused_at, finished_at)`. منطق قدیمی (marker با `duration_ms >= 120000`) فقط وقتی `paused_at` خالی است (داده‌ی قدیمی).
- بقیه‌ی Excel بدون تغییر (RecordingGap با `duration_ms` سرور همان قالب قبلی است).

### ۴.۶ قرارداد API (افزایشی)
- `AttemptOut.paused_at: datetime | None` اضافه می‌شود. فرانت با آن تایمر را نگه می‌دارد و پیام «ضبط را برگردانید» نشان می‌دهد.
- کد خطای جدید `RECORDING_PAUSED` (409).
- هر دو در `docs/API_CONTRACT.md` ثبت شوند.

## ۵. معیارهای پذیرش (همه با `pytest`، بدون دیتابیس، با زمان ثابت `T0`)
- **AC1** ✅ توقف با زمان سرور؛ قطع دوم `paused_at` را عوض نمی‌کند؛ تلاش تمام‌شده متوقف نمی‌شود.
- **AC2** ✅ `effective_deadline`: بدون توقف = `deadline_at`؛ ۴۰ ثانیه بعد از توقف = `deadline_at + 40s`.
- **AC3** ✅ `resume_attempt` بعد از ۴۰ ثانیه: `gap = 40s`، `deadline_at` چهل ثانیه جلو، `paused_at = None`.
- **AC4** ✅ `resume_attempt` روی تلاش متوقف‌نشده یا تمام‌شده → `None` و هیچ تغییری.
- **AC5** ✅ تصمیم انقضا (تابع خالص، مثلاً `expiry_status(attempt, now)`): توقف + ۱۱۹ ثانیه → `None`؛ توقف + ۱۲۰ ثانیه → `INTERRUPTED` با زمان پایان `paused_at + 120s`؛ بدون توقف و بعد از مهلت → `TIMED_OUT`؛ در توقف و بعد از `deadline_at` خام ولی قبل از ۱۲۰ ثانیه → `None`.
- **AC6** ✅ `save_answer` در حالت توقف → `409 RECORDING_PAUSED` (تست route با dependency override یا تست تابع نگهبان).
- **AC7** ✅ Excel: تلاش Interrupted با `paused_at = 10:00` و `finished_at = 10:02` → مدت قطعی ضبط `02:00`؛ تست‌های قبلی Excel سبز می‌مانند.
- **AC8** ✅ `AttemptOut` فیلد `paused_at` را دارد؛ `API_CONTRACT.md` به‌روز است.
- **AC9** ✅ همه‌ی تست‌ها سبز (۱۲۵ + جدیدها). — ۱۴۰ تست سبز.

## ۶. قدم‌ها (هر قدم یک کامیت، امیرسام کامیت می‌کند)
1. ✅ ستون + Migration
2. ✅ توقف (AC1)
3. ✅ `effective_deadline` + `expiry_status` + سیم‌کشی در `expire_if_needed` و چک‌های درون‌خطی + حذف شاخه‌ی `120_000` (AC2، AC5)
4. ✅ `resume_attempt` + `RECORDING_RESUMED` با مدت سرور (AC3، AC4)
5. ✅ `RECORDING_PAUSED` در `save_answer` + پاک شدن توقف در submit (AC6)
6. ✅ Excel `_unrecovered_intervals` (AC7)
7. ✅ `AttemptOut.paused_at` + `API_CONTRACT.md` (AC8) → وضعیت `Done`

## ۷. ریسک‌ها و ساده‌سازی‌ها
- **تنبل، نه پس‌زمینه:** اگر هیچ‌کس تلاش را نخواند، در دیتابیس `IN_PROGRESS` می‌ماند؛ ولی هر خواندن (داوطلب، فهرست/جزئیات HR، Excel) آن را با `finished_at` درست (`paused_at + 120s`) Interrupted می‌کند. همان الگوی Timed Out فعلی.
- **یک توقف برای دو جریان:** اگر دوربین برگردد ولی صفحه هنوز قطع باشد و فرانت `RECORDING_RESUMED` بفرستد، توقف تمام می‌شود. فرانت فعلی بعد از بازگشت هر جریان یک RESUMED می‌فرستد؛ پذیرفته شد برای دمو.
- **هم‌زمانی:** `create_event` قفل ردیف ندارد؛ دو رخداد هم‌زمان ممکن است. برای دمو پذیرفته شد.
- **اطلاع به فرانت (محمد):** `paused_at` در state تلاش و خطای `RECORDING_PAUSED`؛ فرانت باید تایمر را در توقف نگه دارد و بعد از RESUMED، `deadline_at` تازه را از state بخواند.
