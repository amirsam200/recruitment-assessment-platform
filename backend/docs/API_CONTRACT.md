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

## Questions

- `POST /exams/{exam_id}/questions`
- `PATCH /questions/{question_id}`
- `DELETE /questions/{question_id}`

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
