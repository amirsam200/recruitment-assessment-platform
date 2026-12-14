# Okala MVP: Current Implementation Status

**Current baseline:** `main` at `318f73c178cb982958d0ec37d983100eac32d9b7` (PRهای #49 تا #59 ادغام شده‌اند).

This document separates implemented MVP behavior from acceptance evidence and production deployment readiness. The complete requirement-by-requirement matrix is [PRD_TRACEABILITY.md](docs/PRD_TRACEABILITY.md).

## Implemented product capabilities

1. HR authentication with signed HttpOnly sessions, ownership checks, CSRF/Origin controls, and login throttling.
2. Exam creation, editing before first start, publishing, unpublishing before any attempt starts, and cancellation.
3. Question/option management, validated image uploads (JPEG, PNG, WebP), and per-attempt question ordering.
4. Candidate registration, unique invitation links, identity matching against every registered contact field, and session-bound attempts.
5. Consent version/time capture, browser preflight, camera and screen permission checks; microphone is not requested.
6. Server-authoritative deadlines, answer persistence, question skip, final submission from any question, and deterministic scoring.
7. Browser monitoring events with bounded metadata and explicit limitations.
8. Separate camera/screen recordings, segmented storage, idempotent upload retries, pause/resume recovery, and 120-second interruption handling.
9. HR attempt review, authenticated recording playback, event summaries, and human decisions (ACCEPT/REJECT/NEEDS_REVIEW).
10. HR filters by attempt status, recording completeness, and decision.
11. Excel export with the full FR-28 column groups, fixed question-ID ordering, Tehran timestamps, net duration, event details, recording gaps, and HR decision.
12. HR dashboard and four deterministic report intents.
13. Optional constrained AI phrasing; deterministic SQL/backend remains the source of every number.
14. Dry-run-first 90-day retention cleanup command and service. The current compliance branch further clears attempt question snapshots and transient attempt metadata.

## Current validation baseline

- Current main baseline after PR #59: `318f73c178cb982958d0ec37d983100eac32d9b7`.
- PRهای #49 تا #53 شامل Storage Hardening، Storage Adapter، S3-compatible، عملیات و پیکربندی مرجع Silo در main ادغام شده‌اند.
- PRهای #54، #55، #57 و #58 مستندات تحویل، ممیزی PRD، بسته پذیرش و بازبینی ایستای کد را به‌روز کرده‌اند.
- PR #56 اصلاح انقضای تلاش و فیلترهای HR/Dashboard را اضافه کرده؛ Backend CI run `49226940622` و Frontend CI run `49226940561` موفق بوده‌اند.
- PR #59 پاک‌سازی ایمن Chunkهای ضبط COMPLETE را اضافه کرده؛ Backend CI run `49227856114` و Frontend CI run `49227856104` موفق بوده‌اند.
- موفقیت CI جایگزین آزمون Provider واقعی، مرورگر، ضبط هم‌زمان واقعی یا عملیات Production نیست.
- User-confirmed manual checks include identity matching, unsupported-browser message, skip, partial submission/scoring, 180-second Idle, cancellation/unpublish behavior, HR filters, inline recording playback, Excel download, and retention dry run.

## Scope and evidence caveats

- The historical 20-attempt load test stored 100 answers with p95 133 ms and no unexpected errors. Recording payload bytes were synthetic; this does not prove 20 simultaneous real camera/screen recordings are playable.
- Historical smoke evidence: 14/14 and long smoke 18/18. These were local development runs, not production infrastructure tests.
- Browser checks are user-reported local evidence. No claim is made that the assistant directly ran the user's local browser or PowerShell.
- The unsupported-browser screen was observed, but a Network-panel capture proving that no invitation details are fetched before rejection remains outstanding.
- FR-28 is implemented in code and covered by Excel unit tests. Do not mark Excel as partial merely because the older PRD audit note was stale.

## Beyond-spec features intentionally retained

- Rule-based event summary when no provider is configured or a provider fails.
- Deterministic/template report answers without an API key.
- Optional constrained provider phrasing.
- WebP upload support.
- Segmented recording, retries, pause/recovery, HR dashboard and richer Excel.
- HR Investigator Agent was merged in PR #46 and is included in this main baseline.

These capabilities are product bonuses, not extra baseline-compliance points. AI must never invent events, calculate figures independently, diagnose cheating, or make hiring decisions.

## Production-readiness gaps

The MVP is not yet certified for real organizational candidate data. Before production use:

1. Configure the implemented `S3CompatibleStorage` against a selected private provider (or a properly managed shared volume), then validate browser-reachable signed URLs, IAM, bucket CORS/Range, version deletion and lifecycle rules. No provider or bucket is configured yet.
2. Configure and test database and file backup/restore.
3. Move process-local login throttling to a shared store before multiple workers/instances.
4. Configure HTTPS, production secrets, exact allowed origins, secure cookies, database credentials and file permissions.
5. Install and monitor the provided daily systemd retention timer; the repository includes service/timer templates and a runbook, but they are not active until installed and enabled in the target environment.
6. Install and monitor the attempt-expiry and completed-recording-chunk-cleanup timers in the target environment; their service/timer files are templates, not active jobs.
7. Configure disk/object-storage and S3 multipart temp-volume capacity alerts, operational logs and failure alerts.
8. Run 20 concurrent attempts with real recording payloads on infrastructure similar to the target.
9. Finalize the consent/privacy notice. Question/option images are exam-content assets and are outside the 90-day candidate retention scope under the current product decision; written confirmation from Okala is still required.
10. Decide whether a restricted read-only support role is required.

## Run locally

See [README](README.md), [HR Guide](docs/HR_GUIDE.md), [Architecture](docs/ARCHITECTURE.md), [API Contract](docs/API_CONTRACT.md), [Test Evidence](docs/TEST_EVIDENCE.md), and [PRD Traceability](docs/PRD_TRACEABILITY.md).



## Authoritative refresh: 2026-12-14 (main after PR #77)

**Current baseline:** `main` at `fcf5bfde20f0749f37141c0d885c1a079357ab36`. This addendum supersedes the older baseline references above where they conflict.

### Five product ideas requested by the product owner

The five ideas discussed for the post-MVP product expansion were **not** the five original core assessment workflows. Their implementation status is:

| Idea | Implementation in main | Relevant PRs | Current status |
|---|---|---|---|
| Operations panel and organization-scoped HR accounts | Operations/Admin panel and organization-scoped HR account management | #64 | Implemented and merged |
| Question bank | Organization-scoped backend, HR UI, transfer to exams, category hierarchy, usage history | #65, #66, #76, #77; image-edit preservation #74 | Implemented and merged; core UX improvements included |
| Candidate bank | Organization-scoped backend and HR UI, exam attachment, profile snapshot explanation and invitation-flow navigation | #67, #68, #73, #75 | Implemented and merged |
| Hierarchical HR sidebar | Grouped/collapsible HR navigation integrated with the HR workspace | #70, integrated via #73 | Implemented and merged |
| Dark mode | HR theme support and persistence | #70, integrated via #73 | Implemented and merged |

**Separate but related:** the content-blind Technical Support role/panel was added in PR #71. It is an additional sixth product capability, not a replacement for any of the five ideas above. It is merged and intentionally restricted from exam content, answers, recordings and candidate contact data.

### Current product baseline additions after the older status snapshot

- Candidate bank and HR interface improvements: #67/#68, consolidated/integrated through #73; #75 clarifies snapshot semantics and next-step navigation.
- Operations panel and organization-scoped HR accounts: #64.
- Question bank backend and UI: #65/#66; option-image preservation #74; category hierarchy #76; usage history #77.
- HR sidebar and dark mode: #70, integrated through #73.
- Technical Support role: #71.
- CircleCI backend/frontend checks: #72.

### Current CI evidence

On exact main merge commit `fcf5bfde20f0749f37141c0d885c1a079357ab36`, both CircleCI checks report success: `backend-tests` and `frontend-checks`. This confirms the configured automated suite/build only; it does not certify browser acceptance, live provider behavior, real simultaneous recordings, or production readiness.

### Product scope decision

Continue product-focused work on the HR workflow, candidate/question bank usability, exam experience, and deterministic reporting. Production deployment, storage-provider selection, monitoring, backup/restore operations, and customer legal decisions remain explicitly deferred to Okala's deployment/handover phase. Do not select a provider or invent customer policy on Okala's behalf.
