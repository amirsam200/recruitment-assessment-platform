# Okala MVP: Current Implementation Status

**Current baseline:** `main` at `bbd77162d32067bdf5fe5cc41ca404a219f59b55` (PR #48 merged).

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

- Main baseline for this PR: `bbd77162d32067bdf5fe5cc41ca404a219f59b55` (PR #48; includes PR #46 Investigator Agent and PR #48 retention/traceability).
- Backend CI on this exact commit: successful, PR run `49118430000`.
- Frontend CI on this exact commit: successful, PR run `49118429931`.
- Storage hardening PR #49 and Storage Adapter PR #50 are stacked Draft PRs, not yet in main; their latest validated CI is recorded in `docs/TEST_EVIDENCE.md`.
- S3 adapter and migration work is in stacked Draft PR #51; provider compatibility and current-head CI remain separate gates.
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
6. Add expiry/stale-session scheduling and monitoring.
7. Configure disk/object-storage and S3 multipart temp-volume capacity alerts, operational logs and failure alerts.
8. Run 20 concurrent attempts with real recording payloads on infrastructure similar to the target.
9. Finalize the consent/privacy notice. Question/option images are exam-content assets and are explicitly retained by the approved NFR-09 policy.
10. Decide whether a restricted read-only support role is required.

## Run locally

See [README](README.md), [HR Guide](docs/HR_GUIDE.md), [Architecture](docs/ARCHITECTURE.md), [API Contract](docs/API_CONTRACT.md), [Test Evidence](docs/TEST_EVIDENCE.md), and [PRD Traceability](docs/PRD_TRACEABILITY.md).
