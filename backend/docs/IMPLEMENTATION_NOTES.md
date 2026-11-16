# Implementation Notes

## What is requirement-derived vs implementation choice?

### Requirement-derived
- Candidate sees no questions/options before the attempt reaches `IN_PROGRESS`.
- Candidate does not receive answer key or score.
- Question order is randomized per attempt and then fixed.
- Answers are saved immediately on the server.
- Server deadline is authoritative.
- Events are stored with type and server start time.
- Camera and screen are separate recordings.
- HR decision is manual and independent from event count.
- AI is limited to event summary and four supported report categories.

### MVP implementation choices
- PostgreSQL UUID primary keys.
- Async SQLAlchemy + asyncpg.
- HttpOnly cookie session is recommended for HR authentication.
- Candidate token is stored as a hash in DB.
- Recording bytes live in object storage; DB keeps `storage_key` and metadata.
- `AttemptQuestion` persists per-attempt question order.
- `preflight` is stored as JSONB on Attempt to keep the MVP schema small.
- Only the latest HR decision is stored.

## Important security boundary

Do not serialize SQLAlchemy `Question` objects directly into candidate responses. Candidate response schemas are deliberately separate from HR question schemas.

## Important time boundary

Never trust a browser countdown for authorization to submit. The backend must compare current server time with `deadline_at` before accepting an answer or finalizing an attempt.

## Current implementation status

Implemented in the starter package:

- HR login/logout/me with signed HttpOnly cookie.
- Exam CRUD, publish/cancel validation.
- Question creation/deletion/update for the MVP editor flow.
- Candidate creation and one-time candidate link generation with token hashing.
- Candidate identity verification, consent, and candidate session cookie.
- Attempt creation, randomized question order, server-side deadline, no-back-navigation answer flow.
- Immediate server-side answer persistence and deterministic scoring.
- Event logging with metadata filtering for forbidden sensitive fields.
- Camera/screen recording metadata plus local demo upload/complete flow.
- 120-second recording interruption rule at the event boundary.
- HR attempt review, manual decision, Excel export, and recording file access.
- Four restricted report-query intents.
- Optional external AI provider for event summaries; product remains functional when provider is unavailable.

Not yet fully validated in this environment:

- real PostgreSQL integration
- browser MediaRecorder/Screen Capture behavior
- 20-user concurrent load test
- production object storage and signed URLs
- end-to-end frontend integration
