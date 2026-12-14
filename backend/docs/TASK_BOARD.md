> **یادداشت تاریخی:** این فایل برنامه‌ریزی اولیه دو هفته‌ای و تقسیم کار تیم است. چک‌باکس‌ها و وضعیت‌های این سند الزاماً وضعیت فعلی مخزن را نشان نمی‌دهند. برای وضعیت پیاده‌سازی فعلی به [ARCHITECTURE.md](ARCHITECTURE.md)، [HR_GUIDE.md](HR_GUIDE.md) و [TEST_EVIDENCE.md](TEST_EVIDENCE.md) مراجعه کنید.

# Two-week 3-person task split

## Track A - Core Backend / Data

Owner: Person A

### P0
- FastAPI project setup
- PostgreSQL + SQLAlchemy
- migrations
- HR authentication/session
- Exam CRUD + validation
- Question/Option CRUD
- Candidate CRUD
- Candidate link generation + token hashing
- Attempt state machine
- AttemptQuestion randomization and persistence
- Answer persistence
- server-side deadline enforcement
- scoring

### P1
- HR attempt list/detail APIs
- HR decision API
- Excel export
- access-control tests

## Track B - Candidate Frontend / Recording

Owner: Person B

### P0
- candidate link landing page
- browser compatibility check
- identity verification UI
- consent UI
- camera permission
- screen-share permission
- preflight state
- single-question exam UI
- server deadline display
- next-question locking
- reconnect/resume flow

### P1
- camera recording
- screen recording
- interruption/recovery UX
- recording status
- event collection

## Track C - HR Frontend / AI / Reporting

Owner: Person C

### P0
- HR login UI
- exam creation UI
- question editor
- candidate/link management
- attempt list
- attempt detail
- score/events/recording review
- HR decision UI

### P1
- Excel download
- event summary UI
- AI summary
- NL reporting with four supported intents
- AI unavailable state

## Shared integration checkpoints

### Day 1
- repository + branch strategy
- DB schema frozen
- API contract frozen
- env variables agreed

### Day 3
- HR can create/publish an exam
- candidate link can be generated

### Day 5
- candidate can start and answer
- answers survive refresh/reconnect

### Day 7
- submit/timeout/scoring works
- HR sees attempt

### Day 9
- recording + events integrated

### Day 11
- HR decision + Excel + AI features

### Day 13
- load/security/failure tests

### Day 14
- demo rehearsal + bug fixing + documentation


## Backend checkpoint after Track A implementation

Status: **implemented for local MVP integration**.

- [x] FastAPI + SQLAlchemy foundation
- [x] HR auth/session
- [x] Exam CRUD + publish/cancel
- [x] Question/Option creation + question lifecycle
- [x] Candidate CRUD + hashed invitation links
- [x] Attempt state + randomized question persistence
- [x] Immediate answer persistence + no-back-navigation enforcement
- [x] Server deadline + timeout
- [x] Scoring
- [x] HR attempt review + decision
- [x] Excel export
- [x] Recording metadata + local demo upload
- [x] Event logging + interruption rule
- [x] Restricted report queries + optional AI summary provider
- [ ] PostgreSQL integration test
- [ ] 20-concurrent-attempt load test
- [ ] Frontend integration



## Current product board (authoritative refresh: 2026-12-14)

The original short-term MVP task list above is a historical planning snapshot, not the current backlog. The current main baseline is `fcf5bfde20f0749f37141c0d885c1a079357ab36`.

### Five requested product ideas: implementation complete

- [x] Operations panel and organization-scoped HR accounts (PR #64).
- [x] Question bank: backend and HR UI / exam transfer (PRs #65/#66).
- [x] Candidate bank: backend and HR UI (PRs #67/#68; integrated through #73).
- [x] Hierarchical HR sidebar (PR #70; integrated through #73).
- [x] Dark Mode (PR #70; integrated through #73).

### Additional merged capabilities and refinements

- [x] Content-blind Technical Support role/panel (PR #71).
- [x] CircleCI backend/frontend quality gate (PR #72).
- [x] Candidate-bank integration and snapshot/invitation guidance (PRs #73/#75).
- [x] Preserve question option images when editing (PR #74).
- [x] Hierarchical question categories (PR #76).
- [x] Question-bank usage history (PR #77).

### Product-focused next work (not yet authorized as feature commitments)

- [ ] Review the current HR, candidate-bank and question-bank flows against user value; open feature work only for a demonstrated workflow problem.
- [ ] Review exam-taking UX and the end-to-end candidate experience; prioritize friction that blocks or confuses candidates.
- [ ] Review deterministic reports and Investigator evidence presentation; preserve backend-calculated facts and human decision authority.
- [ ] Browser acceptance of the five ideas and their key flows when local access returns; record evidence in the existing acceptance pack rather than claiming pass from CI.

### Deferred, not part of current product sprint

- [ ] Provider deployment/selection, storage migration and production hosting decisions.
- [ ] Production monitoring, alerting, backup/restore drills and retention scheduler activation.
- [ ] Production-scale real-recording load tests and multi-instance operational hardening.
- [ ] Legal/privacy and customer policy decisions owned by Okala.

Do not treat the deferred list as active product feature work. Do not erase the historical task list above; this section is the current authoritative board.
