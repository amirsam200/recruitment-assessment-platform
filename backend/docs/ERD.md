# Okala MVP ERD

## Tables

- `hr_users`
- `exams`
- `questions`
- `options`
- `candidates`
- `candidate_links`
- `attempts`
- `attempt_questions`
- `answers`
- `events`
- `recordings`
- `hr_decisions`

## Core relationships

```text
HRUser 1---N Exam
Exam 1---N Question
Question 1---N Option
Exam 1---N Candidate
Candidate 1---1 CandidateLink
CandidateLink 1---0..1 Attempt
Exam 1---N Attempt
Candidate 1---N Attempt
Attempt 1---N AttemptQuestion
AttemptQuestion N---1 Question
Attempt 1---N Answer
Attempt 1---N Event
Attempt 1---N Recording
Attempt 1---0..1 HRDecision
HRUser 1---N HRDecision
```

## Important constraints

- Exam duration: 20..25 minutes.
- Exam link end must be after link start.
- Candidate must have at least one of email/phone.
- One candidate link per exam/candidate.
- One Attempt per exam/candidate in MVP.
- One Answer per attempt/question.
- One Recording per attempt/type.
- One HRDecision per attempt.
- AttemptQuestion position is unique within an attempt.
- Candidate-facing question schema never exposes answer key or score.
- Recording bytes are not stored in PostgreSQL; only storage metadata/key is stored.
