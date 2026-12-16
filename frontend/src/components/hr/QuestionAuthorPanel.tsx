"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type {
  QuestionAuthorStepKind,
  QuestionBankDifficulty,
  QuestionCategory,
  QuestionSuggestion,
  QuestionSuggestionAccept,
  QuestionSuggestResponse,
} from "@/types/question-bank";

// Spec 11: extra beyond the MVP; only rendered when GET /hr/features says question_agent=true.
const BEYOND_MVP_BADGE = "قابلیت فراتر از MVP (DD-21)";
const RESPONSIBILITY_NOTE = "پیشنهاد هوش مصنوعی است؛ مسئولیت تأیید نهایی با HR است.";
const NO_FALLBACK_NOTE = "این قابلیت فقط با مدل زبانی کار می‌کند و جایگزین قانون‌محور ندارد.";

const difficultyLabels: Record<QuestionBankDifficulty, string> = { EASY: "آسان", MEDIUM: "متوسط", HARD: "دشوار" };
const stepLabels: Record<QuestionAuthorStepKind, string> = {
  retrieve: "بازیابی",
  generate: "تولید",
  validate: "اعتبارسنجی",
  critique: "نقد",
  regenerate: "بازنویسی",
  done: "پایان",
};
const optionLetters = ["الف", "ب", "ج", "د", "هـ", "و"];

type Props = {
  categories: QuestionCategory[];
  categoryLabels: Map<string, string>;
  onAccepted: (message: string) => void;
};

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

function SuggestionCard({
  suggestion,
  categories,
  categoryLabels,
  onDecided,
}: {
  suggestion: QuestionSuggestion;
  categories: QuestionCategory[];
  categoryLabels: Map<string, string>;
  onDecided: (id: string, message: string, accepted: boolean) => void;
}) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(suggestion.text);
  const [options, setOptions] = useState<string[]>(suggestion.options);
  const [correctIndex, setCorrectIndex] = useState(suggestion.correct_option_index);
  const [score, setScore] = useState("1");
  const [categoryId, setCategoryId] = useState(suggestion.category_id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const edited = text !== suggestion.text
    || correctIndex !== suggestion.correct_option_index
    || options.some((option, index) => option !== suggestion.options[index]);

  async function accept() {
    const scoreValue = Number(score);
    if (!Number.isFinite(scoreValue) || scoreValue <= 0) {
      setError("نمره باید عددی بزرگ‌تر از صفر باشد.");
      return;
    }
    const payload: QuestionSuggestionAccept = { score: scoreValue };
    if (edited) {
      payload.text = text.trim();
      payload.options = options.map(option => option.trim());
      payload.correct_option_index = correctIndex;
    }
    if (categoryId !== (suggestion.category_id ?? "")) payload.category_id = categoryId || null;
    setBusy(true);
    setError("");
    try {
      await api.acceptQuestionSuggestion(suggestion.id, payload);
      onDecided(suggestion.id, "سؤال پس از تأیید HR به بانک سؤالات اضافه شد.", true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(errorText(err, "افزودن سؤال به بانک ناموفق بود."));
    } finally {
      setBusy(false);
    }
  }

  async function reject() {
    setBusy(true);
    setError("");
    try {
      await api.rejectQuestionSuggestion(suggestion.id);
      onDecided(suggestion.id, "پیشنهاد رد شد.", false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(errorText(err, "رد پیشنهاد ناموفق بود."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="card stack question-author-card" style={{ gap: 12, boxShadow: "none" }}>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <span className="badge">{difficultyLabels[suggestion.difficulty]}</span>
        {suggestion.skill && <span className="badge">{suggestion.skill}</span>}
        {suggestion.grounded
          ? <span className="badge success">مستند به دانش سازمان</span>
          : <span className="badge warning">بدون منبع سازمانی</span>}
      </div>

      {editing ? (
        <div className="field">
          <label htmlFor={`suggestion-text-${suggestion.id}`}>متن سؤال</label>
          <textarea id={`suggestion-text-${suggestion.id}`} rows={3} value={text} maxLength={1000} onChange={e => setText(e.target.value)} />
        </div>
      ) : (
        <p style={{ margin: 0, fontWeight: 700, lineHeight: 1.9 }}>{text}</p>
      )}

      <ol className="stack" style={{ gap: 6, margin: 0, paddingInlineStart: 0, listStyle: "none" }} aria-label="گزینه‌ها">
        {options.map((option, index) => (
          <li key={index} style={{ display: "flex", gap: 8, alignItems: "center" }}>
            {editing ? (
              <>
                <input
                  type="radio"
                  name={`correct-${suggestion.id}`}
                  checked={correctIndex === index}
                  onChange={() => setCorrectIndex(index)}
                  aria-label={`گزینه‌ی ${optionLetters[index]} پاسخ درست است`}
                />
                <input
                  value={option}
                  maxLength={300}
                  onChange={e => setOptions(current => current.map((value, i) => (i === index ? e.target.value : value)))}
                  aria-label={`گزینه‌ی ${optionLetters[index]}`}
                />
              </>
            ) : (
              <span className={index === correctIndex ? "badge success" : "badge"} style={{ fontSize: 13, fontWeight: index === correctIndex ? 800 : 500 }}>
                {optionLetters[index]}) {option}{index === correctIndex ? " ✓ پاسخ درست" : ""}
              </span>
            )}
          </li>
        ))}
      </ol>

      {suggestion.rationale_fa && <p className="muted" style={{ margin: 0 }}><strong>دلیل پاسخ:</strong> {suggestion.rationale_fa}</p>}

      {suggestion.sources.length > 0 ? (
        <details>
          <summary className="muted">منابع ({suggestion.sources.length.toLocaleString("fa-IR")})</summary>
          <ul className="stack" style={{ gap: 8, marginTop: 8 }}>
            {suggestion.sources.map(source => (
              <li key={source.id}>
                <strong>{source.document_title}</strong>
                <p className="muted" style={{ margin: "4px 0 0", whiteSpace: "pre-wrap" }}>{source.excerpt}…</p>
              </li>
            ))}
          </ul>
        </details>
      ) : (
        <p className="muted" style={{ margin: 0 }}>این سؤال بدون منبع سازمانی و از دانش عمومی مدل نوشته شده است.</p>
      )}

      {suggestion.critique_fa && <div className="hr-report-note"><strong>نقد مدل:</strong> {suggestion.critique_fa}</div>}

      {error && <div className="error" role="alert">{error}</div>}

      <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "end" }}>
        <div className="field" style={{ width: 110 }}>
          <label htmlFor={`suggestion-score-${suggestion.id}`}>نمره</label>
          <input id={`suggestion-score-${suggestion.id}`} type="number" min="0.25" step="0.25" value={score} onChange={e => setScore(e.target.value)} />
        </div>
        <div className="field" style={{ minWidth: 180 }}>
          <label htmlFor={`suggestion-category-${suggestion.id}`}>دسته‌بندی</label>
          <select id={`suggestion-category-${suggestion.id}`} value={categoryId} onChange={e => setCategoryId(e.target.value)}>
            <option value="">بدون دسته‌بندی</option>
            {categories.map(category => <option key={category.id} value={category.id}>{categoryLabels.get(category.id) ?? category.name}</option>)}
          </select>
        </div>
        <button className="btn secondary" type="button" onClick={() => setEditing(value => !value)} disabled={busy}>
          {editing ? "پایان ویرایش" : "ویرایش"}
        </button>
        <button className="btn primary" type="button" onClick={() => void accept()} disabled={busy}>
          {busy ? "در حال ثبت..." : "تأیید و افزودن به بانک"}
        </button>
        <button className="btn secondary" type="button" onClick={() => void reject()} disabled={busy}>رد</button>
      </div>
    </article>
  );
}

export default function QuestionAuthorPanel({ categories, categoryLabels, onAccepted }: Props) {
  const router = useRouter();
  const [brief, setBrief] = useState("");
  const [skill, setSkill] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [difficulty, setDifficulty] = useState<QuestionBankDifficulty>("MEDIUM");
  const [count, setCount] = useState(3);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<QuestionSuggestResponse | null>(null);
  const [pending, setPending] = useState<QuestionSuggestion[]>([]);
  const [notice, setNotice] = useState("");
  const requestIdRef = useRef(0);

  const loadPending = useCallback(async () => {
    try {
      setPending(await api.getQuestionSuggestions("PENDING"));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(errorText(err, "دریافت پیشنهادهای در انتظار ناموفق بود."));
    }
  }, [router]);

  useEffect(() => {
    void loadPending();
  }, [loadPending]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (running || brief.trim().length < 5) return;
    const requestId = ++requestIdRef.current;
    setRunning(true);
    setError("");
    setNotice("");
    setResult(null);
    try {
      const response = await api.suggestQuestions({
        brief: brief.trim(),
        skill: skill.trim() || null,
        category_id: categoryId || null,
        difficulty,
        count,
      });
      if (requestId !== requestIdRef.current) return;
      setResult(response);
      if (response.suggestions.length) {
        const fresh = new Set(response.suggestions.map(s => s.id));
        setPending(current => [...response.suggestions, ...current.filter(s => !fresh.has(s.id))]);
      }
    } catch (err) {
      if (requestId !== requestIdRef.current) return;
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(errorText(err, "درخواست پیشنهاد سؤال ناموفق بود."));
    } finally {
      if (requestId === requestIdRef.current) setRunning(false);
    }
  }

  function decided(id: string, message: string, accepted: boolean) {
    setPending(current => current.filter(s => s.id !== id));
    setNotice(message);
    if (accepted) onAccepted(message);
  }

  return (
    <section id="question-author" className="card stack question-author-panel" aria-labelledby="question-author-title">
      <div className="section-heading">
        <div>
          <h2 id="question-author-title" className="title">پیشنهاد سؤال با هوش مصنوعی</h2>
          <p className="subtitle">ایجنت از دانش ثبت‌شده‌ی سازمان بخش‌های مرتبط را پیدا می‌کند، پیش‌نویس می‌نویسد، در کد اعتبارسنجی و با مدل نقد می‌کند. هیچ سؤالی بدون تأیید شما وارد بانک نمی‌شود.</p>
        </div>
        <span className="badge warning">{BEYOND_MVP_BADGE}</span>
      </div>
      <div className="hr-report-note" role="note">{RESPONSIBILITY_NOTE} {NO_FALLBACK_NOTE}</div>

      <form className="stack" style={{ gap: 12 }} onSubmit={submit}>
        <div className="field">
          <label htmlFor="author-brief">موضوع و توضیح کوتاه</label>
          <textarea id="author-brief" rows={3} maxLength={500} value={brief} onChange={e => setBrief(e.target.value)}
            placeholder="مثلاً روال رسیدگی به کالای مرجوعی در انبار" disabled={running} />
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 12 }}>
          <div className="field">
            <label htmlFor="author-skill">مهارت</label>
            <input id="author-skill" maxLength={120} value={skill} onChange={e => setSkill(e.target.value)} placeholder="مثلاً انبارداری" disabled={running} />
          </div>
          <div className="field">
            <label htmlFor="author-category">دسته‌بندی</label>
            <select id="author-category" value={categoryId} onChange={e => setCategoryId(e.target.value)} disabled={running}>
              <option value="">بدون دسته‌بندی</option>
              {categories.map(category => <option key={category.id} value={category.id}>{categoryLabels.get(category.id) ?? category.name}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="author-difficulty">سطح دشواری</label>
            <select id="author-difficulty" value={difficulty} onChange={e => setDifficulty(e.target.value as QuestionBankDifficulty)} disabled={running}>
              {(Object.keys(difficultyLabels) as QuestionBankDifficulty[]).map(value => <option key={value} value={value}>{difficultyLabels[value]}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="author-count">تعداد</label>
            <select id="author-count" value={count} onChange={e => setCount(Number(e.target.value))} disabled={running}>
              {[1, 2, 3, 4, 5].map(value => <option key={value} value={value}>{value.toLocaleString("fa-IR")}</option>)}
            </select>
          </div>
        </div>
        <div>
          <button className="btn primary" type="submit" disabled={running || brief.trim().length < 5}>
            {running ? "در حال طراحی سؤال…" : "پیشنهاد بده"}
          </button>
        </div>
      </form>

      {running && <div className="agent-run-status" role="status">در حال طراحی سؤال… (معمولاً حدود یک و نیم دقیقه طول می‌کشد)</div>}
      {error && <div className="error" role="alert">{error}</div>}
      {notice && <div className="success" role="status">{notice}</div>}

      {result && (
        <div className="stack" style={{ gap: 10 }}>
          {result.status === "unavailable" && <div className="warning" role="alert">{result.message_fa}</div>}
          {result.steps.length > 0 && (
            <ol className="agent-trace" aria-label="مراحل ایجنت">
              {result.steps.map((step, index) => (
                <li key={index} className={`agent-step${step.kind === "done" ? " agent-step-finish" : ""}`}>
                  <span className="agent-step-kind">{stepLabels[step.kind] ?? step.kind}</span>
                  <div><p>{step.text_fa}</p></div>
                </li>
              ))}
            </ol>
          )}
          {result.dropped.length > 0 && (
            <details>
              <summary className="muted">پیش‌نویس‌های کنارگذاشته ({result.dropped.length.toLocaleString("fa-IR")})</summary>
              <ul>{result.dropped.map((item, index) => <li key={index} className="muted">{item.reason_fa}</li>)}</ul>
            </details>
          )}
          {result.model && <small className="muted">مدل: <span dir="ltr">{result.model}</span>{result.grounded ? "" : " — حالت عمومی، بدون منبع سازمانی"}</small>}
        </div>
      )}

      <div className="stack" style={{ gap: 12 }}>
        <h3 style={{ margin: 0 }}>پیشنهادهای در انتظار تصمیم HR ({pending.length.toLocaleString("fa-IR")})</h3>
        {pending.length === 0 && <p className="muted" style={{ margin: 0 }}>پیشنهادی در انتظار نیست.</p>}
        {pending.map(suggestion => (
          <SuggestionCard key={suggestion.id} suggestion={suggestion} categories={categories} categoryLabels={categoryLabels} onDecided={decided} />
        ))}
      </div>
    </section>
  );
}
