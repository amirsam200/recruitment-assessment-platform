# Okala MVP v3

Combined FastAPI backend + Next.js candidate frontend for the Okala HR candidate testing MVP.

## Backend

See `backend/README.md` and `backend/docs/API_CONTRACT.md`.

## Candidate frontend

See `frontend/README.md`.

## Browser/recording design

The candidate permission and exam flow stays on the same route after permissions are granted. This is deliberate because browser screen capture (`getDisplayMedia`) requires a user-activation context. On refresh, the existing candidate session/attempt can be recovered, and the candidate must click once to reacquire camera and screen.

Camera and screen are recorded separately. WebM chunks are uploaded sequentially every 10 seconds. If a camera/screen track ends, the UI shows an interruption warning and allows the candidate to resume. After 120 seconds, an interruption event is sent with its duration; the backend then moves the attempt to `INTERRUPTED`.

## Known MVP hardening item

The current backend upload endpoint appends WebM chunks to the recording file. A production version should add chunk sequence numbers + idempotency keys, or use an object-storage multipart protocol, to make retries strictly idempotent.
