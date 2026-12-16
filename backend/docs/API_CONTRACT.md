# Okala MVP API Contract

Base path: `/api/v1`

## Auth

- `POST /auth/login`
- `POST /auth/logout`
- `GET /auth/me`

## Operations Admin

Operations Admin uses a separate account table and cookie; the HR cookie is not accepted by operations endpoints and vice versa.

- `POST /ops/auth/login`
- `POST /ops/auth/logout`
- `GET /ops/auth/me`
- `GET /ops/organizations`
- `POST /ops/organizations`
- `GET /ops/organizations/{organization_id}/hr-users`
- `POST /ops/organizations/{organization_id}/hr-users`
- `PATCH /ops/hr-users/{hr_user_id}/active?active=true|false`

The initial System Admin is bootstrapped only when `OPS_ADMIN_USERNAME` and `OPS_ADMIN_PASSWORD` are configured. These credentials must be unique and strong; they are not the HR administrator credentials. Organization membership is enforced by Backend queries for exam and HR review resources. HR users in the same organization share access to that organization's exams.

## Technical support (TECH_SUPPORT only)

All three routes require an operations session with role `TECH_SUPPORT`: `OPS_ADMIN` receives 403 `SUPPORT_FORBIDDEN`; anonymous requests and the HR cookie receive 401 `OPS_AUTH_REQUIRED`. All are read-only.

- `GET /ops/support/health` returns `checked_at`, `application`, `database`, `storage_backend`, `storage_configuration`, `storage_access`, and (Spec 10) `ai_engine` (`"rules"` | `"provider"`), `ai_provider_configured` (bool) and `ai_model` (the configured model name only when `ai_engine="provider"`, else `null`). It never returns the API key, AI base URL, `DATABASE_URL`, `SECRET_KEY` or filesystem paths.
- `GET /ops/support/events?limit=1..200` returns the in-memory error buffer (`error_id`, `occurred_at`, `method`, `route`, `exception_type`).
- `GET /ops/support/activity?hours=1..168` (default 24, Spec 10) returns `window_hours`, `checked_at`, `attempts_by_status` (IN_PROGRESS, SUBMITTED, TIMED_OUT, INTERRUPTED, CANCELLED: raw DB status of attempts whose `finished_at`, or `started_at` for IN_PROGRESS, falls in the window), `recordings_by_status` (INCOMPLETE, INTERRUPTED recordings of those attempts), `operational_event_counts` (only CAMERA_INTERRUPTED, SCREEN_INTERRUPTED, RECORDING_RESUMED, NETWORK_OFFLINE, NETWORK_ONLINE, REENTERED, CONCURRENT_SESSION_BLOCKED) and `recent` (latest 50 of those events: `occurred_at`, `type`, `attempt_ref` = first 8 characters of the attempt id). The response is global across organizations and contains no organization or exam title, candidate name/email/phone, score, decision, question/option/answer/key text, link token, recording path or event metadata.

## HR Exam Management

- `POST /exams`
- `GET /exams`
- `GET /exams/{exam_id}`
- `PATCH /exams/{exam_id}`
- `POST /exams/{exam_id}/publish`
- `POST /exams/{exam_id}/unpublish` (reverts a published exam to `CREATED` only if no attempt has started)
- `POST /exams/{exam_id}/cancel`

### Exam Details Response

`GET /exams/{exam_id}` returns `ExamDetailOut` for the authenticated HR user.

The response includes:

- Exam metadata: `id`, `title`, `status`, `duration_minutes`, `link_start_at`, `link_end_at`.
- `questions`: list of questions belonging to the exam.
- Each question includes `id`, `text`, `image_url`, `score`, `correct_option_id`, and `options`.
- Each option includes `id`, `text`, `image_url`, and `display_order`.

**Security:** This endpoint is HR-authenticated and organization-scoped. HR users in the same organization can access shared exams; other organizations cannot. The `correct_option_id` field must never be exposed through candidate-facing endpoints.

## Questions

- `POST /exams/{exam_id}/questions`
- `PATCH /questions/{question_id}`
- `DELETE /questions/{question_id}`

Both questions and options support an optional nullable `image_url` field.

## Image Upload

- `POST /hr/images`

HR users can upload question and option images using `multipart/form-data` with the field name `file`.

- Allowed formats: JPEG, PNG, WebP.
- Maximum file size: 5 MB.
- The endpoint requires an authenticated HR session.
- The response includes `filename` and `image_url`.
- The returned `image_url` can be used in question and option create/update requests.
- Uploaded images are served from `GET /uploads/{filename}` for display in the candidate interface. The route delegates file delivery to the configured StorageBackend adapter; URLs remain unchanged.

## Question Bank

- `GET /hr/question-categories`
- `POST /hr/question-categories`
- `GET /hr/question-bank` (filters: `search`, `category_id`, `difficulty`, `include_archived`; pagination: `limit`, `offset`)
- `POST /hr/question-bank`
- `GET /hr/question-bank/{item_id}`
- `PATCH /hr/question-bank/{item_id}`
- `POST /hr/question-bank/{item_id}/archive`
- `POST /hr/exams/{exam_id}/questions/from-bank/{item_id}`
- `POST /hr/exams/{exam_id}/questions/{question_id}/save-to-bank`
- `POST /hr/exams/{exam_id}/questions/save-to-bank` (bulk; up to 100 question IDs)

Bank items are organization-scoped and support hierarchical categories, difficulty (EASY/MEDIUM/HARD), skill and single-choice options. Archiving is soft; existing exam questions remain available. HR can back up one question or select up to 100 questions from an exam for bulk backup. Repeating a backup for an exam question already linked to a bank item returns that same item instead of duplicating it. Adding a bank item to an exam copies its text, image, score, options and correct answer into the existing exam-question model. The exam snapshot is independent: later edits or archival of the bank item do not modify that exam. `questions.bank_item_id` records the source for traceability.

## Candidates / Links

- `POST /exams/{exam_id}/candidates`
- `GET /exams/{exam_id}/candidates`
- `POST /exams/{exam_id}/candidates/{candidate_id}/link`

## Candidate

- `GET /candidate-links/{token}`
- `POST /candidate-links/{token}/verify`
- `POST /candidate-links/{token}/consent`
- `POST /candidate-links/{token}/start`
- `GET /candidate/attempts/{attempt_id}`
- `POST /candidate/attempts/{attempt_id}/skip-current` (confirms the current question as unanswered and advances once; 400 `QUESTION_ALREADY_ANSWERED` if it has an answer)
- `PUT /candidate/attempts/{attempt_id}/answers/{question_id}` body `{ option_id }`: upserts the answer of the **current** question only (FR-06/FR-19). The candidate may change the choice any number of times while on that question; the request never advances. Any other question → 409 `BACK_NAVIGATION_BLOCKED` (earlier answers are locked).
- `POST /candidate/attempts/{attempt_id}/next-question` → `AttemptStateOut`: advances past the answered current question; no way back. Unanswered → 409 `CURRENT_QUESTION_UNANSWERED` (use `skip-current`); no current question → 409 `NO_CURRENT_QUESTION`. Same paused/timed-out/not-active errors as answering.
- `POST /candidate/attempts/{attempt_id}/submit`
- `POST /candidate/attempts/{attempt_id}/events`

## Recording

- `POST /candidate/attempts/{attempt_id}/recordings/start`
- `POST /candidate/recordings/{recording_id}/complete`
- `POST /candidate/attempts/{attempt_id}/recording-events`

## HR Review

- `GET /hr/attempts` (optional query filters: `attempt_status`, `recording_complete`, and `decision`)
- `GET /hr/attempts/{attempt_id}`
- `PUT /hr/attempts/{attempt_id}/decision`
- `GET /hr/recordings/{recording_id}/playback`
- `GET /hr/reports/excel?exam_id={exam_id}`

## AI

- `POST /hr/attempts/{attempt_id}/ai-summary`
- `POST /hr/reports/query`

## Error format

Intentional 4xx errors (`HTTPException`) and 500 errors use this envelope:

```json
{"error": {"code": "SOME_CODE", "message": "Human readable message."}}
```

Validation errors (422, `RequestValidationError`) currently keep FastAPI's default format: `{"detail": [...]}`.

Unexpected server errors (HTTP 500) are generic and add an `error_id` (8 hex chars) that matches a server log line:

```json
{"error": {"code": "INTERNAL_ERROR", "message": "Internal server error.", "error_id": "a1b2c3d4"}}
```

- 500 responses carry CORS headers for allowed origins, so the frontend can read the body.
- Show `error.error_id` in the UI error message so bug reports can be traced.
- 4xx responses are unchanged and have no `error_id`.

## Response rules

Candidate APIs must never expose:

- correct option id
- correct option text
- question score
- answer key

AI natural-language reporting is restricted to:

1. attempt counts by status
2. mean/min/max score for an exam, excluding cancelled/not-started attempts
3. attempts with most events
4. attempts with incomplete recordings

Unsupported questions return an explicit unsupported response and do not fabricate numbers or records.

## Implemented MVP additions

- `POST /candidate/recordings/{recording_id}/upload?sequence={n}&chunk_id={uuid}` — local/demo recording upload. `sequence` (non-negative integer) and `chunk_id` (UUID) are required; identical retries are idempotent.
- `GET /hr/recordings/{recording_id}/file` — authenticated HR playback file for local/demo storage.

### Candidate session boundary

After successful identity verification, the backend sets an HttpOnly candidate session cookie bound to the attempt. Candidate attempt APIs require that cookie; the raw invitation token is not reused for every answer request.


## Recording pause and candidate sessions

- Candidate attempt responses include `paused_at` (nullable). When populated, the server has paused answer acceptance and the candidate countdown is frozen.
- `PUT /api/v1/candidate/attempts/{attempt_id}/answers/{question_id}` returns HTTP 409 with error code `RECORDING_PAUSED` while the attempt is paused.
- `POST /api/v1/candidate/attempts/{attempt_id}/events` accepts recording interruption and recovery events. The server timestamps interruptions/recovery and computes the recovered pause duration.
- A pause that reaches 120 seconds transitions the attempt to `INTERRUPTED`; expiry is evaluated on the next candidate or HR request.
- Candidate cookies include a signed session ID. A recent active session blocks another browser with `CONCURRENT_SESSION`; a replaced browser receives `SESSION_REPLACED`.
- `POST /api/v1/candidate/attempts/{attempt_id}/submit` remains permitted while paused and closes the pause.

## HR Excel and AI reports

- `GET /api/v1/hr/reports/excel?exam_id={exam_id}` exports the expanded FR-28 workbook, with question-answer columns, Tehran-local timestamps, recording gaps and HR decisions. The filename is returned in `Content-Disposition`, which CORS exposes to allowed origins.
- `POST /api/v1/hr/attempts/{attempt_id}/ai-summary` sends only event type, Tehran-local time and duration to the optional AI provider. Event metadata is excluded.
- `POST /api/v1/hr/reports/query` supports the existing four report intents and returns computed results with a Persian answer or deterministic fallback.


## HR dashboard summary

- `GET /api/v1/hr/dashboard/summary` returns the number of published exams, candidate registrations, completed attempts, and finalized attempts awaiting an HR decision.

 
## HR investigator agent (Spec 08)

- `POST /api/v1/hr/agent/investigate` requires an HR session (401 when unauthenticated) and ownership of the requested exam (404 otherwise).
- The endpoint is read-only. It loads an exam snapshot and executes an allowlisted planner; it performs no DB writes. With `AI_ENGINE=provider` and a configured key the LLM planner (Spec 09) makes one chat-completion call per planner turn; otherwise no external network call is made.
- Request: `{ "exam_id": "<uuid>", "question": "<Persian investigation question>" }`; question length is 1–500 characters.
- Response contains `planner: "rules" | "llm"`, `model` (string, the configured `AI_MODEL` when the LLM planner produced the result, else `null`), `fallback_reason` (`null`, or a short English code such as `invalid_json`, `unknown_tool`, `bad_args`, `http_error`, `timeout`, `budget_exceeded`, `verdict_text`, `invented_number` when the LLM planner failed and the result was produced by the rules; then `planner` is `"rules"`), goal, supported flag, plan/act/observe/replan/finish steps, a Persian answer, evidence rows and a mandatory human-review disclaimer.
- Each evidence row includes the current `decision` (`ACCEPT`, `REJECT`, `NEEDS_REVIEW`, or `null` when no HR decision is recorded); this is read-only snapshot data and is not changed by the agent.
- Unsupported questions return `supported=false`, no evidence and no fabricated metrics.
- Candidate name is returned only to the authenticated owning HR user for display. It is never sent to a language model: the LLM planner sees only refs (`A1`, `A2`, … mapped server-side) with status, score_pct, recording, event_counts, event_total, gap_ms and decision, plus the HR question and goal kind.
- After all guards pass, every ref (`A1`, `A2`, …) in the model's `answer_fa` and step texts is replaced server-side with the candidate name from the snapshot; a ref that does not exist triggers the rules fallback (`bad_args`). The model itself never receives names.
- Evidence is always built by the backend from the validated picks; model text never becomes evidence. Unsupported questions never call the model.
- The UI must label the planner (rule-based or language model with its model name), show a note when `fallback_reason` is set, and must not describe its prioritization as a cheating verdict or hiring recommendation.


## HR executive dashboard analytics

- `GET /api/v1/hr/dashboard/analytics` returns organization-scoped aggregate metrics for every exam, including candidate registrations, attempt counts by status, finalized-attempt completion rate, valid scored-attempt average percentage, HR decision counts, and finalized attempts awaiting an HR decision.
- The endpoint finalizes due attempts before aggregation, matching the existing dashboard summary and HR attempt-list behavior.
- Candidate totals represent exam registrations, not deduplicated people across multiple exams. The start rate counts attempts in `IN_PROGRESS`, `SUBMITTED`, `TIMED_OUT`, or `INTERRUPTED` against registrations; `NOT_STARTED` and `CANCELLED` are excluded. The organization-wide rate is weighted by registration count.
- Score averages include only attempts with a non-null score and a positive maximum score; the organization-wide average is weighted by scored-attempt count.
- Completion includes `SUBMITTED`, `TIMED_OUT`, and `INTERRUPTED`. Pending HR decisions include only those finalized states with no current HR decision. These analytics are descriptive and do not produce hiring recommendations.

## Question author agent and knowledge base (Spec 11, extra beyond the MVP)

An extra beyond the MVP that conflicts with okala-exam.pdf §7.6 / DD-21. Gated by `AI_QUESTION_AGENT_ENABLED` (default `false`; set `true` only after an explicit product decision to enable this extra beyond the MVP). Each model call uses `AI_QUESTION_AGENT_TIMEOUT_SECONDS` (default 120); a whole suggest run is capped at 300 s. All routes require an HR session and are scoped to the HR user's organization; resources of another organization answer 404.

- `GET /api/v1/hr/features` → `{ "question_agent": bool }`. Always available (HR session required); the frontend hides the feature when false.
- When the flag is off, every route below returns 404 `{ "error": { "code": "FEATURE_DISABLED" } }`, before authentication.
- `POST /api/v1/hr/knowledge/documents` → 201. Body JSON `{ "title": 1..200, "text": non-empty, ≤ 200 KB }` (`source_type: "TEXT"`) or `multipart/form-data` with `file` (`.txt` → `TEXT`, `.md` → `MARKDOWN`, ≤ 200 KB, UTF-8) and optional `title` (default: file name without extension). Other types/sizes/encodings → 422 (`KNOWLEDGE_FILE_TYPE`, `KNOWLEDGE_FILE_TOO_LARGE`, `KNOWLEDGE_FILE_ENCODING`, `KNOWLEDGE_FILE_REQUIRED`, `KNOWLEDGE_DOCUMENT_INVALID`). Response `{ id, title, source_type, char_count, chunk_count, is_active, is_sample, created_at }`.
- `GET /api/v1/hr/knowledge/documents` → active documents, same shape, never the full text.
- `DELETE /api/v1/hr/knowledge/documents/{id}` → 200, soft delete (`is_active=false`); its chunks are never retrieved again. 404 `KNOWLEDGE_DOCUMENT_NOT_FOUND`.
- `POST /api/v1/hr/question-author/suggest` body `{ brief: 5..500, skill?: ≤120, category_id?: uuid (own org, else 404), difficulty: EASY|MEDIUM|HARD, count: 1..5 }` → HTTP 200 `{ status: "ok"|"unavailable", message_fa? (when unavailable), batch_id, grounded, model, steps: [{ kind: retrieve|generate|validate|critique|regenerate|done, text_fa }], suggestions: [Suggestion], dropped: [{ reason_fa }] }`. `unavailable` (provider timeout/HTTP error/invalid JSON after one retry/300 s budget, or `AI_ENGINE != provider`) creates no rows. Survivors are stored as `PENDING`.
- Suggestion: `{ id, batch_id, status, text, options: [4 strings], correct_option_index: 0..3, rationale_fa, grounded, sources: [{ id: chunk uuid, document_title, excerpt ≤ 200 chars }], critique_fa, difficulty, skill, category_id, bank_item_id, model, created_at, decided_at }`. These are HR-only responses; suggestions are never exposed to candidates.
- `GET /api/v1/hr/question-author/suggestions?status=PENDING|ACCEPTED|REJECTED` (default `PENDING`) → up to 100, newest first.
- `POST /api/v1/hr/question-author/suggestions/{id}/accept` body `{ score (required, > 0), text?, options?: [2..6 strings], correct_option_index?, category_id?, difficulty?, skill? }` → 200 `{ suggestion, bank_item: QuestionBankItemOut }`. Edits are validated with `QuestionBankItemCreate` (422 `INVALID_SUGGESTION_EDIT`) and the item is created by the same helper as `POST /question-bank` (options in order, `display_order` 1..n, exactly one correct, organization and `created_by` of the HR user). A decided suggestion → 409 `SUGGESTION_ALREADY_DECIDED`; unknown/other org → 404 `SUGGESTION_NOT_FOUND`.
- `POST /api/v1/hr/question-author/suggestions/{id}/reject` → 200 Suggestion with `status: "REJECTED"`; 409 when already decided.
- Sent to the language model: brief, skill, category name, difficulty, count, retrieved chunk texts (wrapped as `<source id="Kn">`), and the agent's own drafts. Never: existing bank/exam questions, options or keys, candidate data, organization name, the API key (only in the Authorization header).
