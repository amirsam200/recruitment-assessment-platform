# Spec 10 — Extend the existing technical-support panel (NFR-08 operational activity)

Status: Approved (Amirsam, 2026-12-15). Branch: `feat/llm-planner-and-support` (after Spec 09 commits).
Source of truth: okala-exam.pdf §4 roles («پشتیبان فنی — سلامت سرویس و خطای عملیاتی — لاگ فنی بدون متن سؤال، بدون پاسخ، بدون کلید، بدون ویدیو و بدون Excel»), NFR-08 («خطای سرویس، قطع ضبط، قطع شبکه و تغییر وضعیت ثبت می‌شود؛ لاگ پشتیبان متن سؤال، پاسخ، کلید، توکن کامل لینک و ویدیو ندارد»).

## 0. Already on main (by Mohammad) — DO NOT rewrite
`SystemAdmin` with role `TECH_SUPPORT`, `get_current_technical_support`, `/api/v1/ops/support/health`, `/api/v1/ops/support/events` (in-memory error buffer `support_events.py`), frontend `/support` page. Keep all of it, its names, its auth and its style. Only ADD what is below.

## 1. Gap
The panel shows service health and unhandled errors, but NFR-08 also requires recording interruptions, network interruptions and state changes to be visible to support. Health also does not say whether the AI provider is configured.

## 2. Backend
- `GET /api/v1/ops/support/activity?hours=24` (`hours` 1..168), dependency `get_current_technical_support`, read-only. Response (new Pydantic schema `SupportActivityOut`):
  - `window_hours`, `checked_at`
  - `attempts_by_status`: counts of attempts whose status changed in the window (use the existing timestamps: started_at / finished_at) for IN_PROGRESS, SUBMITTED, TIMED_OUT, INTERRUPTED, CANCELLED. Apply `expire_if_needed`-equivalent logic only if it is read-only; otherwise report raw DB status and say so in LIMITATIONS.
  - `recordings_by_status`: INCOMPLETE and INTERRUPTED counts for recordings of attempts in the window.
  - `operational_event_counts`: counts in the window for ONLY these event types: CAMERA_INTERRUPTED, SCREEN_INTERRUPTED, RECORDING_RESUMED, NETWORK_OFFLINE, NETWORK_ONLINE, REENTERED, CONCURRENT_SESSION_BLOCKED.
  - `recent`: last 50 of those events: `{occurred_at, type, attempt_ref}` where `attempt_ref` = first 8 chars of attempt id.
  - Global across organizations (support is a system role). NO organization/exam title, candidate name/email/phone, score, decision, question/option/answer/key text, link token, recording URL/path, event metadata.
- Extend `SupportHealthOut` with `ai_engine` ("rules"|"provider"), `ai_provider_configured` (bool), `ai_model` (str|null, only when engine=provider). Never the key, base URL, DATABASE_URL, SECRET_KEY or paths.

## 3. Frontend (`/support`, Mohammad's existing page/components)
- Health card: add one row «هوش مصنوعی: قانون‌محور» or «هوش مصنوعی: مدل زبانی (<model>) — پیکربندی شده/نشده».
- New card «فعالیت عملیاتی ۲۴ ساعت اخیر»: three small count groups (وضعیت تلاش‌ها، ضبط ناقص/قطع‌شده، رخدادهای قطع ضبط/شبکه/ورود مجدد) + table of `recent` with Tehran time and Persian event labels (reuse existing labels). Window selector optional (24h default).
- Types in `frontend/src/types/ops.ts`. `npx tsc --noEmit` clean.

## 4. Acceptance
- AC1 TECH_SUPPORT → 200; OPS_ADMIN → 403 SUPPORT_FORBIDDEN (same as existing support routes); HR cookie / anonymous → 401.
- AC2 With seeded data, serialized `/ops/support/activity` contains none of: candidate name, email, phone, exam title, question text, option text, score, decision, link token (assert absence of the seed values).
- AC3 Only the 7 operational types are counted; TAB_HIDDEN/COPY etc. never appear.
- AC4 `/ops/support/health` with env set to dummy secrets contains none of them; `ai_*` fields correct for rules vs provider.
- AC5 Existing ops/support tests unchanged and green; full suite green; tsc clean.
- AC6 Manual in Chrome: login as tech support → /support shows health (with AI row), errors, and the new activity card.

## 5. Docs
`ARCHITECTURE.md` support section, `HR_GUIDE.md` or ops guide if exists, `LIMITATIONS.md` (error buffer is in-memory and resets on restart — already true; activity is computed from DB).
