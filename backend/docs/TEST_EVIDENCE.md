# شواهد اعتبارسنجی نسخه اُکالا

این سند نوع شواهد و محدودیت هر نتیجه را جدا می‌کند. تست خودکار Backend، تست مرورگر و تست بار جایگزین یکدیگر نیستند.

## ۱. آخرین main که پیش از ممیزی تأیید شد

- Commit: `bbd77162d32067bdf5fe5cc41ca404a219f59b55` (ادغام PR #48، پس از PR #46).
- Backend CI: موفق، PR Run ID `49118430000`.
- Frontend CI: موفق، PR Run ID `49118429931`.
- Backend workflow شامل pytest روی PostgreSQL 16 و compileall است.
- Frontend workflow شامل نصب وابستگی‌ها، TypeScript check و Next.js production build است.

**مهم:** این CI مربوط به Commit اصلی `main` است. PRهای سخت‌سازی Storage و S3 در شاخه‌های Draft جداگانه هستند و هنوز جزو `main` نیستند.

## ۲. شواهد دستی تأییدشده توسط کاربر

در محیط توسعه محلی Windows و مرورگر کاربر، موارد زیر در گفتگو با خروجی یا تأیید صریح ثبت شده‌اند:

- ساخت و انتشار آزمون و جلوگیری از انتشار بدون سؤال معتبر.
- مدیریت سؤال/گزینه/تصویر و مدیریت داوطلب و لینک دعوت.
- تطبیق هم‌زمان ایمیل و تلفن ثبت‌شده.
- مشاهده صفحه رد مرورگر ناسازگار.
- اجرای Skip سؤال.
- ارسال ناقص آزمون و صفرشدن سؤال بی‌پاسخ.
- رخداد Idle با آستانه ۱۸۰ ثانیه و مشاهده IDLE_STARTED/IDLE_ENDED در پرونده HR.
- لغو آزمون و حفظ تلاش‌های پایانی، نمره و تصمیم HR.
- جلوگیری از بازگردانی آزمون منتشرشده پس از شروع تلاش و نمایش خطای فارسی.
- فیلترهای وضعیت، کامل‌بودن ضبط و تصمیم HR، شامل ترکیب فیلترها.
- پخش inline ضبط دوربین و صفحه.
- دانلود Excel.
- اجرای retention dry run بدون خطا و با صفر رکورد واجد شرایط.

این موارد فقط همان سناریوهای مشخص‌شده را ثابت می‌کنند. برای مثال مشاهده صفحه رد مرورگر، اثبات Network Panel نیست.

## ۳. تست بار تاریخی Backend محلی

اجرای ثبت‌شده: `LoadTest 20261211-152815`.

- ۲۰ تلاش ساخته شد.
- هر ۲۰ تلاش پاسخ‌ها را ذخیره و Submitted شدند.
- تعداد پاسخ‌ها: ۱۰۰.
- وضعیت ضبط در داده تست COMPLETE گزارش شد.
- PUT answers: p50 = 85.0ms، p95 = 133.0ms، max = 226.3ms.
- خطای ناخواسته گزارش نشد.

**محدودیت حیاتی:** بایت‌های ضبط ساختگی بودند. این اجرا صحت فایل ویدئویی واقعی، پخش فایل یا ۲۰ ضبط هم‌زمان واقعی را اثبات نمی‌کند.

## ۴. Smoke Test تاریخی

اجرای ثبت‌شده: `LoadTest 20261212-060252`.

- اجرای کوتاه: ۱۴ معیار از ۱۴ معیار PASS.
- سناریوهای Pause، رد پاسخ با RECORDING_PAUSED، محاسبه server-side وقفه، Resume، نشست هم‌زمان و Excel پوشش داده شدند.
- مرحله بار: ۲۰ از ۲۰ تلاش Submitted و پاسخ‌ها ذخیره شدند.
- اجرای جداگانه `--smoke --long`: ۱۸ از ۱۸ معیار PASS، شامل انتقال به INTERRUPTED پس از پنجره ۱۲۰ ثانیه.

این‌ها اجراهای محلی تاریخی‌اند و معادل تست زیرساخت Production نیستند.

## ۵. تست دستی بازیابی ضبط

در محیط توسعه محلی:
1. Upload ضبط با DevTools Request Blocking مسدود شد.
2. پس از برداشتن Block، Retry انجام شد.
3. Upload و Complete موفق شدند.
4. ضبط دوربین و صفحه COMPLETE شدند و در پنل HR پخش شدند.
5. محتوای فایل بازه قبل و بعد از قطعی آپلود را پوشش می‌داد.

این تست مسیر retry را تأیید می‌کند، نه بازیابی پس از Restart سرور یا ظرفیت چند داوطلب هم‌زمان.

## ۶. شواهد Excel و FR-28

کد فعلی `backend/app/services/excel_export.py` تمام گروه‌های ستون FR-28 را تولید می‌کند:
- شناسه آزمون و تلاش، مشخصات داوطلب و تماس، وضعیت، شروع/پایان، مدت خالص، نمره و بیشینه؛
- یک ستون مستقل برای هر سؤال با شناسه سؤال ثابت و مرتب‌سازی مستقل از ترتیب تصادفی تلاش؛
- تعداد و جزئیات رخداد، وضعیت ضبط، مدت قطعی ضبط و تصمیم HR.

تست‌های واحد `backend/tests/test_excel_export.py` تبدیل زمان تهران، شناسه‌ها، وضعیت‌های خالی، ترتیب ستون سؤال، رخدادها، حذف metadata، مدت وقفه و خروجی Workbook را پوشش می‌دهند. دانلود دستی توسط کاربر موفق بوده است.

بنابراین ارزیابی قبلی که FR-28 را ناقص دانسته بود، اصلاح می‌شود: **FR-28 در کد فعلی پیاده‌سازی شده است.**

## ۷. Retention و NFR-09

پیش از تغییر جدید:
- سرویس و CLI ۹۰روزه وجود داشت.
- Dry Run کاربر موفق بود، اما هیچ آزمون داده واجد شرایطی پیدا نکرد.
- PostgreSQL CI مسیر Apply را برای حذف پاسخ، رخداد، ضبط و فایل/قطعات، ناشناس‌سازی نام و حذف اطلاعات تماس، ابطال توکن و حفظ نمره/تصمیم بررسی می‌کرد.

در شاخه ممیزی فعلی دامنه پاک‌سازی گسترش یافته است:
- حذف AttemptQuestion snapshots؛
- پاک‌سازی زمان‌های شروع/پایان/deadline، session fields، consent/preflight و recording status؛
- حفظ شناسه تلاش، status، score/max_score و آخرین HRDecision.

تست‌های PostgreSQL این تغییر در CI شاخه ممیزی اجرا شده‌اند. Scheduler روزانه، گزارش اجرا و هشدار شکست همچنان گپ عملیاتی‌اند. تصاویر سؤال/گزینه طبق تصمیم محصولی تأییدشده، دارایی محتوایی آزمون‌اند و از Retention ۹۰روزه مستثنا هستند.

## ۸. مواردی که هنوز شواهد محیطی لازم دارند

1. Network Panel: پیش از رد مرورگر هیچ اطلاعات دعوت‌نامه‌ای دریافت نشود.
2. Chrome و Edge پایدار: مسیر موفق preflight، دوربین و اشتراک صفحه.
3. AC-09: ثبت نهایی از اولین، میانی و آخرین سؤال.
4. AC-04/05: رد رضایت و رد جداگانه مجوز دوربین/صفحه.
5. AC-07/08: ترتیب سؤال بین دو تلاش، ورود مجدد و رد نشست دوم.
6. NFR-05: ۲۰ ضبط واقعی هم‌زمان، playable یا صریحاً incomplete.
7. بازیابی پس از Restart سرور و Backup/Restore.
8. Retention: اجرای روی داده آزمایشی منقضی‌شده در محیط هدف پس از تأیید دامنه حذف؛ سپس فعال‌سازی Scheduler و مانیتورینگ.

## ۹. اجرای تست‌ها

از پوشه backend:
~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q app tests
~~~

از پوشه frontend:
~~~powershell
npm.cmd ci
npx.cmd --no-install tsc --noEmit
npm.cmd run build
~~~

برای Load/Smoke:
~~~powershell
.\.venv\Scripts\python.exe scripts/load_test.py
.\.venv\Scripts\python.exe scripts/load_test.py --smoke
.\.venv\Scripts\python.exe scripts/load_test.py --smoke --long
~~~



## ۱۰. شواهد شاخه‌های Storage (هنوز ادغام‌نشده)

این PRها به‌صورت زنجیره‌ای و Draft ساخته شده‌اند؛ هیچ‌کدام هنوز در `main` ادغام نشده‌اند.

### PR #49: Storage Hardening
- Backend CI روی آخرین head آن موفق شد: Run ID `49120053718`.
- Frontend CI روی آخرین head آن موفق شد: Run ID `49120053683`.
- پوشش: مسیر مطلق تصاویر/ضبط‌ها، پاک‌سازی فایل موقت، Storage Audit تصاویر و تست حفظ تصویر در Retention.
- این شواهد به فایل‌ها/دیتابیس محلی کاربر دسترسی نداشته‌اند.

### PR #50: Storage Adapter
- Backend CI موفق: Run ID `49120817696`، تعداد ۳۲۸ تست موفق.
- Frontend CI موفق: Run ID `49120817751`، TypeScript و production build موفق.
- پوشش: LocalFilesystemStorage، قرارداد StorageBackend، مسیرهای Candidate/HR/Retention و تحویل تصویر با حفظ URLهای فعلی.

### PR #51: S3-compatible adapter و migration utility
- S3 adapter هم با Fake S3 و هم با یک S3-compatible server واقعی (PGSTY Silo، فورک جامعه‌محور MinIO) تست می‌شود.
- تست یکپارچه واقعی، chunk retry/conflict، assembly، presigned redirect، HTTP Range، تصویر، conditional no-overwrite، SHA-256 verification و حذف versioned objects را پوشش می‌دهد.
- migration utility به‌صورت Dry Run پیش‌فرض طراحی شده، DB reference preflight، idempotent no-overwrite و read-back SHA-256 دارد؛ `--apply` نیازمند `--confirm-quiesced` است.
- **هیچ فایل محلی کاربر، دیتابیس محلی یا Bucket مقصدی برای این PR مهاجرت داده نشده است.**
- آخرین head کد و تست PR #51: `b263d3226db231ef57d4cc5831fb2e7b4544526d`.
- Backend PR CI: موفق، Run ID `49124497792`؛ اجرای pytest: **۳۶۳ passed**، سپس compileall موفق.
- Frontend PR CI: موفق، Run ID `49124497703`؛ TypeScript و Next.js production build موفق.
- Push CI همان head نیز موفق است: Backend `49124491234` و Frontend `49124491191`.
- Silo یک پیاده‌سازی S3-compatible واقعی است، اما این آزمون به‌معنای تأیید AWS S3، Cloudflare R2 یا Provider نهایی نیست.
- پیش از انتخاب Provider باید endpoint واقعی مقصد، IAM، CORS/Range، signed URL، versioning، lifecycle، backup/restore و آزمون مرورگر در محیط هدف بررسی شوند.


## ۱۱. PR #52: زمان‌بندی نگهداری و Runbookهای عملیاتی (هنوز ادغام‌نشده)

- آخرین head کد و تست PR #52: `f6895ae4f347b68ca2469422fa3f6f31f4a6b9bc`.
- Backend Push CI: موفق، Run ID `49125343599`؛ **۳۶۷ passed**، سپس compileall موفق.
- Backend PR CI: موفق، Run ID `49125347995`؛ **۳۶۷ passed**، سپس compileall موفق.
- Frontend Push CI: موفق، Run ID `49125343639`؛ TypeScript و production build موفق.
- Frontend PR CI: موفق، Run ID `49125347988`؛ TypeScript و production build موفق.
- تست‌های جدید: CLI پاک‌سازی فایل موقت در حالت Dry Run و Apply، رد سن نامعتبر، و idempotency در Abort هم‌زمان Multipart.
- systemd timerها و Runbookهای Retention/Backup/Restore صرفاً Template هستند؛ در هیچ محیط مقصدی نصب/فعال نشده‌اند و Backup/Restore واقعی اجرا نشده است.
- **هیچ دیتابیس محلی، فایل محلی، Bucket واقعی یا داده داوطلبی برای این PR تغییر نکرده است.**


## ۱۲. PR #56: انقضای دوره‌ای تلاش و اصلاح فیلترهای HR (در انتظار CI)

- سرویس `app/services/attempt_expiry.py` فقط تلاش‌های `IN_PROGRESS` را که deadline سرورشان گذشته یا وقفه ضبط آن‌ها از ۱۲۰ ثانیه عبور کرده انتخاب می‌کند.
- هر تغییر وضعیت با `expire_if_needed` و قفل ردیف دوباره بررسی می‌شود؛ رقابت با Resume/Submit نباید وضعیت را از روی snapshot قدیمی تغییر دهد.
- CLI `scripts.expire_due_attempts` به‌صورت Dry Run پیش‌فرض است و فقط با `--apply` تغییر وضعیت می‌دهد.
- فهرست HR پیش از اعمال فیلتر وضعیت، تلاش‌های due متعلق به HR/آزمون را نهایی می‌کند؛ Dashboard Summary نیز پیش از شمارش تلاش‌ها را به‌روز می‌کند.
- دو تست واحد برای Dry Run و Apply اضافه شده‌اند.
- دو تست PostgreSQL برای نمایش تلاش منقضی در فیلتر TIMED_OUT، حذف آن از IN_PROGRESS، به‌روزرسانی Dashboard و تبدیل Pause بیش از ۱۲۰ ثانیه به INTERRUPTED اضافه شده‌اند. این تست‌ها به `TEST_POSTGRES_URL` نیاز دارند.
- systemd service/timer مرجع با اجرای تقریباً یک‌دقیقه‌ای اضافه شده است؛ در محیط مقصد نصب/فعال نشده است.
- Backend Push run `49209637319`: موفق؛ `371 passed, 2 warnings` در ۹٫۳۷ ثانیه و `compileall` موفق.
- Backend PR run `49209674022`: موفق؛ `371 passed, 2 warnings` در ۱۴٫۷۳ ثانیه و `compileall` موفق.
- Frontend PR run `49209674042`: موفق؛ TypeScript check و Next.js production build موفق.
- این شواهد CI، صحت منطق و تست PostgreSQL در CI را تأیید می‌کنند؛ نصب systemd timer یا رفتار آن در زیرساخت مقصد را اثبات نمی‌کنند.
- هیچ دیتابیس محلی/عملیاتی یا داده داوطلبی تغییر نکرده است.
