# Okala Candidate Frontend MVP

Next.js App Router frontend for the candidate side of the Okala HR exam MVP.

## Scope

- Candidate invitation link inspection
- Identity verification
- Consent notice
- Windows + Chrome/Edge browser gate
- Camera and screen permission flow
- Server-side attempt start
- One-question-at-a-time UI with no back navigation
- Immediate answer persistence
- Server deadline display
- Camera and screen recording with 10-second upload chunks
- Recording interruption/resume UX with 120-second window
- Browser events: tab hidden/visible and network offline/online
- Final submit flow

## Run

```bash
npm install
cp .env.example .env.local
npm run dev
```

Backend default: `http://localhost:8000/api/v1`

## Important MVP limitation

The current backend upload endpoint appends WebM chunks to the recording file. The frontend therefore uploads chunks sequentially. A production version should add chunk sequence numbers + idempotency keys (or an object-storage multipart upload protocol) to make retries strictly idempotent.

The invitation and exam flow intentionally stay on the same route after the user grants permissions. This preserves the browser user-activation context required by `getDisplayMedia()`. If the page is refreshed, the candidate session and attempt id are recovered from the browser session, and a user-click is required to reacquire camera/screen before recording resumes.
