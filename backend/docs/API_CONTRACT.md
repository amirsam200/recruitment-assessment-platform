# Okala MVP API Contract

Base path: `/api/v1`

## Auth

- `POST /auth/login`
- `POST /auth/logout`
- `GET /auth/me`

## HR Exam Management

- `POST /exams`
- `GET /exams`
- `GET /exams/{exam_id}`
- `PATCH /exams/{exam_id}`
- `POST /exams/{exam_id}/publish`
- `POST /exams/{exam_id}/cancel`

### Exam Details Response

`GET /exams/{exam_id}` returns `ExamDetailOut` for the authenticated HR user.

The response includes:

- Exam metadata: `id`, `title`, `status`, `duration_minutes`, `link_start_at`, `link_end_at`.
- `questions`: list of questions belonging to the exam.
- Each question includes `id`, `text`, `image_url`, `score`, `correct_option_id`, and `options`.
- Each option includes `id`, `text`, `image_url`, and `display_order`.

**Security:** This endpoint is HR-authenticated and ownership-checked. The `correct_option_id` field must never be exposed through candidate-facing endpoints.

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
- Uploaded images are served from `/uploads/{filename}` for display in the candidate interface.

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
- `PUT /candidate/attempts/{attempt_id}/answers/{question_id}`
- `POST /candidate/attempts/{attempt_id}/submit`
- `POST /candidate/attempts/{attempt_id}/events`

## Recording

- `POST /candidate/attempts/{attempt_id}/recordings/start`
- `POST /candidate/recordings/{recording_id}/complete`
- `POST /candidate/attempts/{attempt_id}/recording-events`

## HR Review

- `GET /hr/attempts`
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

- `POST /candidate/recordings/{recording_id}/upload` — local/demo recording upload.
- `GET /hr/recordings/{recording_id}/file` — authenticated HR playback file for local/demo storage.

### Candidate session boundary

After successful identity verification, the backend sets an HttpOnly candidate session cookie bound to the attempt. Candidate attempt APIs require that cookie; the raw invitation token is not reused for every answer request.
