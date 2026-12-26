# Recruitment Assessment Platform

A web platform for running supervised online recruitment exams. HR builds and publishes an exam, invites candidates with personal links, and reviews each attempt with its answers, score, event timeline, and camera and screen recordings.

It was built as the final project of a bootcamp by a team of two, from a written product requirements document (PRD) for the Okala HR team. The user interface and most of the detailed documentation are in Persian. This is an MVP and has not been run in production.

## Demo

[![Animated preview of the platform](docs/demo/demo-preview.gif)](https://github.com/amirsam200/recruitment-assessment-platform/raw/main/docs/demo/demo.mp4)

[Download the full demo video (3 minutes, 9 MB)](https://github.com/amirsam200/recruitment-assessment-platform/raw/main/docs/demo/demo.mp4). It has no sound, shows the Persian interface, and follows one exam from creation and candidate invitation to the attempt review, reports, and investigator agent. Personal details in the recording are blurred.

## Features

**Candidates**

- Personal invitation link, identity check against the registered email and phone, and a 15-minute lock after five failed checks
- Consent step, browser check (Windows with Chrome or Edge), and camera and screen permissions before the exam starts
- One question at a time in a random order, with no way back to earlier questions
- Exam deadline enforced by the server clock
- Separate camera and screen recordings, uploaded in 10-second chunks that are safe to retry
- If recording stops, the attempt pauses. The candidate has 120 seconds to resume, and the paused time is added to the deadline
- Only one active session per invitation link

**HR**

- Exam builder with images for questions and options, plus reusable question and candidate banks
- Dashboard, result analytics, filters, and an attempt review page with recordings and events
- HR decision per attempt: accept, reject, or needs review
- Excel export

**Operations**

- Separate operations login for managing organizations and HR accounts
- Technical support page that shows system activity without candidate content
- Command-line tools for data retention (90 days), storage audit, cleanup, and expiry of overdue attempts

## Architecture

The system is a modular monolith: one Next.js frontend, one FastAPI backend, and one PostgreSQL database.

```mermaid
flowchart LR
    C[Candidate browser] --> F[Next.js frontend]
    H[HR and operations] --> F
    F -->|REST /api/v1| B[FastAPI backend]
    B --> D[(PostgreSQL)]
    B --> S[Storage adapter]
    S --> L[Local files]
    S --> O[S3-compatible bucket]
    B -.->|optional| M[LLM provider]
```

The backend is the authority for deadlines, scoring, access control, and attempt state. Files go through a storage adapter: local disk is the default, and an S3-compatible backend is also implemented.

More detail (in Persian): [architecture](backend/docs/ARCHITECTURE.md), [data model](backend/docs/ERD.md), [API contract](backend/docs/API_CONTRACT.md).

## Tech stack

| Area | Technology |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy 2 (async), Pydantic 2, asyncpg |
| Database | PostgreSQL 16, versioned SQL migrations |
| Frontend | Next.js 15.5, React 19.1, TypeScript 5 |
| Files and reports | Local storage or S3-compatible storage (boto3), OpenPyXL |
| AI | Any provider with an OpenAI-compatible Chat Completions API (optional) |
| Browser camera check | MediaPipe Tasks Vision |
| CI configuration | GitHub Actions and CircleCI, using Python 3.13 and Node 22 |

## AI features and their limits

**Investigator agent.** HR asks a question about an exam, such as which attempts need a closer look. The agent plans up to eight calls to five read-only tools and returns an answer with the attempts it is based on.

- A language model can plan the steps. If no provider is configured, or the model fails, times out, or returns invalid output, a rule-based planner takes over.
- Code validates every tool call and rejects numbers that did not come from tool results.
- Question, option, and answer text is not sent to the model. Known candidate names and common identifiers are redacted from the HR question first.

**Question author agent (off by default).** It drafts multiple-choice questions from the organization's own `.txt` and `.md` documents. It retrieves passages with BM25 keyword search, generates drafts, validates and critiques them, and retries once.

- It was an experiment outside the PRD's scope, so it must be enabled with `AI_QUESTION_AGENT_ENABLED=true`. It needs a language model.
- A draft enters the question bank only after HR accepts it.

**Event summaries and report answers** also use a model when one is configured, with rule-based fallbacks.

The AI does not score exams, detect cheating, or make hiring decisions. Recorded events are reasons for a human review, not proof of anything. **HR makes the final decision.**

## Run it on Windows

You need Python 3.13 (the CI version; the tests also pass on 3.12), Node.js 22, and Docker Desktop. Run the commands in PowerShell.

**1. Backend configuration**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend\.env` and set `POSTGRES_PASSWORD`, `SECRET_KEY`, and `ADMIN_PASSWORD`. Use the same database password in `DATABASE_URL`. A `DATABASE_URL` variable already set in Windows takes precedence over the one in `.env`.

**2. Database and API**

```powershell
docker compose up -d
.\.venv\Scripts\python.exe -m app.migrate
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**3. Frontend**, in a second terminal from the repository root

```powershell
cd frontend
npm.cmd ci
Copy-Item .env.example .env.local
npm.cmd run dev
```

Open <http://localhost:3000/login> for the HR area. To add a demo exam and candidate link, run this from `backend` after the API has started once:

```powershell
.\.venv\Scripts\python.exe -m scripts.seed_demo
```

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Result on 26 December 2026 (Windows 11, Python 3.12):

| Suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Backend (pytest) | 630 | 0 | 17 |
| Camera presence logic (Node) | 13 | 0 | 0 |

The 17 skipped tests need a real PostgreSQL database or an S3-compatible server. The CI configuration starts both services for them.

Frontend checks:

```powershell
cd frontend
npm.cmd run test:camera-presence
npx.cmd tsc --noEmit
npm.cmd run build
```

## Known limitations

- Candidates need a Windows desktop with Chrome or Edge.
- A browser cannot see a second device or stop every form of outside help.
- Microphone audio is not recorded.
- Invitation links are not sent automatically; HR shares them.
- There is no single sign-on.
- Failed-login limits are kept in the memory of one process, so running several workers needs a shared store.
- S3 storage has been tested in CI only against a self-hosted S3-compatible server, not a commercial provider.
- The recorded load test (20 attempts) used synthetic recording data, not 20 real video streams.
- Scheduled jobs for retention and attempt expiry are provided as templates and must be installed on the server.
- Camera presence detection loads its library and models from public CDNs.

The full list is in [LIMITATIONS.md](backend/docs/LIMITATIONS.md) (in Persian).

## Team and my contributions

This repository is my portfolio copy of a two-person project.

| Person | Main areas |
|---|---|
| **Amirsam Masomi** ([@amirsam200](https://github.com/amirsam200)) | Backend features and AI agents |
| **Mohammad Mehrabi** ([@mmehrabiX](https://github.com/mmehrabiX)) | Frontend, operations and integration, plus the initial application and much of the backend |

**What I built.** The Git history shows me as the original author of:

- the current Excel export service (the initial version had a basic export)
- pausing and resuming an attempt when recording stops
- the single active session rule
- error logging with error IDs
- the load and smoke test script
- the investigator agent: its read-only tools, rule-based planner, language model planner, and UI section
- the question author agent: document retrieval, generation and critique loop, API, and UI panel
- the support activity endpoint and its card on the support page
- several PRD fixes, including the consent text, whole-number question scores, and the identity lock reset

Mohammad later reviewed, integrated, and changed parts of this work.

**What Mohammad built.** This includes the initial backend and candidate frontend, most of the HR interface, the question and candidate banks, organizations and operations accounts, storage and S3 support, data retention, attempt expiry, camera presence detection, and the CI setup.

**Reading the Git history.** Most work reached `main` through squashed or merged commits under Mohammad's name, so apart from the portfolio commits (README, demo video and a small fix), `main` shows one project commit under mine. My original commits are in these branches:

- `feat/llm-planner-and-support`: language model planner and support activity
- `feat/question-author-agent`: question author agent
- `fix/prd-conformance`: PRD fixes

The branches build on each other, and the first two also contain follow-up commits by Mohammad. My earlier work, such as the Excel export, is in other branches of the original repository that are not listed here.
