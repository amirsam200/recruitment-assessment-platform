# Okala MVP Test Plan

## 0. Automated checks

Backend:
```bash
cd backend
python -m pytest -q
python -m compileall -q app
```

Expected: all tests pass and compileall exits 0.

Frontend:
```bash
cd frontend
npm install
npm run build
```

## 1. Local startup

Terminal 1:
```bash
cd backend
cp .env.example .env
# Start PostgreSQL with Docker if available
docker compose up -d postgres
uvicorn app.main:app --reload --port 8000
```

Terminal 2:
```bash
cd backend
python scripts/seed_demo.py
```

Terminal 3:
```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open the candidate URL printed by `seed_demo.py`.

## 2. Happy path

1. Candidate opens unique link.
2. Enters matching email/phone.
3. Accepts recording consent.
4. Browser check passes on Windows + stable Chrome/Edge.
5. Camera permission succeeds.
6. Screen-share permission succeeds.
7. Attempt starts.
8. Candidate answers one question.
9. Refresh is tested.
10. Candidate re-enables camera/screen and resumes the same attempt.
11. Candidate answers all questions.
12. Candidate submits.
13. Attempt becomes `SUBMITTED`.
14. Score is stored server-side.

## 3. Recording interruption

### Resume within 120 seconds
- Stop screen sharing.
- Confirm `SCREEN_INTERRUPTED` is logged.
- Resume screen sharing.
- Confirm `RECORDING_RESUMED` is logged.
- Confirm the resumed recording is a new segment, not appended to the previous WebM container.
- Confirm both segments are playable.

### Exceed 120 seconds
- Stop camera or screen.
- Wait at least 120 seconds.
- Confirm an interruption event with duration >= 120000 ms is sent.
- Confirm attempt becomes `INTERRUPTED`.
- Confirm recording status is `INCOMPLETE`.

## 4. Network

- Go offline briefly.
- Confirm `NETWORK_OFFLINE` is logged.
- Restore network.
- Confirm `NETWORK_ONLINE` is logged.
- Verify answer persistence is not lost after a short disconnect.

## 5. Security / access

- Candidate cannot call another candidate's attempt ID.
- Candidate cannot see answer keys or scores before completion.
- HR cannot access an attempt from an exam they did not create.
- Full link token is never stored in event metadata.

## 6. HR review

- HR sees attempt status, score, events, recording segments and decision.
- HR can register ACCEPT / REJECT / NEEDS_REVIEW only after SUBMITTED / TIMED_OUT / INTERRUPTED.
- Excel export contains expected columns and rows.
