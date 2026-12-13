# معماری سامانه آزمون اُکالا

> این سند وضعیت پیاده‌سازی‌شده در شاخه `main` را توصیف می‌کند؛ نه طرح اولیه یا شاخه‌های قدیمی.

## نمای کلی

سامانه یک معماری **Modular Monolith** دارد: رابط کاربری Next.js، API مبتنی بر FastAPI و پایگاه داده PostgreSQL. منطق اصلی آزمون، احراز هویت، نشست داوطلب، ضبط، گزارش و خروجی Excel در Backend قرار دارد.

| بخش | فناوری / محل |
|---|---|
| رابط کاربری | Next.js و React، پوشه `frontend/` |
| API | FastAPI، مسیرهای `backend/app/api/routes/` |
| مدل و اعتبارسنجی داده | SQLAlchemy 2 async و Pydantic 2 |
| پایگاه داده | PostgreSQL |
| فایل‌های ضبط و تصویر | ذخیره‌سازی محلی با `RECORDINGS_DIR` و `IMAGE_UPLOAD_DIR` |
| گزارش | OpenPyXL در `app/services/excel_export.py` |
| AI اختیاری | API سازگار با OpenAI Chat Completions، در `app/services/ai.py` |

## مسیرهای اصلی محصول

- `/login`: ورود HR
- `/hr`: داشبورد منابع انسانی
- `/hr/exams/new`: ساخت آزمون
- `/hr/exams/{examId}`: مدیریت آزمون و سؤال‌ها
- `/hr/exams/{examId}/candidates`: مدیریت داوطلبان و لینک‌ها
- `/hr/attempts/{attemptId}`: بررسی تلاش، پاسخ‌ها، رخدادها، ضبط‌ها و تصمیم HR
- `/c/{token}`: تجربه داوطلب

API با پیشوند `/api/v1` ارائه می‌شود. قرارداد endpointها در [API_CONTRACT.md](API_CONTRACT.md) ثبت شده است.

## مرزهای دسترسی و امنیت

### HR
- ورود با نام کاربری و گذرواژه و کوکی HttpOnly با نام `okala_hr_session`.
- کوکی با امضای سمت سرور اعتبارسنجی می‌شود.
- هر آزمون و تلاش باید متعلق به HR جاری باشد؛ صرف داشتن شناسه کافی نیست.
- درخواست‌های تغییردهنده وضعیت به Origin/Referer مجاز نیاز دارند.
- تلاش‌های ناموفق ورود محدود می‌شوند؛ شمارنده فعلی در حافظه همان process است.

### داوطلب
- لینک دعوت با توکن تصادفی صادر می‌شود. برای جست‌وجو، hash توکن نگهداری می‌شود و نسخه رمز‌شده نیز برای بازیابی امن همان لینک در گردش فعلی وجود دارد.
- پس از تأیید ایمیل یا تلفن و طی مراحل رضایت و شروع، کوکی HttpOnly با نام `okala_candidate_session` صادر می‌شود.
- کوکی به شناسه تلاش و شناسه نشست امضاشده متصل است.
- پاسخ‌های داوطلب از schema عمومی جداگانه استفاده می‌کنند و کلید پاسخ و بارم سؤال را افشا نمی‌کنند.

### داده‌های حساس
- رویدادها می‌توانند metadata محدود داشته باشند؛ فیلتر کلیدهای ممنوع، محدودیت اندازه و نوع داده اعمال می‌شود. این فیلتر را نباید سامانه جلوگیری کامل از ورود اطلاعات شخصی تلقی کرد.
- metadata رویداد به Provider هوش مصنوعی ارسال نمی‌شود و در خروجی Excel نیز درج نمی‌شود.
- لاگ‌ها و خطاهای داخلی برای جلوگیری از افشای بدنه درخواست و پارامترهای SQL پیکربندی شده‌اند.

## مدل دامنه

روابط اصلی:

- HRUser ← Exam ← Question ← Option
- Exam ← Candidate ← CandidateLink
- CandidateLink ← Attempt
- Attempt ← AttemptQuestion، Answer، Event، Recording و HRDecision

محدودیت‌های مهم فعلی:
- هر داوطلب در هر آزمون یک CandidateLink دارد.
- برای هر ترکیب آزمون و داوطلب یک Attempt وجود دارد.
- ترتیب سؤال‌ها در Attempt ذخیره می‌شود تا پس از شروع ثابت بماند.
- هر پاسخ برای یک سؤال از یک Attempt یکتا است.
- ضبط‌ها چندبخشی‌اند: برای هر Attempt و نوع ضبط، `segment_no` بخش‌های جدا را مشخص می‌کند.
- برای هر Attempt حداکثر یک تصمیم جاری HR نگهداری می‌شود.

جزئیات جدول‌ها در [ERD.md](ERD.md) آمده است.

## چرخه آزمون و تلاش

### آزمون
`CREATED → PUBLISHED → CANCELLED`

- انتشار فقط پس از افزودن حداقل یک سؤال معتبر ممکن است.
- هر سؤال باید ۲ تا ۶ گزینه و یک گزینه صحیح معتبر داشته باشد.
- ویرایش آزمون و سؤال فقط در وضعیت `CREATED` ممکن است.
- لغو آزمون در صورت وجود تلاش `IN_PROGRESS` رد می‌شود.

### تلاش
`NOT_STARTED → IN_PROGRESS → SUBMITTED | TIMED_OUT | INTERRUPTED`

مقدار `CANCELLED` در enum وجود دارد، اما نباید از وجود enum نتیجه گرفت که مسیر کاربری فعالی برای لغو یک Attempt در دسترس است.

## زمان، توقف ضبط و نشست

- زمان سرور مرجع اعتبار پاسخ و پایان آزمون است؛ شمارش‌گر مرورگر فقط نمایش رابط کاربری است.
- زمان‌های API به‌صورت timestamp استاندارد برگردانده می‌شوند؛ رابط HR و خروجی Excel زمان را با منطقه زمانی `Asia/Tehran` نمایش می‌دهند.
- قطع دوربین یا اشتراک صفحه می‌تواند تلاش را Pause کند. در زمان Pause پاسخ جدید با `409 RECORDING_PAUSED` رد می‌شود.
- سقف Pause برابر ۱۲۰ ثانیه است. اگر ضبط تا آن زمان بازیابی نشود، تلاش `INTERRUPTED` می‌شود.
- مدت Pause بازیابی‌شده توسط سرور محاسبه و به deadline افزوده می‌شود.
- نشست فعال با heartbeat پایگاه داده کنترل می‌شود. پنجره تشخیص نشست تازه حدود ۳۰ ثانیه است؛ این کنترل تضمین مطلقِ بازنبودن مرورگر دیگر نیست.
- انقضای تلاش‌ها lazy است: در درخواست‌های مرتبط ارزیابی می‌شود و scheduler پس‌زمینه وجود ندارد.

## ضبط و تصویر

- ضبط دوربین و صفحه به‌صورت Recordingهای مجزا و segmentهای شماره‌گذاری‌شده نگهداری می‌شوند.
- وضعیت هر segment صریح است: `RECORDING`، `COMPLETE`، `INCOMPLETE` یا `INTERRUPTED`.
- فایل‌های ضبط در مسیر محلی `RECORDINGS_DIR` قرار می‌گیرند و پخش HR از endpoint احرازشده انجام می‌شود.
- تصویر سؤال و گزینه از مسیر `POST /api/v1/hr/images` بارگذاری می‌شود؛ JPEG، PNG و WebP معتبر تا ۵ مگابایت پذیرفته می‌شوند.
- ذخیره‌سازی فعلی فایل‌ها برای MVP محلی است و معادل معماری object storage مقیاس‌پذیر نیست.

### قرارداد مسیر ذخیره‌سازی ضبط

- مقدار `RECORDINGS_DIR` پیش از استفاده به یک مسیر مطلق و canonical تبدیل می‌شود. مسیر نسبی نسبت به پوشه `backend/` همین checkout تفسیر می‌شود، نه نسبت به Current Working Directory فرایند.
- فایل `backend/.env` به‌صورت صریح از محل خود Backend بارگذاری می‌شود؛ بنابراین اجرای Uvicorn یا ممیزی از مسیر کاری دیگری، تنظیمات را به‌اشتباه از پوشه جاری جست‌وجو نمی‌کند.
- اگر چند Worktree یا چند instance از یک دیتابیس استفاده می‌کنند، همه آن‌ها باید دقیقاً یک مقدار مطلق و مشترک برای `RECORDINGS_DIR` داشته باشند. در محیط محلی این مقدار را در فایل `.env` هر Worktree تنظیم کنید؛ در استقرار کانتینری همان volume مشترک را در همان مسیر mount کنید.
- در Production، تنظیم صریح مسیر مطلق الزامی است. مسیر نسبی برای استقرار Production پذیرفته نمی‌شود.
- تغییر مسیر به‌تنهایی فایل‌های قبلی را منتقل نمی‌کند. پیش از تغییر مسیر یک محیط دارای داده، باید فایل‌های موجود با برنامه‌ریزی و توقف نوشتن، به مسیر مشترک منتقل شوند. این تغییر کد هیچ فایلی را جابه‌جا یا حذف نمی‌کند.

## AI و گزارش

AI اختیاری است و نبود Provider نباید جریان اصلی آزمون را مختل کند.

1. خلاصه رخداد: مدل فقط نوع رخداد، زمان تهران و مدت را دریافت می‌کند. پاسخ مدل نباید حکم تقلب یا علت‌تراشی ارائه کند؛ خروجی ناامن کنار گذاشته می‌شود.
2. پرسش گزارشی: فقط چهار دسته پشتیبانی می‌شود: شمارش وضعیت‌ها، آمار نمره، بیشترین رخداد و ضبط ناقص. محاسبه عددی در Backend انجام می‌شود و مدل فقط می‌تواند متن نتیجه را صورت‌بندی کند؛ در صورت خطا، متن ثابت فارسی استفاده می‌شود.

AI ابزار کمکی برای مرور اطلاعات است، نه ارزیاب مستقل یا تصمیم‌گیر استخدامی.

 
## HR Investigator Agent (Spec 08)

- Code lives in `app/services/agent/`; endpoint: `POST /api/v1/hr/agent/investigate`.
- **Loop:** Plan → Act → Observe → optional Replan → Finish. Tool calls are capped at eight; the runner fails closed for an unknown tool.
- **Tools:** `filter_attempts`, `top_by_events`, `score_stats`, `attempt_timeline` and `intersect`. They are pure read-only functions over one exam snapshot.
- **Planner:** current planner is `RuleBasedPlanner`; no LLM or network call selects tools. API and UI disclose this explicitly.
- **Data boundary:** snapshot excludes question/answer/option/key text and event metadata. Candidate name is included only for display to the authenticated owning HR user. No data leaves the service. Any future LLM planner must receive a separately minimized payload with no name, email, phone, question text, answer text, option text, key, image or recording.
- **Output:** Persian template summary, evidence rows and a fixed human-review disclaimer. It never writes an HR decision or declares cheating.
- **Scale:** current snapshot loads all attempts/events for the selected exam into memory. For larger exams, add bounded pagination/aggregation and an explicit resource limit before production use.
