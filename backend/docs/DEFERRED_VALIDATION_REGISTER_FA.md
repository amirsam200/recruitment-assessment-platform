# دفتر ثبت آزمون‌های معوق محیط محلی و پذیرش اُکالا

**نسخه:** 1.0 | **تاریخ:** ۱۴ دسامبر ۲۰۲۶  
**وضعیت:** فهرست پیگیری؛ موارد زیر به‌عنوان اجرای تازه یا Pass ثبت نشده‌اند.

## ۱. قاعده استفاده

این سند فهرست مرجع آزمون‌هایی است که به دسترسی محلی، مرورگر، Docker/PostgreSQL، محیط پذیرش یا زیرساخت واقعی اُکالا نیاز دارند. تا زمان فراهم‌شدن دسترسی، موارد در وضعیت Deferred / Not Run باقی می‌مانند.

- فقط محیط محلی یا پذیرش با داده ساختگی؛ هرگز داده واقعی داوطلب.
- برای هر آزمون، commit، محیط، تاریخ/ساعت، مرورگر، نتیجه و شواهد ثبت شود.
- نتیجه‌ها: Pass، Fail، Blocked، Deferred یا N/A.
- در صورت تغییر کد، فقط آزمون مرتبط و رگرسیون وابسته تکرار شود.
- هیچ retention apply، پاک‌سازی فایل یا تست بار روی داده واقعی انجام نشود.

## ۲. آزمون‌های پذیرش مرورگر و جریان داوطلب

جزئیات گام‌به‌گام AC-02/04/05/07/08/09 در سند ACCEPTANCE_TEST_PACK_FA.md است.

| شناسه | آزمون معوق | شواهد لازم | وضعیت |
|---|---|---|---|
| MAN-01 / AC-02 | عدم دریافت/افشای سؤال قبل از زمان مجاز و شروع | Network/HAR پاک‌سازی‌شده، پاسخ API قبل/بعد | Deferred |
| MAN-02 / AC-04 | رد رضایت مانع شروع آزمون و ضبط شود | UI، Network، وضعیت Attempt | Deferred |
| MAN-03 / AC-05 | رد مجوز دوربین مانع شروع شود | Permission prompt و UI | Deferred |
| MAN-04 / AC-05 | رد اشتراک صفحه مانع شروع شود | Permission prompt و UI | Deferred |
| MAN-05 / AC-05 | پذیرش هر دو مجوز دروازه آمادگی را تکمیل کند | UI و وضعیت ضبط دوربین/صفحه | Deferred |
| MAN-06 / AC-05 | میکروفون درخواست یا ضبط نشود | Permission promptها، Network، وضعیت ضبط | Deferred |
| MAN-07 / AC-07 | ترتیب سؤال در همان تلاش پس از Refresh/ورود مجدد ثابت بماند | ترتیب قبل/بعد و Attempt ID | Deferred |
| MAN-08 / AC-07 | snapshot تلاش مستقل ساخته شود و گزینه‌ها در همان تلاش ثابت باشند | ترتیب سؤال/گزینه دو یا سه تلاش | Deferred |
| MAN-09 / AC-08 | ورود مجدد همان تلاش و پاسخ‌ها را بازیابی کند | Attempt ID و پاسخ‌ها قبل/بعد | Deferred |
| MAN-10 / AC-08 | نشست دوم باعث تلاش یا ثبت پاسخ موازی ناسازگار نشود | دو مرورگر، Network و HR detail | Deferred |
| MAN-11 / AC-09 | ارسال نهایی از سؤال اول | Submit response و HR detail | Deferred |
| MAN-12 / AC-09 | ارسال نهایی از سؤال میانی با سؤال بی‌پاسخ | پاسخ‌ها و صفرشدن بی‌پاسخ | Deferred |
| MAN-13 / AC-09 | ارسال نهایی از آخرین سؤال | Submit response و HR detail | Deferred |
| MAN-14 / AC-09 | Timeout پاسخ‌ها را حفظ کند و در HR به‌روز شود | UI، فیلتر TIMED_OUT و Dashboard | Deferred |
| MAN-15 | مرورگر پایدار Chrome روی Windows | نسخه مرورگر و جریان کامل | Deferred |
| MAN-16 | مرورگر پایدار Edge روی Windows | نسخه مرورگر و جریان کامل | Deferred |
| MAN-17 | رد Beta/Dev/Canary/Nightly پیش از دریافت داده آزمون | Network/HAR برای اثبات نبود fetch سؤال | Deferred |
| MAN-18 | رفتار دوربین/صفحه در Refresh و بازیابی ضبط | Recording segments، eventها و playback | Deferred |
| MAN-19 | قطع و وصل شبکه و بازیابی در بازه ۱۲۰ ثانیه | Attempt status، ضبط، پاسخ‌ها و timeline | Deferred |
| MAN-20 | عبور از پنجره ۱۲۰ ثانیه و نتیجه Interrupted | وضعیت نهایی و ضبط‌ها | Deferred |
| MAN-21 | توقف Screen Share در میانه آزمون | UI، رخداد و وضعیت ضبط | Deferred |
| MAN-22 | پخش inline ضبط دوربین و صفحه در HR | playback هر دو منبع | قبلاً محلی موفق گزارش شده؛ فقط در صورت تغییر مرتبط رگرسیون شود |

### موارد قبلاً دستی بررسی‌شده، تکرار نشوند مگر با تغییر کد مرتبط
- ساخت آزمون، افزودن سؤال، انتشار و قفل انتشار بدون سؤال.
- احراز هویت داوطلب و تطبیق اطلاعات با روش‌های ثبت‌شده.
- رد مرورگر ناسازگار در UI.
- رد سؤال، ارسال ناقص و صفرشدن سؤال بی‌پاسخ.
- رخداد idle در سناریوی بررسی‌شده.
- لغو آزمون و جلوگیری از تغییر lifecycle غیرمجاز.
- فیلترهای HR.
- پخش inline ویدئوهای دوربین و صفحه.
- خروجی Excel و گزارش‌های قاعده‌محور در سناریوهای قبلی.
- CI/build و تست‌های خودکار؛ برای PR جدید CI همان PR ملاک است.

## ۳. آزمون‌های HR و قابلیت‌های فراتر از سند

| شناسه | آزمون | شواهد لازم | وضعیت |
|---|---|---|---|
| HR-01 | در صفحه گزارش‌ها روی آزمون ساختگی test_test هر prompt Investigator Agent جداگانه اجرا شود | مراحل Plan/Act/Observe/Finish و جدول Evidence | Deferred |
| HR-02 | لینک «بررسی پرونده» از Evidence باز شود | صفحه مقصد و تطبیق Attempt ID | Deferred |
| HR-03 | پرسش خارج از چهار intent مانند ارزیابی شخصیت، رد/راهنمایی شود | پیام UI و نبود نتیجه ساختگی | Deferred |
| HR-04 | دکمه‌های prompt نمونه مستقل اجرا شوند، نه متن ترکیبی | اجرای جداگانه هر دکمه | Deferred |
| HR-05 | Agent فقط شواهد ارائه کند و تصمیم استخدامی ننویسد | UI و HR decision قبل/بعد | Deferred |
| HR-06 | فیلتر تلاش‌ها و Dashboard پس از expiry به‌روز باشند | IN_PROGRESS، TIMED_OUT، INTERRUPTED | Deferred؛ PR #56 تست CI دارد، اجرای محیطی باقی است |
| HR-07 | دامنه و هم‌زمانی گزارش‌های قطعی پس از تغییر آزمون | پاسخ دیررس آزمون قبلی/خطای منقضی نباید نمایش داده شود؛ نتیجه باید عنوان آزمون مبدأ را نشان دهد | Deferred؛ سناریوهای HRR-01 تا HRR-05 در `REPORT_SCOPE_RACE_FIX_FA.md` |
| HR-08 | نمایش وضعیت تصمیم HR در شواهد ایجنت بازرس | تلاش بدون تصمیم «ثبت‌نشده» و تصمیم‌های ACCEPT/REJECT/NEEDS_REVIEW دقیقاً مطابق پرونده نمایش داده شوند | Deferred؛ سناریوهای IDT-01 تا IDT-05 در `INVESTIGATOR_DECISION_TRACEABILITY_FA.md` |
| HR-09 | جلوگیری از نمایش پاسخ دیررس پرونده قبلی در صفحه جزئیات تلاش | جابه‌جایی سریع بین دو Attempt، تولید خلاصه AI و ثبت تصمیم در زمان تغییر مسیر؛ داده و وضعیت فقط متعلق به Attempt جاری باشد | Deferred؛ سناریوهای HDR-01 تا HDR-05 در `HR_ATTEMPT_DETAIL_REQUEST_RACE_FIX_FA.md` |
| HR-10 | خروج از صف تصمیم‌ها و رقابت درخواست‌های فهرست تلاش‌ها | خروج از `pending-decisions` باید همه تلاش‌ها را نشان دهد؛ پاسخ دیررس به‌روزرسانی قدیمی نباید داده جدیدتر را بازنویسی کند | Deferred؛ سناریوهای HAQ-01 تا HAQ-04 در `HR_ATTEMPTS_QUEUE_STATE_FIX_FA.md` |
| CEX-01 تا CEX-05 | جلوگیری از بازنویسی وضعیت آزمون داوطلب با پاسخ دیررس polling | ثبت پاسخ، عبور، ارسال نهایی و جایگزینی نشست در حضور درخواست‌های هم‌زمان | Deferred؛ سناریوها در `CANDIDATE_ATTEMPT_REFRESH_RACE_FIX_FA.md` |
| CSR-01 تا CSR-04 | بازیابی ضبط پس از تکمیل ضبط و شکست درخواست ارسال نهایی | خطای Submit باید مسیر فعال‌سازی مجدد را نشان دهد؛ پاسخ ازدست‌رفته باید با وضعیت قطعی سرور تطبیق داده شود | Deferred؛ سناریوها در `CANDIDATE_SUBMIT_FAILURE_RECORDING_RECOVERY_FA.md` |

از اجرای seed script مربوط به Investigator Agent روی دیتابیس دارای داده خودداری شود، مگر با تأیید صریح و بررسی اثر آن.

## ۴. ضبط واقعی، بار و پایداری

| شناسه | آزمون | معیار/شواهد | وضعیت |
|---|---|---|---|
| REC-01 | ضبط واقعی هم‌زمان دوربین و صفحه | هر دو Recording کامل و قابل پخش | Deferred |
| REC-02 | ۲۰ داوطلب هم‌زمان با ضبط واقعی | latency، خطا، CPU/RAM، throughput و completeness | Deferred؛ P0 |
| REC-03 | بارگذاری chunk در شبکه ناپایدار | ترتیب chunk، checksum و عدم گم‌شدن/تکرار | Deferred |
| REC-04 | توقف/شروع مجدد ضبط و تکمیل segmentها | همه segmentها و playback نهایی | Deferred |
| REC-05 | قطع ناگهانی/Crash مرورگر | بازیابی یا وضعیت Interrupted مستند | Deferred |
| REC-06 | فشار حافظه در upload هم‌زمان | RSS/Memory و خطاهای 413/5xx | Deferred |
| REC-07 | فایل بزرگ و سقف‌های upload | رعایت محدودیت اندازه و پیام خطا | Deferred |
| REC-08 | تداوم فایل پس از restart API host | playback و storage audit پس از restart | Deferred |
| REC-10 / CRS-01 تا CRS-05 | rollback شروع ناقص ضبط دوربین/صفحه و بازیابی پس از خطای مجوز، API یا MediaRecorder | هر دو stream آزاد شوند، segmentهای باز نمانند و امکان تلاش مجدد/بازیابی حفظ شود | Deferred؛ سناریوها در `CANDIDATE_RECORDING_START_ROLLBACK_FA.md` |
| CRS-06 | مرورگر MediaRecorder را می‌سازد اما `start()` به‌صورت synchronous خطا می‌دهد | فرایند rollback معطل رویداد stop ناموجود نماند؛ streamهای دوربین/صفحه آزاد شوند و segment ناموفق COMPLETE نشود | Deferred؛ سناریوها در `CANDIDATE_RECORDING_START_EXCEPTION_FIX_FA.md` |
| REC-11 / RRE-01 تا RRE-04 | یکپارچگی رخداد ازسرگیری ضبط و تطبیق پاسخ ازدست‌رفته | Resume بدون Pause فعال رد شود؛ فقط با هر دو segment فعال پذیرفته شود؛ مدت وقفه از زمان سرور محاسبه شود؛ پس از پاسخ ازدست‌رفته وضعیت سرور بازیابی شود و رخداد جعلی/تکراری ساخته نشود | Deferred؛ سناریوها در `RECORDING_RESUME_EVENT_INTEGRITY_FA.md` |
| REC-12 / ROA-01 تا ROA-03 | ثبت مستقل رخداد هر جریان ضبط رهاشده هنگام بازیابی پس از Refresh | هر segment رهاشده INCOMPLETE بماند؛ رخداد CAMERA/SCREEN هر دو ثبت شوند؛ زمان اولین Pause حفظ شود؛ Resume پس از فعال‌شدن هر دو جریان انجام شود | Deferred؛ سناریوها در `RECORDING_ORPHAN_INTERRUPTION_AUDIT_FA.md` |
| REC-13 / IER-01 تا IER-05 | جلوگیری از ثبت تکراری رخداد قطع ضبط در بازیابی سریع پیش از پاسخ API | درخواست اولیه تا تعیین تکلیف reuse شود؛ در موفقیت رخداد تکراری ساخته نشود؛ در شکست pending حفظ و retry بعدی مجاز باشد | Deferred؛ سناریوها در `RECORDING_INTERRUPTION_EVENT_REQUEST_DEDUP_FA.md` |

تست قبلی ۲۰ attempt با payload مصنوعی جایگزین تست بار با ویدئوی واقعی دوربین و صفحه نیست.

## ۵. Storage، Retention و عملیات

| شناسه | آزمون/تصمیم | شواهد لازم | وضعیت |
|---|---|---|---|
| OPS-01 | انتخاب Provider مقصد توسط Okala | نام Provider، region، bucket و مالکیت | Awaiting Customer Decision؛ P0 |
| OPS-02 | Smoke test روی Provider واقعی | upload، finalize، signed playback، range و delete | Deferred؛ P0 |
| OPS-03 | restart و persistence روی Provider | فایل بعد از restart قابل دسترس باشد | Deferred |
| OPS-04 | migration واقعی local به Provider | dry-run، checksum، گزارش اختلاف، حفظ source | Deferred |
| OPS-05 | Storage Audit پس از انتقال | missing/orphan، stale temp، حجم کل و تصاویر | Deferred |
| OPS-06 | retention واقعی روی رکورد منقضی ساختگی | حذف داده مشمول و حفظ score/status/HR decision و تصاویر سؤال | Deferred؛ P0 |
| OPS-07 | اطمینان از عدم حذف تصویر سؤال/گزینه | بررسی قبل/بعد object یا URL | Deferred |
| OPS-08 | نصب و فعال‌سازی timer روزانه retention | timer فعال، آخرین اجرا، exit code و log | Deferred؛ template تنها کافی نیست |
| OPS-09 | اجرای temp cleanup روی هر API host | گزارش پاک‌سازی | Deferred |
| OPS-10 | اجرای دوره‌ای Storage Audit | گزارش و alert | Deferred |
| OPS-11 | فعال‌سازی timer انقضای تلاش‌ها هر دقیقه | timer/service status، log و وضعیت‌ها | Deferred؛ PR #56 template دارد |
| OPS-12 | backup پایگاه داده و media در مقصد مستقل | زمان/اندازه و checksum | Deferred؛ P0 |
| OPS-13 | restore drill در محیط ایزوله | بازیابی DB و media، زمان RPO/RTO | Deferred؛ P0 |
| OPS-14 | سیاست lifecycle/versioning و multipart در Provider | حذف نسخه‌ها و incomplete multipart | Deferred |
| OPS-15 | پایش دیسک و فضای temp assembly | آستانه و alert | Deferred |
| OPS-16 | idempotency پاک‌سازی multipart در Provider واقعی | retry چند worker و گزارش | Deferred |
| OPS-17 / Silo-01 | اجرای واقعی PR #53 روی میزبان staging: startup image pin‌شده، health endpoint، دسترسی volume، ساخت bucket و application policy، Caddy/TLS، signed URL از شبکه مرورگر، CORS، Range/206 و persistence پس از restart | logهای startup، وضعیت container/volume، پاسخ‌های HTTP پاک‌سازی‌شده، شواهد مرورگر و Storage Audit | Deferred؛ PR #53 فقط config validation در CI دارد |
| OPS-18 / REC-09 | اجرای Dry Run و Apply پاک‌سازی Chunkهای COMPLETE در staging با نمونه final object سالم و نمونه missing-final | گزارش CLI، شمارش Chunk قبل/بعد، Storage Audit و تأیید عدم حذف WebM نهایی | Deferred؛ نیازمند محیط staging و داده ساختگی |

### تصمیم‌های متعلق به Okala
- تیم توسعه Provider مقصد را به‌جای Okala انتخاب نمی‌کند.
- تصاویر سؤال و گزینه طبق تصمیم فعلی از retention ۹۰روزه داوطلب مستثنا و حفظ می‌شوند؛ تأیید کتبی مالک داده لازم است.
- retention apply روی داده واقعی تا روشن‌شدن scope، زمان‌بندی، backup و تأیید رسمی ممنوع است.
- Secretها فقط در secret manager محیط deployment تنظیم شوند، نه در چت یا Issue/PR.

## ۶. امنیت، حریم خصوصی و آمادگی Production

| شناسه | آزمون/تصمیم | معیار | وضعیت |
|---|---|---|---|
| SEC-01 | HTTPS/HSTS مقصد | گواهی معتبر، redirect و headers | Deferred؛ P0 |
| SEC-02 | Secret management | نبود secret در repo/log و secret scan | Deferred؛ P0 |
| SEC-03 | Secure/HttpOnly/SameSite و CSRF | cookie attributes و آزمون CSRF | Deferred؛ P0 |
| SEC-04 | CORS و Trusted Origins | فقط دامنه‌های مجاز؛ origin غیرمجاز رد شود | Deferred؛ P0 |
| SEC-05 | دسترسی DB با least privilege | grants و تست دسترسی | Deferred؛ P0 |
| SEC-06 | دسترسی فایل و bucket private | policy و تست anonymous access | Deferred؛ P0 |
| SEC-07 | محرمانگی URL تصاویر سؤال/گزینه | تصمیم محصول و تست دسترسی بدون مجوز | Deferred؛ P0؛ URL فعلی StaticFiles عمومی است |
| SEC-08 | محدودیت دسترسی HR به داده مجاز | تست حساب/tenant در صورت وجود | Deferred |
| SEC-09 | PII audit در logها | جست‌وجوی token، cookie، email، phone و محتوای حساس | Deferred؛ P1 |
| SEC-10 | rate limit چند worker/instance | چند process/host و Redis/shared store | Deferred؛ P1 |
| SEC-11 | production config | HTTPS، origins، absolute paths، DB و storage | Deferred؛ P0 |
| SEC-12 | تصمیم نقش Technical Support | نقش read-only یا عدم نیاز به پنل | Awaiting Customer Decision؛ P0 |
| SEC-13 | تأیید حقوقی رضایت و retention ۹۰روزه | تأیید حقوقی/حریم خصوصی Okala | Awaiting Customer Decision؛ P0 |
| SEC-14 | تأیید کتبی سیاست نگهداری تصاویر سؤال/گزینه | مالک داده | Awaiting Customer Decision |
| SEC-15 | تطبیق متن privacy/consent با retention عملیاتی | notice و scheduler فعال | Deferred؛ P0 |
| SEC-16 | رمزنگاری و کنترل دسترسی backup | policy و شواهد مقصد backup | Deferred |

## ۷. تحویل و عملیات

| شناسه | آزمون | معیار خروج | وضعیت |
|---|---|---|---|
| REL-01 | deployment smoke test از ابتدا تا انتها | HR، داوطلب ساختگی، نتیجه و playback | Deferred |
| REL-02 | restart سرویس‌ها و recovery | داده پایدار پس از restart | Deferred |
| REL-03 | مشاهده log و alert خطای storage/retention/expiry | هشدار قابل دریافت توسط تیم مسئول | Deferred |
| REL-04 | اجرای runbook توسط اپراتور Okala | بررسی timer، backup، storage و restore | Deferred |
| REL-05 | تصمیم رسمی RPO/RTO | مقادیر مشتری و تطبیق با backup | Awaiting Customer Decision |
| REL-06 | تصمیم retention و incident response | مالکیت و مسئول پیگیری روشن | Awaiting Customer Decision |
| REL-07 | آموزش HR و تأیید راهنمای کاربری | اجرای سناریوهای اصلی توسط نماینده HR | Deferred |
| REL-08 | پذیرش رسمی PRD و Demo | تأییدیه ACها و صورت‌جلسه تحویل | Deferred |

## ۸. کارهای قابل ادامه بدون محیط محلی

- بازبینی ایستا و امنیتی کد PRهای #49 تا #59؛ همه این PRها اکنون در main ادغام شده‌اند.
- بازبینی تست‌های واحد/یکپارچه برای failure path، race condition و idempotency.
- بررسی سازگاری زنجیره PRها و base/head؛ زنجیره #49 تا #59 ادغام شده است.
- بازبینی runbook، handover، traceability و تناقض مستندات.
- افزودن تست خودکار یا اصلاح کد در شاخه مستقل، فقط در صورت اثبات نقص از کد/تست.
- بررسی CI و ثبت commit دقیق هر اجرا.

این کارها جایگزین تست واقعی مرورگر، Provider، backup/restore یا load test نیستند.

## ۹. نقطه شروع پس از بازگشت دسترسی

1. ثبت snapshot از Git status و commit محیط validation.
2. حفظ پوشه backend/docs/load-test-results؛ از clean/reset/delete خودداری شود.
3. تطبیق وضعیت PRها و base/head با remote.
4. اجرای MAN-01 تا MAN-14 مطابق ACCEPTANCE_TEST_PACK_FA.md.
5. اجرای HR-01 تا HR-06.
6. اجرای REC-01 تا REC-08 و تست بار ۲۰ داوطلب در staging مستقل.
7. اجرای OPS/SEC/REL فقط در محیط مورد تأیید Okala.
8. موارد وابسته به تصمیم مشتری با وضعیت Awaiting Customer Decision باقی بمانند.

**این سند گزارش اجرای آزمون نیست. هیچ مورد Deferred تا زمان اجرای واقعی و ثبت شواهد Pass محسوب نمی‌شود.**



## الحاقیه بازطبقه‌بندی دفتر موارد Deferred (2026-12-15)

مرجع به‌روز وضعیت: PRD_COMPLIANCE_MATRIX_2026-12-15_FA.md. این الحاقیه، وضعیت‌های قبلی را در خط مبنای commit 5348a8a7439ba0e11e3acd3989281347d5f3a862 بازطبقه‌بندی می‌کند.

### مواردی که دیگر کار توسعه باز نیستند
- SEC-12 / نقش Technical Support: بسته شد؛ نقش مستقل TECH_SUPPORT و پنل محدود در PR #71 پیاده‌سازی شده و PR #117 قابلیت فعالیت عملیاتی را تکمیل کرده است.
- FR-27 / Lazy Expiry و فیلتر HR/Dashboard: در main پیاده‌سازی و تست شده است.
- پایش حضور و کیفیت تصویر، هشدار مستقل کیفیت تصویر و سرعت پخش ضبط: در PR #120 ادغام شده‌اند؛ Issue #83 بسته است.
- مسیرهای HR exam navigation: در PR #119 ادغام شده‌اند.
- LLM Planner و Support Activity: در PR #117 ادغام شده‌اند.
- هیچ PR بازی در مخزن باقی نمانده است.

### مواردی که به تحویل محیط مقصد منتقل شده‌اند، نه توسعه کد
- SEC-11 و REL-01: HTTPS، تنظیمات Production و Smoke Test مقصد.
- REL-02 و REL-04: Restart/Recovery و اجرای Runbook توسط اپراتور.
- REL-03: مشاهده log/alert در زیرساخت مقصد.
- REL-05 و REL-06: تصمیم‌های RPO/RTO، retention و incident response توسط مالک عملیات/داده.
- SEC-13 و SEC-14: تأیید حقوقی Consent/Retention و سیاست تصاویر توسط Okala.
- SEC-15 و REL-04: فعال‌سازی و پایش Timerهای Retention/Expiry.
- SEC-16 و REL-05: سیاست و شواهد Backup امن و Restore Drill.
- NFR-05 / AC-15: بار 20 تلاش همراه با ضبط واقعی دوربین و صفحه در Staging.
- NFR-07: اندازه‌گیری کارایی همراه ضبط واقعی در Staging.
- NFR-06 و AC-02/04/05/07/08/09: جمع‌آوری شواهد پذیرش مرورگر/Network در محیط و دستگاه‌های مورد توافق.

### قاعده وضعیت
این موارد بازمانده توسعه نرم‌افزار نیستند؛ به‌عنوان فعالیت‌های تحویل محیط مقصد با مالک و معیار خروج در ماتریس جدید ثبت شده‌اند. هیچ‌کدام تا زمان اجرای واقعی، تأیید مشتری یا ارائه مدرک نباید Pass گزارش شوند. این تفکیک مانع آن می‌شود که کد تکمیل‌شده دوباره به‌عنوان قابلیت ناقص شمرده شود یا تست انجام‌نشده به‌صورت صوری موفق اعلام شود.


## الحاقیه نهایی بازطبقه‌بندی پس از PRهای #129 و #130 و بسته دمو (2026-12-16)

این الحاقیه وضعیت موارد را از منظر تحویل نرم‌افزار به‌روز می‌کند. ردیف‌های تاریخی بالا برای حفظ سابقه باقی مانده‌اند، اما در صورت تعارض، این الحاقیه مرجع جدیدتر است.

### مواردی که از فهرست توسعه باز خارج می‌شوند
- **SEC-12 / نقش Technical Support:** تصمیم اولیه «در انتظار تصمیم مشتری» دیگر وضعیت فعلی نیست. نقش TECH_SUPPORT و پنل محدود اطلاعات عملیاتی در محصول پیاده‌سازی شده‌اند؛ این مورد از نظر توسعه کد بسته است. پذیرش دسترسی‌ها در محیط مشتری همچنان می‌تواند بخشی از ارزیابی باشد.
- **REL-07 / راهنمای HR:** راهنمای کاربری HR در مخزن موجود است و سناریوی دمو/ارزیابی نیز اضافه شده است. آموزش واقعی نماینده HR و تأیید او هنوز اجرا نشده و باید به‌عنوان فعالیت جلسه تحویل ثبت شود، نه نقص پیاده‌سازی راهنما.
- **REL-08 / پذیرش رسمی:** بسته شواهد و سناریوی دمو آماده‌اند؛ جلسه دمو، امضای صورت‌جلسه و تأیید رسمی مشتری هنوز انجام‌نشده محسوب می‌شوند.

### موارد وابسته به تصمیم مالک محصول/داده
- **SEC-07:** تصاویر سؤال/گزینه در وضعیت فعلی از URL استاتیک قابل دسترسی‌اند. محرمانگی مورد انتظار و نیاز به محدودسازی دسترسی باید صریحاً توسط مالک محصول تعیین شود. این موضوع را نباید با نقش TECH_SUPPORT یا احراز هویت HR یکی دانست.
- **SEC-13 / SEC-14 / SEC-15:** تأیید حقوقی متن رضایت، سیاست نگهداری ۹۰روزه و استثنای تصاویر سؤال/گزینه بر عهده مالک محصول/حقوقی اُکالا است.
- **REL-05 / REL-06:** مقادیر RPO/RTO، مالک تصمیم Retention و سیاست Incident Response نیازمند تعیین تکلیف مالک عملیات/داده است.

### مواردی که آزمون محیط مقصد می‌خواهند
- **NFR-05 / AC-15:** اجرای بار با ۲۰ ضبط واقعی هم‌زمان در محیط آزمایشی مناسب؛ تست تاریخی ۲۰ تلاش با بایت ضبط ساختگی این معیار را اثبات نمی‌کند.
- **NFR-07:** اندازه‌گیری کارایی در سناریوی ضبط واقعی و تعداد کاربران مورد توافق.
- **SEC-01 تا SEC-06 و SEC-08 تا SEC-11 و SEC-16:** آزمون TLS، Secretها، Cookie/CSRF، CORS، مجوز DB و فایل، محدودیت دسترسی، لاگ و Backup باید در پیکربندی و محیط منتخب اُکالا ارزیابی شود.
- **REL-01 تا REL-06:** Smoke، Restart/Recovery، هشدارها، اجرای Runbook، Backup/Restore و مقادیر RPO/RTO به محیط و اپراتور مقصد وابسته‌اند.
- **REC/Browser و AC-02/04/05/07/08/09:** شواهد مرورگر و Network فقط با اجرای واقعی سناریوها روی دستگاه‌ها و مرورگرهای مورد توافق ثبت می‌شوند.

### اسناد آماده برای جلسه تحویل
- `backend/docs/TEST_EVIDENCE.md`: تفکیک شواهد CI، تست محلی، تست دستی و محدودیت هرکدام.
- `backend/docs/ACCEPTANCE_TEST_PACK_FA.md`: پروتکل آزمون پذیرش و فرم ثبت نتیجه.
- `backend/docs/FINAL_DEMO_AND_EVALUATION_GUIDE_FA.md`: سناریوی جلسه برای سه نقش و فرم نتیجه دمو.
- `backend/docs/HR_GUIDE.md`: راهنمای کاربری منابع انسانی.
- `backend/docs/DEPLOYMENT_HANDOVER_FA.md`: مرز مسئولیت تیم توسعه و اطلاعات فنی لازم برای تحویل به زیرساخت اُکالا.

**قاعده گزارش‌دهی:** وجود راهنما، کد یا Template به‌تنهایی به معنی اجرای سناریو نیست. مواردی که به محیط، تصمیم مشتری یا جلسه پذیرش وابسته‌اند باید با مالک، تاریخ و شاهد واقعی بسته شوند. این موارد نباید به‌عنوان قابلیت پیاده‌سازی‌نشده تیم توسعه گزارش شوند.
