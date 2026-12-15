# Spec 09 — LLMPlanner for the HR Investigator agent

Status: Approved (Amirsam, 2026-12-15). Branch: `feat/llm-planner-and-support` (from fresh `main`).
Source of truth: okala-exam.pdf (AI rules: no cheating verdict, numbers come from backend, model never sees question/answer/key text).
Depends on: Spec 08 (agent, `Planner` Protocol, read-only tools), Spec 05 (`services/ai.py::_chat`, `AI_ENGINE`, `VERDICT_TERMS`).

## 1. Goal
When `AI_ENGINE=provider` and `AI_BASE_URL` + `AI_API_KEY` are set, the investigator agent uses a real language model to choose the next tool (Plan → Act → Observe → Replan). With no key, or on ANY model failure, behaviour is exactly Spec 08 (RuleBasedPlanner). The API key lives only in `backend/.env` (never in code, tests, logs, responses, docs).

## 2. Design
- Make the planner interface async: `async def next_step(goal, trace) -> Step | Finish`. `RuleBasedPlanner` gets a trivial async wrapper; `run_investigation` becomes `async`; the route awaits it. All Spec 08 tests keep passing (adapt to async only).
- New `services/agent/llm_planner.py` with `class LLMPlanner` (`name = "llm"`). Each turn sends exactly ONE chat completion via the existing `ai._chat` (OpenAI-compatible, timeout hard-capped at 15s, temperature 0, `_transport` test hook); HTTP errors, unsupported JSON mode and invalid JSON fall back without retry.
- Prompt (system, Persian+English OK): role = HR investigation planner; list of allowed tools with their argument schemas (exactly the Spec 08 tool registry, read-only); rules: answer only with JSON, never state or imply cheating, never invent numbers, max steps.
- User content = goal kind + HR question + compact trace of previous steps (tool name, args, result rows). **Privacy filter before sending (mandatory):** rows sent to the model contain only `ref` (stable short label like `A1`, `A2` mapped server-side to attempt_id), `status`, `score_pct`, `recording`, `event_counts`, `event_total`, `gap_ms`, `decision`. NEVER send candidate names, email, phone, raw attempt UUID, event metadata, or assessment question/answer/option/key text. The HR free-text query may be sent only after redacting candidate names known in the exam snapshot, email addresses, phone-like/long numeric identifiers and UUIDs. The UI must warn HR not to include personal information; this heuristic redaction is not a guarantee of complete anonymization.
- Model reply JSON, one of:
  - `{"action":"call","tool":"<name>","args":{...},"why_fa":"..."}`
  - `{"action":"finish","answer_fa":"...","picks":["A1","A3"]}`
- Validation (code, not model): tool must be in registry; args type/range-checked (percent 0..100, limit 1..20, refs must exist); `picks` mapped back to real attempt ids. Invalid JSON / unknown tool / bad args / HTTP error / timeout → **switch to RuleBasedPlanner for the rest of this investigation** (restart from goal with empty trace is OK) and set `fallback_reason` (short English code, e.g. `invalid_json`, `timeout`, `http_error`, `bad_args`).
- Guards on `answer_fa` (and every `why_fa`): (a) `VERDICT_TERMS` / `has_verdict` → discard, use rules finish text; (b) **every number** (Persian or Latin digits) in `answer_fa` must appear in some tool result of this trace, else discard and use rules finish text. Evidence list is always built by code from `picks` (Spec 08 `_evidence`), never copied from model text.
- Same caps as Spec 08 (`max_steps=8` tool calls + hard turn cap). One investigation must finish in ≤ 60s total; on budget overrun → fallback.
- Unsupported question: keep Spec 08 behaviour (classify_goal → None → `supported=false`, no numbers). Do NOT add free-form goals in this spec.
- Factory `make_planner()` in `llm_planner.py`: returns `LLMPlanner()` if `AI_ENGINE == "provider" and provider_configured()`, else `RuleBasedPlanner()`. Route uses it.

## 3. API change (backward compatible)
`POST /api/v1/hr/agent/investigate` response adds: `planner: "llm" | "rules"` (existing field, now may be "llm"), `model: str | null` (AI_MODEL when llm used), `fallback_reason: str | null`. If a fallback happened, `planner` = `"rules"` and `fallback_reason` set. Update `API_CONTRACT.md`.

## 4. Frontend (/hr/reports agent section) — minimal
Label shows: `planner=="llm"` → «برنامه‌ریز: مدل زبانی (<model>)»; `"rules"` → «برنامه‌ریز: قانون‌محور، بدون مدل زبانی»; if `fallback_reason` → small grey note «مدل در دسترس نبود؛ نتیجه با قوانین ثابت تولید شد». Nothing else changes. `npx tsc --noEmit` clean.

## 5. Acceptance
- AC1 No key / AI_ENGINE=rules → response identical to Spec 08 (`planner="rules"`, `fallback_reason=null`).
- AC2 MockTransport returning valid call→call→finish JSON → `planner="llm"`, steps reflect model choices, evidence from code.
- AC3 Captured request bodies contain no candidate name, no email, no phone number, no raw attempt UUID, no assessment question/answer/option/key text; include an HR query deliberately containing seeded candidate names and direct identifiers and assert those values are redacted. The sanitized HR intent may remain.
- AC4 Invalid JSON / unknown tool / bad args / 500 / timeout → each falls back, `fallback_reason` set, result still correct.
- AC5 Model answer with a verdict term or an invented number → replaced by rules text.
- AC6 API key never appears in logs or responses (caplog test).
- AC7 Full test suite green; tsc clean.
- AC8 Manual (Amirsam, with real key): run the 4 Spec 08 scenarios once, append results to `backend/docs/AGENT_DEMO.md` under «اجرای واقعی با مدل زبانی» (model name, steps, fallback yes/no). Do NOT paste the key anywhere.

## 6. Docs
Update `ARCHITECTURE.md` (agent section: LLMPlanner + fallback + privacy filter), `LIMITATIONS.md` (model may choose a weaker path; numbers still from backend), `HR_GUIDE.md` (how to read the planner label).
