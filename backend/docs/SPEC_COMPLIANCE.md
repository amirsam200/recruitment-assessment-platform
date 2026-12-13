# Product Specification Compliance and Beyond-Spec Features

Baseline: approved PRD v1.0. The complete FR-01..FR-30, AI-FR, NFR-01..NFR-10 and AC-01..AC-19 traceability matrix is [PRD_TRACEABILITY.md](PRD_TRACEABILITY.md).

## Current baseline

- Main baseline before this audit branch: `4b7c2f71234611d633436559e015c5e19cc85452`.
- PR #43 is merged.
- Backend and frontend CI on that exact main commit passed (runs `49105677782` and `49105677748`).
- The current audit branch contains a retention-scope correction and must pass its own CI before those changes are considered validated.

## Key compliance conclusions

- The main HR/candidate workflow is implemented and has substantial automated and user-reported manual evidence.
- FR-28 Excel is fully represented in the current exporter and covered by unit tests. An earlier audit note that called Excel incomplete was incorrect and is superseded by the detailed traceability matrix.
- FR-14 is implemented in part, but stable-channel detection is not guaranteed when browser Client Hints are unavailable. Network-panel proof that unsupported browsers are rejected before invitation details are fetched is still required.
- FR-15 captures consent version/time and explicitly states that microphone is not requested. The current UI does not reproduce the PRD's full sample text including the 90-day deletion statement. Do not promise 90-day deletion until the scheduler is active and the notice has business/legal approval.
- AI-FR-03 differs intentionally: the product falls back to factual rule-based summary when Provider is unavailable. Preserve this beyond-spec feature, but do not claim strict AI-FR-03 compliance.
- NFR-05 has historical 20-attempt API load evidence, but synthetic recording bytes mean real concurrent camera/screen recording remains unproven.
- NFR-09 code exists but is not operational until the target environment runs and monitors a daily schedule. The current audit branch expands erasure to AttemptQuestion snapshots and transient attempt metadata. It does not yet delete Question/Option image assets; whether those assets fall under the PRD phrase "images of those attempts" needs an explicit product decision.
- Production readiness is separate from MVP feature completeness: shared durable storage, backup/restore, shared throttling, HTTPS/secrets, scheduler and monitoring remain.

## Beyond-spec features to retain

- Rule-based event summary and fallback on Provider failure.
- Deterministic/template report answers without API key.
- Optional constrained AI phrasing; backend SQL remains authoritative for all numbers.
- WebP upload support.
- Segmented recording, retry/idempotency and pause/recovery.
- HR dashboard and richer Excel.
- HR Investigator Agent, once reviewed and merged separately, as a read-only evidence-gathering assistant. It must not infer cheating or make hiring decisions.

## Retention command

From backend, preview first:
~~~powershell
.\.venv\Scripts\python.exe -m scripts.run_retention_cleanup
~~~

Only after reviewing eligible exams and counts:
~~~powershell
.\.venv\Scripts\python.exe -m scripts.run_retention_cleanup --apply
~~~

The repository does not install a scheduler. Configure a daily Windows Task Scheduler task or equivalent cron/systemd timer, execution identity, logs, failure alerts, backups and storage path in the target environment. A one-time successful command is not evidence that the schedule is active.

## Acceptance rule

Mark a requirement complete only when implementation matches the approved requirement, automated tests cover important positive/negative cases, and browser/manual evidence is recorded for user-visible behavior. Beyond-spec features must remain separately identified and must not inflate baseline compliance.
