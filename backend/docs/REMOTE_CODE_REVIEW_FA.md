# گزارش بازبینی ایستای کد و زنجیره PRهای اُکالا

**تاریخ:** ۱۴ دسامبر ۲۰۲۶  
**دامنه:** PRهای #49 تا #57، با تمرکز بر Storage، S3-compatible، عملیات، انقضای تلاش و بسته آزمون پذیرش.  
**روش:** بررسی read-only کد، patchها، فایل‌های پیکربندی، Runbookها، ساختار شاخه‌ها و وضعیت CI از GitHub.  
**محدودیت:** این گزارش اجرای محلی، مرورگر، Docker، Silo، PostgreSQL، Provider واقعی یا داده عملیاتی را ادعا نمی‌کند.

## ۱. نتیجه مدیریتی

- در کدهای بررسی‌شده، نقص قطعی P0 که با شواهد ایستای فعلی توجیه‌کننده توقف یا تغییر فوری کد باشد، تأیید نشد.
- مسیر Storage از نظر طراحی کلی منسجم است: قرارداد backend، آداپتور Local، آداپتور S3، chunkهای مستقل، مونتاژ نهایی WebM، URL امضاشده و حذف version-aware.
- PR #53 باید به‌عنوان شاخه موازی استقرار Silo در برنامه ادغام/اعتبارسنجی دیده شود؛ این PR در ancestry شاخه‌های #54 تا #57 قرار ندارد.
- تمام CIهای PRهای #49 تا #57 در آخرین headهای بررسی‌شده موفق‌اند. این موفقیت، تست Provider واقعی یا عملیات Production را اثبات نمی‌کند.
- موارد عملیاتی مهم همچنان Deferred هستند: smoke test Provider منتخب، بار واقعی ضبط، backup/restore، فعال‌سازی timerها، تصمیم محرمانگی تصاویر، حقوقی و کنترل‌های Production.

## ۲. توپولوژی واقعی شاخه‌ها

زنجیره اصلی:
#49 → #50 → #51 → #52

پس از #52 دو مسیر منشعب شده‌اند:
- شاخه استقرار Silo: **PR #53**، base = شاخه PR #52، مستقل از مسیر مستندات بعدی.
- شاخه تحویل و ممیزی: **PR #54 → #55 → #56 → #57**، که از شاخه PR #52 آغاز شده است.

بنابراین PR #53 نه ادغام شده و نه داخل تاریخچه PRهای #54 تا #57 است. در صورت تصمیم به ادغام، پس از تثبیت #52 باید اثر ادغام #53 و سپس مسیر #54 تا #57 جداگانه بررسی شود. هیچ‌یک از PRها در این بازبینی Merge نشده‌اند و main نباید بدون تأیید صریح تغییر کند.

## ۳. وضعیت CI روی headهای بررسی‌شده

| PR | Head | Backend | Frontend | بررسی اختصاصی |
|---|---|---|---|---|
| #49 | 254f158 | موفق | موفق | - |
| #50 | 4fc0a6f | موفق | موفق | - |
| #51 | d57b184 | موفق | موفق | S3 integration test در head کد قبلی این PR نیز طبق شواهد PR موفق بوده است |
| #52 | 944ab05 | موفق | موفق | - |
| #53 | 1519c06 | موفق | موفق | Silo deployment config validation موفق |
| #54 | b52795e | موفق | موفق | - |
| #55 | 0f6a7c6 | موفق | موفق | - |
| #56 | 3bf9a8c | موفق | موفق | - |
| #57 | efb8809 | موفق | موفق | - |

توجه: PRهای مستنداتی نیز CI نرم‌افزار را اجرا می‌کنند، اما موفقیت آن‌ها جایگزین پذیرش دستی نیست. در PR #53، workflow اختصاصی Compose/JSON/Caddyfile/loopback را اعتبارسنجی می‌کند؛ سرویس Silo را در محیط مقصد deploy یا runtime smoke-test نمی‌کند.

## ۴. یافته‌های بازبینی کد

### CR-01 | پاک‌سازی chunkهای باقی‌مانده پس از تکمیل ضبط، فقط best-effort است

**شدت:** P2 / Operational hygiene  
**فایل‌ها:** backend/app/api/routes/candidate.py، backend/app/services/s3_storage.py، backend/app/services/storage_audit.py

در مسیر تکمیل ضبط، ابتدا وضعیت Recording به COMPLETE در DB commit می‌شود و سپس chunkهای موقت پاک می‌شوند. اگر پاک‌سازی پس از commit با خطای موقت شبکه/Storage شکست بخورد، درخواست ممکن است خطا برگرداند، اما Recording از قبل COMPLETE شده است. درخواست مجدد complete به دلیل وضعیت غیر RECORDING، صرفاً رکورد کامل را برمی‌گرداند و پاک‌سازی chunk را دوباره اجرا نمی‌کند.

Storage Audit این chunkهای باقی‌مانده را به‌عنوان stale chunk directory/prefix تشخیص می‌دهد، اما Job پاک‌سازی دوره‌ای فعلی فقط فایل‌های temp و incomplete multipart را هدف می‌گیرد و stale chunkهای مربوط به Recordingهای COMPLETE را پاک نمی‌کند.

**اثر:** فایل نهایی سالم می‌ماند و داده از بین نمی‌رود، اما chunkهای تکراری می‌توانند بدون نیاز تا retention باقی بمانند و فضای ذخیره‌سازی مصرف کنند.

**اقدام پیشنهادی:** در یک تغییر مستقل، پاک‌سازی idempotent chunkهای مربوط به Recordingهای COMPLETE را اضافه کنید. انتخاب امن: Job ابتدا از DB فقط Recordingهای COMPLETE با final object موجود را پیدا کند، سپس prefix chunk همان recording را حذف کند. برای Recordingهای INCOMPLETE/RECORDING نباید حذف خودکار انجام شود. حذف باید با شمارنده و گزارش audit قابل مشاهده باشد.

**وضعیت:** نیازمند اصلاح کد در صورت تأیید مالک محصول/تیم؛ هنوز هیچ تغییری اعمال نشده است.

### CR-02 | Migration به S3 نیازمند پنجره quiescence و کنترل تغییرات هم‌زمان است

**شدت:** P1 / Migration safety  
**فایل:** backend/scripts/migrate_local_storage_to_s3.py

اسکریپت Migration منبع را حفظ می‌کند، dry-run پیش‌فرض دارد و برای هر object مقصد SHA-256 را بررسی می‌کند. با این حال، در خود اسکریپت قفل سراسری یا سازوکار snapshot وجود ندارد که مانع تغییر فایل‌های chunk یا final در حین جمع‌آوری manifest و انتقال شود.

Runbookها هماهنگی backup و عدم اجرای migration هم‌زمان با retention را یادآوری می‌کنند، اما قبل از اجرای واقعی باید علاوه بر retention، upload/complete و هر API writer نیز در maintenance window متوقف یا منبع به snapshot ثابت تبدیل شود. در غیر این صورت، manifest و داده مقصد ممکن است نماینده یک نقطه زمانی یکسان نباشند.

**اقدام پیشنهادی:** پیش از اجرای Migration واقعی:
1. ورود داوطلب و upload را در maintenance window متوقف کنید یا snapshot سازگار filesystem بگیرید.
2. مطمئن شوید retention و cleanup در همان بازه اجرا نمی‌شوند.
3. dry-run و manifest/checksum را ذخیره کنید.
4. apply را اجرا کنید و audit مقصد را بدون حذف source انجام دهید.
5. فقط پس از playback، backup و restore موفق، برای حذف source تصمیم رسمی بگیرید.

**وضعیت:** گپ رویه‌ای/عملیاتی؛ فعلاً نیازی به تغییر اسکریپت نیست مگر اینکه تیم بخواهد migration را بدون maintenance window پشتیبانی کند.

### CR-03 | Workflow اختصاصی PR #53 فقط پیکربندی را validate می‌کند، نه runtime Silo

**شدت:** P1 / Deployment acceptance  
**فایل‌ها:** .github/workflows/silo-deployment.yml، backend/deploy/silo/

Workflow بررسی می‌کند Compose قابل parse باشد، policy و CORS JSON معتبر باشند، Caddyfile syntax درست داشته باشد و S3 API فقط روی loopback bind شود. این موارد مفیدند، اما موارد زیر را ثابت نمی‌کنند:
- image tag در registry قابل دریافت و startup واقعی موفق است؛
- دستور startup و health endpoint روی همان release درست کار می‌کند؛
- volume با UID/GID واقعی container قابل نوشتن است؛
- ساخت bucket، ساخت user/policy و CORS روی Silo runtime موفق است؛
- Caddy، Host و query string امضاشده را بدون تغییر عبور می‌دهند؛
- Signed URL از شبکه مرورگر واقعی و Range/206 کار می‌کند؛
- داده پس از restart باقی می‌ماند.

**اقدام لازم:** اجرای Silo deployment smoke test در محیط staging/میزبان آزمایشی و ثبت شواهد در دفتر آزمون معوق. CI config validation را نباید «Silo deployment tested» نامید.

### CR-04 | دسترسی تصاویر آزمون در هر دو آداپتور همچنان URL-based و عمومی است

**شدت:** P0 decision gate، نه نقص جدید کد  
**فایل‌ها:** backend/app/api/routes/uploads.py، backend/app/services/storage.py، backend/app/services/s3_storage.py

Endpoint برنامه برای /uploads/{filename} احراز هویت یا مجوز آزمون/تلاش اعمال نمی‌کند. در S3 mode نیز Backend یک signed URL کوتاه‌عمر صادر می‌کند، اما هرکس به URL برنامه دسترسی داشته باشد می‌تواند آن را دریافت کند. این رفتار با مدل قبلی StaticFiles هم‌راستاست، ولی اگر محتوای سؤال باید محرمانه بماند، کافی نیست.

**اقدام لازم:** تصمیم رسمی Okala درباره سطح محرمانگی تصاویر. اگر محرمانگی لازم است، endpoint مجوزمحور باید بررسی کند HR مالک آزمون است یا داوطلب در تلاش مجاز همان آزمون قرار دارد و سپس URL کوتاه‌عمر صادر کند. تغییر رفتار فعلی بدون تصمیم محصول انجام نشود.

### CR-05 | Retention، Storage Audit و Scheduler از نظر مسئولیت تفکیک شده‌اند، اما alerting واقعی وجود ندارد

**شدت:** P0 قبل از داده واقعی  
**فایل‌ها:** systemd templates و runbookها در PR #52

Templateهای systemd به‌درستی از jobهای مستقل برای retention، temp cleanup و audit استفاده می‌کنند. با این حال، واحدها فقط خروجی را به journald می‌فرستند. اتصال به سامانه alert، مالک on-call، و معیار escalation در مخزن پیکربندی نشده‌اند.

**اقدام لازم:** در محیط Okala، خروجی non-zero، شکست timer، رشد stale artifacts و کمبود فضای دیسک باید به سامانه مانیتورینگ/هشدار موجود متصل شود. فعال‌بودن timer بدون مشاهده و پاسخ به failure کافی نیست.

### CR-06 | انقضای تلاش‌ها با قفل ردیفی و تست‌های DB پوشش داده شده است

**شدت:** بدون نقص قطعی در بررسی ایستا  
**فایل‌ها:** attempt_expiry.py، core.py، hr_review.py

Service ابتدا تلاش‌های واجد شرایط را پیدا می‌کند و سپس expire_if_needed وضعیت را زیر row lock دوباره بررسی می‌کند. این الگو در برابر race با resume/submit مناسب است. HR filters و Dashboard قبل از query وضعیت، due attempts را finalize می‌کنند. CI شامل تست‌های PostgreSQL برای فیلتر TIMED_OUT، شمارش Dashboard و pause منقضی‌شده است.

**محدودیت باقی‌مانده:** Timer یک‌دقیقه‌ای فقط template است؛ در محیط مقصد نصب/فعال نشده و آزمون چند worker واقعی انجام نشده است. هنگام بازگشت دسترسی باید timer و رفتار عملیاتی آن بررسی شود.

## ۵. ارزیابی PR #53 و سیاست استقرار Silo

- Image tag pin شده و latest استفاده نشده است.
- S3 API روی loopback میزبان bind شده و Console در Compose publish نشده است.
- Caddy نمونه TLS ارائه می‌کند و تنظیمات Range/headers در راهنما توضیح داده شده‌اند.
- Bucket و application policy جدا از root credentials در نظر گرفته شده‌اند.
- Source code هیچ secret واقعی یا hostname واقعی ندارد.
- با این وجود، PGSTY Silo فقط یک پیاده‌سازی S3-compatible برای تست است. این انتخاب، تصمیم نهایی Provider برای Okala نیست و تست آن گواهی سازگاری Providerهای دیگر محسوب نمی‌شود.

## ۶. کارهای اصلاحی/آزمون معوق

| شناسه | اقدام | مالک/وابستگی | وضعیت |
|---|---|---|---|
| CR-01 | cleanup idempotent chunkهای Recordingهای COMPLETE | تیم توسعه | پیشنهاد اصلاح |
| CR-02 | اجرای Migration فقط با writerهای متوقف یا snapshot ثابت | عملیات + تیم توسعه | Deferred |
| CR-03 | Silo runtime smoke test، TLS، Range، restart و persistence | Okala + تیم توسعه | Deferred |
| CR-04 | تصمیم محرمانگی تصاویر و در صورت نیاز طراحی auth | مالک محصول/امنیت Okala | Awaiting decision |
| CR-05 | اتصال timer/audit به alerting و owner | عملیات Okala | Deferred |
| CR-06 | نصب timer expiry و تست چند worker | عملیات Okala | Deferred |

## ۷. نتیجه نهایی

بازبینی ایستای این مرحله نشان می‌دهد PRهای Storage و Operations از نظر معماری و تست خودکار در وضعیت امیدوارکننده‌ای هستند، اما هنوز نباید آن‌ها را Production-ready اعلام کرد. مهم‌ترین کارهای باقی‌مانده، عملیات و پذیرش محیط مقصد هستند. یک بهبود محدود برای جلوگیری از باقی‌ماندن chunkهای پس از تکمیل ضبط نیز پیشنهاد شده است.

در زمان بازبینی اولیه این گزارش، هیچ‌یک از PRهای مورد بررسی Merge نشده بود. وضعیت بعدی مخزن در الحاقیه زیر ثبت شده است. این گزارش همچنان بازبینی ایستا است و هیچ محیط محلی/عملیاتی یا داده داوطلبی برای آن استفاده نشده و هیچ عملیات حذف/مهاجرت انجام نشده است.


---

## الحاقیه وضعیت پس از ادغام PRهای #49 تا #57

- PRهای #49 تا #57 در main ادغام شده‌اند. Commit فعلی main پس از PR #57 برابر `80e8528c10e24c90f7f9eef3c699e4c36b0468e9` است.
- PR #56 اصلاح انقضای تلاش‌های آفلاین و ترتیب فیلترهای HR/Dashboard را اضافه کرده است. CI روی head بازپایه‌گذاری‌شده موفق بوده؛ systemd timer هنوز در محیط مقصد نصب یا فعال نشده است.
- PR #58 همین گزارش بازبینی ایستا را برای ثبت یافته‌ها و ریسک‌های باقی‌مانده ارائه می‌کند؛ محتوای اصلی آن snapshot بازبینی اولیه را حفظ می‌کند.
- CR-01، پاک‌سازی Chunkهای باقی‌مانده پس از COMPLETE، در PR #59 پیاده‌سازی شده است: پیمایش صفحه‌ای، بررسی وجود فایل نهایی، Dry Run پیش‌فرض و حذف فقط پس از تأیید وجود فایل نهایی. PR #59 هنوز باید روی main فعلی بازپایه‌گذاری و CI آن تأیید شود.
- CR-02 همچنان نیازمند توقف نویسنده‌ها یا snapshot ثابت هنگام Migration است؛ ابزار مهاجرت به‌تنهایی قفل سراسری Writerها ایجاد نمی‌کند.
- CR-03 / OPS-17 همچنان نیازمند اجرای واقعی Silo در staging و آزمون TLS، Signed URL، CORS، Range/206 و persistence پس از restart است. CI پیکربندی، runtime deployment را اثبات نمی‌کند.
- CR-04: محرمانگی URL تصاویر سؤال/گزینه تصمیم مالک محصول/امنیت اُکالا است و نباید بدون تصمیم محصولی تغییر کند.
- CR-05: اتصال timerها، Storage Audit و هشدار ظرفیت/شکست به سامانه مانیتورینگ و تعیین on-call در محیط مقصد لازم است.
- CR-06: Timer انقضای تلاش نیز Template است؛ نصب، فعال‌سازی، پایش و آزمون چند worker در مقصد باقی است.
- این الحاقیه هیچ‌یک از گپ‌های محیطی یا تصمیم‌های متعلق به اُکالا را Pass اعلام نمی‌کند.
