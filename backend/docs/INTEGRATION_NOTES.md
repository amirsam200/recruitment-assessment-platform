# Integration notes: recording pause, candidate sessions, AI and Excel

This document records the additive behavior integrated on top of the current `main` branch. It does not replace the deployment guide.

## Database migration

Apply `backend/migrations/003_add_attempt_pause_and_session_fields.sql` once before deploying the new backend. Migration 002 is already reserved for encrypted candidate invitation tokens; do not reuse that number.

The migration adds nullable columns to `attempts`:
- `paused_at TIMESTAMPTZ`
- `active_session_id VARCHAR(64)`
- `session_seen_at TIMESTAMPTZ`

The migration is idempotent through `ADD COLUMN IF NOT EXISTS`.

## Recording pause (FR-23)

- A camera or screen interruption starts a pause using server time. Repeated interruption events do not reset the first pause timestamp.
- While paused, new answers are rejected with HTTP 409 / `RECORDING_PAUSED`.
- The candidate timer freezes at the remaining time when the pause began. The server computes the effective deadline and extends the stored deadline by the recovered pause duration.
- Recovery is accepted only after both camera and screen streams are live in the candidate UI. A `RECORDING_RESUMED` event closes the pause; its duration is calculated by the server, not trusted from the browser.
- A resume event without an active server-side pause is rejected. If the resume request may have succeeded but its response was lost, the candidate UI reloads authoritative attempt state rather than recording a second resume.
- If the pause reaches 120 seconds, the attempt becomes `INTERRUPTED` with `finished_at` set to the exact server-side recovery limit. Existing answers are preserved and unfinished recordings remain incomplete.
- Submitting an attempt while paused is allowed and closes the pause.

Expiry is evaluated lazily on candidate and HR requests. No background scheduler is introduced, so an offline attempt is marked in the database on the next request that evaluates it.

## Candidate single-session control

- A signed candidate cookie carries an attempt ID and a session ID.
- Accepted candidate API requests refresh `session_seen_at` as a heartbeat.
- A second browser is blocked while the active session has sent a heartbeat within 30 seconds. A same-session reload can re-enter; a stale session can be replaced after the heartbeat window.
- A replacement invalidates the previous browser with `SESSION_REPLACED`; a blocked verification returns `CONCURRENT_SESSION` and records `CONCURRENT_SESSION_BLOCKED`.
- Existing signed cookies without a session ID are upgraded lazily on their first authenticated request. The attempt row is locked while adopting the new session ID.
- Session heartbeat and locking are database-backed, not process-local.

The 30-second stale window is a product/availability trade-off. A suspended browser may be considered stale and replaced. It is not a cryptographic guarantee that a human has only one browser open.

## Candidate activity events

While an attempt is active, the frontend records `COPY`, `PASTE`, `CUT`, `IDLE_STARTED`, and `IDLE_ENDED`. Clipboard actions are prevented in the page and recorded as events. These controls are deterrence and audit signals only; they cannot prevent operating-system clipboard access, screenshots, developer tools, or external devices and must not be presented as proof of misconduct.

## AI event summaries and reports

- The event summary provider receives only event type, Tehran-local start time, and duration. Event metadata is excluded at both the route and service boundaries.
- Empty event lists and unavailable providers produce deterministic Persian fallback text.
- The model is instructed not to infer causes or declare cheating. Unsafe or unsupported event descriptions are discarded in favor of a fallback.
- The four report categories calculate their numbers in SQL/Python. The optional model only phrases the computed result; a deterministic Persian template is used when the provider is unavailable.
- The provider key and real external provider behavior still require deployment-side verification. Unit tests use local test hooks, not a production provider.

## Excel export (FR-28)

`GET /api/v1/hr/reports/excel?exam_id=...` returns an enriched workbook with candidate identity, attempt status and timestamps, answer text per question, score, event count/details, recording completeness, measurable recording gaps, and HR decision. Dates and event times are converted to Asia/Tehran. Event metadata is never exported. Question columns are sorted by question ID; attempt rows are sorted deterministically by start time.

## Deployment and validation notes

- Install backend requirements including `tzdata` for Windows environments that need the Asia/Tehran zone database.
- The integration branch requires the migration before backend startup.
- Browser validation remains necessary for real camera/screen recovery, countdown behavior, session replacement, and inline Excel download. Automated CI cannot prove the browser permission lifecycle.
- Copy/paste restrictions are not a security boundary. HR decisions must consider the complete evidence and context, not isolated event counts.
