# روال کار با Spec (Spec-Driven Development)

هر کار غیرپیش‌پاافتاده قبل از کد یک Spec دارد. Spec قرارداد کار است: چه چیزی، چرا، و از کجا می‌فهمیم تمام شده.

## چرخه
1. **Investigate:** فرض‌ها با کد و لاگ واقعی بررسی شوند.
2. **Spec:** مسئله، محدوده، رفتار، تغییر قرارداد API و معیار پذیرش مشخص شوند.
3. **Plan:** فایل‌ها، ترتیب تغییر و ریسک‌ها تعیین شوند.
4. **Implement:** تغییر کوچک و یک کامیت برای هر قدم منطقی.
5. **Verify:** هر معیار پذیرش با تست یا دستور مشخص تأیید شود.
6. **Review:** diff بازبینی و Spec به‌روز شود.

## اندازه Spec متناسب با ریسک
- تغییر کوچک و برگشت‌پذیر: Spec سبک.
- تغییر امنیت، قرارداد API یا داده: Spec کامل.

## نام‌گذاری
`NN-short-name.md`، مانند `01-error-logging.md`.

## وضعیت‌ها
`Draft` → `Approved` → `In Progress` → `Done`


## آرشیو Specهای پیاده‌سازی

Specهای 02 تا 07 از شاخه‌ی قدیمی `feat/backend-mvp-finish` به‌عنوان سوابق تصمیم و معیارهای پذیرش حفظ شده‌اند. ابتدای هر فایل یادداشت آرشیوی دارد؛ وضعیت Done و شواهد تست آن‌ها تاریخی است و وضعیت فعلی main/Production را اثبات نمی‌کند. برای وضعیت جاری به این اسناد رجوع کنید:

- `../PRD_TRACEABILITY.md`
- `../TEST_EVIDENCE.md`
- `../RELEASE_READINESS_AUDIT_FA.md`
- `../DEFERRED_VALIDATION_REGISTER_FA.md`

Migrationهای قدیمی `002_add_attempt_paused_at.sql` و `003_attempt_session.sql` عمداً منتقل نشده‌اند؛ فیلدهای Pause و Session در Migration تجمیعی فعلی `backend/migrations/003_add_attempt_pause_and_session_fields.sql` پوشش داده شده‌اند. از اجرای Migrationهای قدیمی خودداری کنید.

ممیزی شاخه‌ها و وضعیت مخزن در تاریخ ۱۱ دسامبر ۲۰۲۶ نیز در `../archive/PROJECT_STATUS_AND_PORTING_MATRIX_2026-12-11.md` به‌صورت تاریخی نگهداری شده است.
