# مدل داده و روابط اصلی Okala MVP

این ERD از مدل‌های فعلی `backend/app/models.py` خلاصه شده است.

## جدول‌ها

- `organizations`
- `system_admins`
- `question_categories`
- `question_bank_items`
- `question_bank_options`

- `hr_users` (دارای `organization_id`)
- `exams`
- `questions` (دارای `bank_item_id` اختیاری)
- `options`
- `candidates`
- `candidate_links`
- `attempts`
- `attempt_questions`
- `answers`
- `events`
- `recordings`
- `hr_decisions`

## روابط

```text
Organization 1---N HRUser
Organization 1---N Exam
Organization 1---N QuestionCategory
Organization 1---N QuestionBankItem
QuestionCategory 1---N QuestionCategory (parent/child)
QuestionBankItem 1---N QuestionBankOption
QuestionBankItem 1---N Question (exam snapshots)
QuestionBankOption: at most one correct option per bank item (partial unique index)
SystemAdmin (global, isolated from HRUser)
```


```text
HRUser 1---N Exam (creator/audit)
Organization 1---N HRUser
Organization 1---N Exam
Exam 1---N Question
Question 1---N Option
Exam 1---N Candidate
Candidate 1---0..1 CandidateLink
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

## محدودیت‌های مهم مدل

- مدت آزمون بین ۲۰ تا ۲۵ دقیقه است.
- زمان پایان اعتبار لینک باید بعد از زمان شروع آن باشد.
- داوطلب باید حداقل ایمیل یا تلفن داشته باشد.
- برای هر ترکیب آزمون و داوطلب، CandidateLink یکتا است.
- برای هر ترکیب آزمون و داوطلب، Attempt یکتا است.
- برای هر Attempt و سؤال، پاسخ یکتا است.
- ترتیب هر سؤال در Attempt یکتا و پایدار است.
- ضبط‌ها می‌توانند چند segment از نوع CAMERA و SCREEN داشته باشند؛ یکتایی بر اساس `attempt_id + type + segment_no` است، نه صرفاً نوع ضبط.
- برای هر Attempt حداکثر یک HRDecision نگهداری می‌شود.
- Candidate API نباید کلید پاسخ یا بارم سؤال را افشا کند.
- بایت‌های ضبط در PostgreSQL ذخیره نمی‌شوند؛ دیتابیس فقط metadata و `storage_key` را نگه می‌دارد.

## فیلدهای مهم Attempt

- وضعیت، زمان شروع، deadline و زمان پایان
- `paused_at` برای توقف ضبط
- `active_session_id` و `session_seen_at` برای کنترل نشست فعال
- نمره و بیشینه نمره
- وضعیت کلی ضبط
- رضایت و نسخه رضایت
- اطلاعات preflight به‌صورت JSONB

## امنیت توکن دعوت

در `candidate_links` مقدار `token_hash` برای lookup و مقدار `token_encrypted` برای بازیابی رمز‌شده توکن در جریان مدیریت لینک وجود دارد. کلید رمزنگاری به تنظیمات محرمانه وابسته است؛ تغییر کلید ممکن است نیازمند صدور مجدد امن لینک باشد.
