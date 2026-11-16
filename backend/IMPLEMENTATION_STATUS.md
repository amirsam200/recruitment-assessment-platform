# Okala MVP - Current Checkpoint

## What is done

Track A backend has moved from skeleton to a runnable MVP implementation:

1. HR authentication with signed HttpOnly cookie.
2. Exam CRUD and publish/cancel validation.
3. Question/option creation and question lifecycle.
4. Candidate CRUD and hashed unique invitation links.
5. Candidate identity verification and consent.
6. Attempt creation and randomized question order persisted in DB.
7. Server-side deadline enforcement.
8. One-question-at-a-time answer flow with server-enforced back-navigation block.
9. Immediate answer persistence and deterministic scoring.
10. Event logging with metadata filtering.
11. Camera/screen recording metadata and local demo upload.
12. 120-second recording interruption handling.
13. HR attempt review and manual decision.
14. Excel report export.
15. Four restricted report-query intents.
16. Optional OpenAI-compatible event-summary provider.

## Validation completed here

- `python -m compileall -q app scripts tests` passed.
- 4 pure-Python smoke tests passed.
- FastAPI application imports successfully and exposes 39 routes.

## Validation still required on the team's machine

- PostgreSQL connection and table creation.
- Full API integration test with a real DB.
- Chrome/Edge camera + screen recording test.
- Network interruption/reconnect test.
- 20 simultaneous attempts load test.
- Full frontend integration.

## First run

```bash
docker compose up -d
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

Then in another terminal:

```bash
python scripts/seed_demo.py
```

The script prints a real candidate URL for the demo flow.
