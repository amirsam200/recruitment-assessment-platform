# Product Specification Compliance and Beyond-Spec Features

Baseline: approved Product Requirements Document (PRD) v1.0, Okala remote-proctored internship assessment MVP.

This document distinguishes:
1. **Required compliance**: behavior explicitly required by the approved PRD or its Design Decisions.
2. **Beyond-spec features**: additional capabilities intentionally retained because they improve reliability, usability, or operational value without violating the PRD.
3. **Open gaps**: requirements that still need implementation or evidence. An item is not complete merely because related code exists.

## Required compliance fixes in this change

| Requirement | Change | Evidence still required |
|---|---|---|
| DD-04 / Candidate identity | Every contact field registered by HR must match. When both email and phone exist, both are required. | Backend unit coverage passes; user manually confirmed the both-fields identity flow. |
| FR-22 / Unanswered question | Candidate can explicitly skip the current unanswered question after confirmation. The server advances only the current question and rejects skipping an answered or non-current question. | PostgreSQL route coverage passes for normal skip, final-question skip, answered-question rejection, and paused-attempt rejection; user previously confirmed the browser skip flow works. |
| FR-22 / Final submission | Final submission is available on every question. Confirmation reports the unanswered count; unanswered questions receive zero through the existing deterministic scoring logic. | User manually confirmed a partial submission and correct zero scoring; confirmation wording and submission from first/middle/final positions remain browser-only checks. |
| DD-10 / Idle | Idle event threshold is 180 seconds, not 60 seconds; an active idle interval is closed when the attempt is submitted, times out, or is interrupted. | User completed the 180-second no-answer/no-advance browser test. HR detail showed IDLE_STARTED followed by IDLE_ENDED; the 14.72-second duration is the interval after the start event was emitted. Cancellation invalidates the candidate session, so no follow-up idle event is expected in that path. |
| FR-15 / Recording notice | Consent copy explicitly says microphone audio is not requested or recorded. | Manual review of the consent screen |
| FR-14 / Browser preflight | Unsupported browsers are rejected before identity input and before invitation details are fetched. | User confirmed the unsupported-browser screen; source order confirms the link-inspection call occurs only after the browser check. Supported-browser flow and Network-panel confirmation remain outstanding. |
| FR-01 / Unpublish | Published exam can return to `CREATED` only if no attempt has started; pre-created `NOT_STARTED` attempts are retained. | Backend lifecycle tests pass; user manually confirmed rejection after an attempt started and the Persian error message. |
| Section 6.1 / Cancellation | Exam cancellation moves `NOT_STARTED` and `IN_PROGRESS` attempts to `CANCELLED`, preserving terminal attempts. | Backend lifecycle tests pass; user manually confirmed NOT_STARTED cancellation and preservation of submitted attempts, scores, and HR decisions. |
| DD-14 / Retention | Adds a 90-day cleanup service and dry-run-first command. It deletes recording files/chunks, answer rows, event rows, candidate email/phone, replaces candidate first/last names with generic anonymous labels, and invalidates recoverable invitation tokens. Scores, max scores, attempt history, and HR decisions remain. | PostgreSQL integration test passes in CI; target-environment dry-run and verified deployment schedule remain |

## Beyond-spec features intentionally retained

These are not to be removed merely because they are not explicitly required by PRD v1.0. They are additional product value, not evidence that the baseline requirements are complete.

| Feature | Why retain it | Guardrail |
|---|---|---|
| Deterministic rule-based event summaries | Gives HR a useful summary even when no AI provider is configured or available. | Uses recorded event facts only; does not infer causes or declare cheating. |
| Rule-based summary fallback when an AI provider fails | Intentionally retained as an operational enhancement, even though strict PRD AI-FR-03 describes an unavailable message when the model service is unavailable. | Treat this as a deliberate beyond-spec product decision, not as strict AI-FR-03 compliance. It must remain factual and must never invent events or make a cheating verdict. |
| Deterministic/template report answers | Keeps the four supported report intents usable without an external model and prevents model-generated arithmetic. | SQL/backend computes every number; a model may only phrase the result when explicitly enabled. |
| Optional constrained AI phrasing | Allows a future provider without making the MVP dependent on API credentials. | Provider is opt-in; only approved event fields or computed report results are sent; unsafe output falls back to rules/templates. |
| WebP image uploads | Adds compatibility beyond the PRD's PNG/JPEG baseline. | Validate actual file signature and size; never weaken upload validation. |
| Segmented recording, idempotent retry, pause/resume recovery | Improves resilience beyond the minimum user-facing workflow. | Preserve server-authoritative timing, pause limits, and honest incomplete-recording status. |
| HR dashboard and richer Excel columns | Improves operational review beyond the minimum export requirement. | Do not expose candidate answers, keys, or recordings to unauthorized roles. |

## Remaining baseline gaps / evidence

The following must remain visible as open work until implemented and verified:

- **DD-14 deployment:** the retention service and command exist, but no scheduler has been installed or verified in the target environment. The feature is not operational until a daily schedule is configured and monitored.
- **DD-14 database integration:** PostgreSQL CI integration test now exercises dry-run and apply behavior, including deletion of answer/event/recording rows and recording artifacts, candidate name anonymization and contact-field nulling, invitation-token invalidation, and preservation of scores and HR decisions. A target-environment dry-run and deployment schedule are still required.
- **Consent notice:** the microphone-not-recorded statement has been added. Do not promise 90-day deletion in candidate-facing consent until the scheduled cleanup is active and the business/legal text is approved.
- **HR filters:** API and exam-results UI now support attempt status, recording completeness, and HR decision filters. Automated PostgreSQL filter coverage passes in CI; user manually verified individual and combined filter results in the browser.
- **Lifecycle fixes:** cancellation and unpublish behavior were manually verified in the browser, and PostgreSQL lifecycle/concurrency tests pass in CI. Browser preflight order is implemented; the unsupported-browser screen was manually observed, but Network-panel confirmation that no invitation details are fetched before rejection remains outstanding.
- Remaining smaller schema/UI alignment items identified in the compliance audit.
- Production storage, backup, access control, monitoring, and deployment validation.

### Retention command and deployment

From the backend directory, first run a non-destructive preview:

```powershell
.\.venv\Scripts\python.exe -m scripts.run_retention_cleanup
```

Only after reviewing the eligible exam and row counts, execute:

```powershell
.\.venv\Scripts\python.exe -m scripts.run_retention_cleanup --apply
```

The command is idempotent and uses each exam's `link_end_at` as the retention origin. A daily Windows Task Scheduler task or equivalent cron/systemd timer must invoke the `--apply` command. The scheduler, execution identity, logs, failure alerts, backups, and actual production storage path must be configured outside this repository. A successful one-time manual run does not prove that the daily schedule is active.

## Acceptance rule

A required item is marked complete only when:
- implementation matches the approved requirement;
- automated tests cover important positive and negative cases; and
- browser/manual verification is recorded where the behavior is user-visible.

Beyond-spec features remain separately identified and must not be used to inflate the percentage of baseline requirements delivered.
