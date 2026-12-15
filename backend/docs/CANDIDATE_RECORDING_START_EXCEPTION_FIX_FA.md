# جلوگیری از گیرکردن rollback هنگام خطای synchronous در MediaRecorder.start()

**دامنه:** شروع segment ضبط دوربین و صفحه‌نمایش  
**وضعیت پذیرش مرورگر:** Deferred / Not Run.

## مسئله

ساخت شیء `MediaRecorder` لزوماً به معنی موفقیت شروع ضبط نیست. فراخوانی `recorder.start(10000)` ممکن است به‌صورت synchronous خطا بدهد؛ برای نمونه اگر stream در فاصله ساخت recorder و شروع آن غیرفعال شده باشد.

در مسیر قبلی، session پیش از فراخوانی start در ref قرار می‌گرفت و `finishSession` منتظر Promise رویداد `stop` می‌ماند. وقتی start پیش از شروع واقعی recorder خطا بدهد، تضمینی برای انتشار رویداد stop وجود ندارد. در نتیجه rollback می‌توانست معطل بماند و آزادسازی streamهای دوربین و صفحه انجام نشود.

## اصلاح

- فراخوانی `recorder.start()` در try/catch مستقل قرار گرفت.
- در صورت خطای synchronous، session ناموفق از ref فعال حذف می‌شود.
- Promise انتظار stop به‌صورت صریح resolve می‌شود تا هیچ مسیر پاک‌سازی منتظر رویداد ناموجود نماند.
- درخواست تکمیل segment به‌صورت best-effort ارسال می‌شود؛ بدون chunk، سرور نباید آن را COMPLETE علامت بزند.
- خطا به مسیر rollback هماهنگ camera + screen منتقل می‌شود تا هر دو stream آزاد شوند و UI امکان تلاش مجدد را ارائه کند.
- قرارداد API، lifecycle تلاش، پاسخ‌ها، نمره‌دهی و تصمیم HR تغییر نکرده‌اند.

## سناریوهای پذیرش دستی

| شناسه | سناریو | معیار پذیرش | وضعیت |
|---|---|---|---|
| CRS-06-A | `MediaRecorder` ساخته شود اما `start()` برای دوربین synchronous خطا بدهد | UI متوقف نشود؛ دوربین و صفحه آزاد شوند؛ segment ناموفق COMPLETE نشود | Not Run |
| CRS-06-B | `MediaRecorder` ساخته شود اما `start()` برای صفحه synchronous خطا بدهد | UI متوقف نشود؛ هر دو stream آزاد شوند؛ segment ناموفق COMPLETE نشود | Not Run |
| CRS-06-C | پس از خطای شروع، کاربر دوباره مجوزها را بدهد | تلاش جدید بدون انتظار روی session قبلی آغاز شود | Not Run |
| CRS-06-D | خطای شروع در حالی رخ دهد که درخواست تکمیل segment هم ناموفق است | صفحه همچنان rollback را کامل کند؛ segment باز در شروع بعدی به‌عنوان abandoned/incomplete بسته شود | Not Run |

**یادآوری:** CircleCI و بررسی ایستا جایگزین شبیه‌سازی خطای واقعی MediaRecorder در مرورگر نیستند.
