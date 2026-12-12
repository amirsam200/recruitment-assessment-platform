# Okala MVP: Current Implementation Status

This document describes the current `main` branch, not the original skeleton checkpoint.

## Implemented product capabilities

1. HR authentication with signed HttpOnly cookies and exam-scoped authorization.
2. Exam creation, editing before publication, publishing, and cancellation.
3. Question and option management, including validated JPEG, PNG, and WebP uploads.
4. Candidate management and unique invitation links.
5. Candidate identity verification, consent, and session-bound attempt start.
6. Persisted question order, server-side deadlines, answer persistence, and deterministic scoring.
7. Browser event collection with bounded metadata filtering.
8. Separate camera and screen recordings with segmented storage.
9. Recording pause/resume, 120-second interruption handling, and active-session controls.
10. Stable chunk identifiers, sequence validation, idempotent upload retries, and ordered final assembly.
11. HR attempt review, recording playback, and human decisions: ACCEPT, REJECT, NEEDS_REVIEW.
12. Excel export with candidate, answer, event, recording, and HR decision details.
13. Operational dashboard indicators.
14. Optional constrained AI event summaries and report-query intents.
15. Tracked SQL migration runner with PostgreSQL advisory locking, per-migration transactions, SHA-256 history, and checksum drift detection.

## Latest validation on main

Latest main commit before the migration-runner PR: `6c4cf7443ef25074b6d9680ff98a5c60f762c550`.

- Backend CI: **235 passed, 2 warnings**; `compileall` passed.
- Frontend CI TypeScript check and Next.js production build passed.
- Local Windows validation on this commit: `npm ci`, `npx --no-install tsc --noEmit`, and `npm run build` passed.
- Manual browser validation on this commit: recording upload was blocked, the block was removed, retry succeeded, both camera and screen recordings reached `COMPLETE`, both played inline in HR, and the captured content covered the period before and after the upload interruption.

The manual browser result is a development-environment check, not a cross-browser compatibility or production-capacity guarantee.

## Automated load and smoke evidence

Historical local evidence is recorded in `docs/LOAD_TEST_RESULT.md` and `docs/TEST_EVIDENCE.md`. It includes a 20-attempt load run and smoke scenarios for pause/resume, session handling, and Excel export. The long smoke run also covered the 120-second interruption scenario.

## Remaining production-readiness work

- Move recordings and uploaded images to durable shared object storage, with backup, retention, and access policies.
- Use shared storage for login throttling before deploying multiple workers or instances.
- Configure production secrets, HTTPS, exact allowed origins, database credentials, backups, and disk/storage monitoring.
- Decide on operational expiry scheduling and monitoring for attempts and stale sessions.
- Run load and browser compatibility tests against the actual production infrastructure.
- Review privacy notices, consent retention, and organizational data-handling requirements before real candidate use.

## First run

From `backend`:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Set unique `SECRET_KEY` and `ADMIN_PASSWORD` values in `.env`, then start PostgreSQL, apply tracked migrations, and start the API:

```powershell
docker compose up -d
python -m app.migrate
uvicorn app.main:app --reload --port 8000
```

In another Backend terminal, seed optional demo data:

```powershell
python scripts/seed_demo.py
```

See `README.md` and `docs/HR_GUIDE.md` for the operational walkthrough.
