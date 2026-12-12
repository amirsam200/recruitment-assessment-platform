# Okala Recruitment Assessment MVP

Combined FastAPI backend + Next.js candidate frontend for the Okala HR candidate testing MVP.

## Backend

See `backend/README.md` and `backend/docs/API_CONTRACT.md`.

## Candidate frontend

See `frontend/README.md`.

## Browser and recording design

The candidate permission and exam flow stays on the same route after permissions are granted. This is deliberate because browser screen capture (`getDisplayMedia`) requires a user-activation context. On refresh, the existing candidate session/attempt can be recovered, and the candidate must click once to reacquire camera and screen.

Camera and screen are recorded separately. WebM chunks are uploaded sequentially with stable sequence numbers and chunk identifiers. The backend stores chunks idempotently: retrying the same chunk does not append duplicate bytes, while conflicting reuse of a sequence or identifier is rejected. Final assembly checks chunk ordering before a recording can become `COMPLETE`.

If a camera/screen track ends, the UI shows an interruption warning and allows the candidate to resume. Recording interruptions are subject to the 120-second recovery window; after the limit, the attempt becomes `INTERRUPTED`.

## Storage and deployment boundary

The current MVP stores recording and image files on the Backend's local filesystem. Idempotent chunk retry is implemented, but this does not provide object storage, multi-instance shared file access, automatic backups, CDN delivery, or retention management. Those remain deployment responsibilities before production use.

For current capabilities, validation evidence, and limitations, see:

- `backend/docs/ARCHITECTURE.md`
- `backend/docs/TEST_EVIDENCE.md`
- `backend/docs/LIMITATIONS.md`
