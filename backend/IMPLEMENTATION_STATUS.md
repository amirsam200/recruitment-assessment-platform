# Okala MVP: Current Implementation Status

This document describes the current `main` branch, not the original skeleton checkpoint.

## Current baseline

- Main commit: `02d31fa27c8ea9e424c2da79d4f1b8ac703a4523`
- Latest merged feature: PR #40, HR reporting and analysis workspace.
- Repository PR audit snapshot through PR #40: 31 prior pull requests; 28 merged and 3 closed without merge. PR #41 is the current documentation-only update and is tracked separately. See [PR status audit](docs/PR_STATUS.md).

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
14. Deterministic monitoring-event summaries with optional constrained AI phrasing.
15. HR reporting workspace with four supported query intents: attempt status counts, score statistics, most monitoring events, and incomplete recordings.
16. Links from report result rows to the corresponding HR attempt detail page.
17. Jalali date picker in HR exam creation; internal date values remain Gregorian ISO strings.
18. Tracked SQL migration runner with PostgreSQL advisory locking, per-migration transactions, SHA-256 history, and checksum drift detection.

## Latest validation on main

Validated commit: `02d31fa27c8ea9e424c2da79d4f1b8ac703a4523`.

- Backend CI workflow: completed successfully (run `49079482870`).
  - Runs `python -m pytest -q` against PostgreSQL 16 and `python -m compileall -q app tests`.
- Frontend CI workflow: completed successfully (run `49079483204`).
  - Runs `npm ci`, `npx tsc --noEmit`, and `npm run build`.
- Local Windows TypeScript and Next.js production build passed on the final PR #40 head before squash merge.
- Manual browser checks for the four report intents, report-to-attempt navigation, duplicate React keys, Persian event-summary dates, and Jalali date persistence passed in the user's local development environment.

The manual browser results are development-environment checks, not cross-browser compatibility or production-capacity guarantees. The current CI result is tied to the exact main SHA above.

## Automated load and smoke evidence

Historical local evidence is recorded in [TEST_EVIDENCE.md](docs/TEST_EVIDENCE.md) and [LOAD_TEST_RESULT.md](docs/LOAD_TEST_RESULT.md). It includes a 20-attempt load run and smoke scenarios for pause/resume, session handling, and Excel export. The long smoke run also covered the 120-second interruption scenario.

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
