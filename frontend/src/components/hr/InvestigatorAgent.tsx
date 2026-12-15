"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { AgentInvestigationOut, AgentStepKind } from "@/types/api";

const STEP_DELAY_MS = 400; // display only; all data comes from one API response

const samples = [
  "کدام داوطلب‌ها نمره‌ی خوب گرفتند ولی ضبطشان ناقص است؟",
  "کدام تلاش‌ها نیاز به بازبینی دارند؟",
  "کدام نفرات نمره بالا دارند ولی زیاد تب را عوض کردند؟",
  "کدام تلاش‌ها هنوز تصمیم ندارند؟",
];

const stepLabels: Record<AgentStepKind, string> = {
  plan: "برنامه",
  act: "ابزار",
  observe: "مشاهده",
  replan: "بازبرنامه‌ریزی",
  finish: "نتیجه",
};

const decisionLabels: Record<string, string> = {
  ACCEPT: "پذیرفته‌شده",
  REJECT: "ردشده",
  NEEDS_REVIEW: "نیازمند بازبینی",
};

const statusLabels: Record<string, string> = {
  Submitted: "تحویل‌شده",
  "Timed Out": "پایان زمان",
  Interrupted: "قطع‌شده",
  "In Progress": "در حال انجام",
  "Not Started": "شروع‌نشده",
  Cancelled: "لغوشده",
};

const PLANNER_LABEL = "برنامه‌ریز: قانون‌محور، بدون مدل زبانی";
const FALLBACK_NOTE = "مدل در دسترس نبود؛ نتیجه با قوانین ثابت تولید شد";

function plannerLabel(result: AgentInvestigationOut | null): string {
  if (result?.planner === "llm") return `برنامه‌ریز: مدل زبانی (${result.model ?? ""})`;
  return PLANNER_LABEL;
}
const DISCLAIMER = "این فهرست پیشنهاد بازبینی است، نه حکم. رخداد نشانه‌ی بازبینی است نه اثبات تقلب؛ تصمیم با HR است.";

export default function InvestigatorAgent({ examId }: { examId: string }) {
  const router = useRouter();
  const [question, setQuestion] = useState("");
  const [submittedQuestion, setSubmittedQuestion] = useState("");
  const [result, setResult] = useState<AgentInvestigationOut | null>(null);
  const [visible, setVisible] = useState(0);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const requestIdRef = useRef(0);

  useEffect(() => {
    if (!result || visible >= result.steps.length) return;
    const timer = window.setTimeout(() => setVisible((n) => n + 1), STEP_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [result, visible]);

  useEffect(() => {
    requestIdRef.current += 1;
    setResult(null);
    setSubmittedQuestion("");
    setVisible(0);
    setRunning(false);
    setError("");
  }, [examId]);

  async function investigate(text: string) {
    if (!examId || !text.trim() || running) return;
    const requestId = ++requestIdRef.current;
    setQuestion(text);
    setSubmittedQuestion(text.trim());
    setRunning(true);
    setError("");
    setResult(null);
    setVisible(0);
    try {
      const response = await api.investigateHR(examId, text.trim());
      if (requestId === requestIdRef.current) setResult(response);
    } catch (e) {
      if (requestId !== requestIdRef.current) return;
      if (e instanceof ApiError && e.status === 401) {
        router.replace("/login");
        return;
      }
      setError(e instanceof Error ? e.message : "اجرای ایجنت بازرس ناموفق بود.");
    } finally {
      if (requestId === requestIdRef.current) setRunning(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (running) return;
    void investigate(question);
  }

  const done = result !== null && visible >= result.steps.length;

  return (
    <section className="hr-report-query agent-section" aria-labelledby="agent-title" aria-busy={running || (result !== null && !done)}>

      <div className="agent-head">
        <div>
          <span className="eyebrow">تحقیق مرحله‌به‌مرحله</span>
          <h2 id="agent-title">ایجنت بازرس</h2>
          <p>یک سؤال تحقیقی بپرسید؛ ایجنت برنامه می‌چیند، با ابزارهای فقط‌خواندنی داده را بررسی می‌کند و در صورت نیاز برنامه را اصلاح می‌کند.</p>
        </div>
        <div className="agent-planner">
          <span className="agent-planner-badge">{plannerLabel(result)}</span>
          {result?.fallback_reason ? <small className="agent-fallback-note">{FALLBACK_NOTE}</small> : null}
        </div>
      </div>

      <div className="agent-samples-wrap">
        <span className="agent-samples-label">یک بررسی را انتخاب کنید:</span>
        <div className="agent-samples" aria-label="سؤال‌های نمونه">
        {samples.map((sample) => (
          <button key={sample} type="button" className="btn secondary" disabled={!examId || running} onClick={() => void investigate(sample)}>
            {sample}
          </button>
        ))}
        </div>
      </div>

      <p className="agent-privacy-warning" role="note">برای حفظ حریم خصوصی، نام، ایمیل، شماره تماس یا شناسه داوطلب را در متن پرسش وارد نکنید. سامانه نام داوطلبان شناخته‌شده، ایمیل، شماره و شناسه‌های رایج را پیش از ارسال به مدل پالایش می‌کند؛ این پالایش تضمین شناسایی همه اطلاعات شخصی نیست.</p>
      <form className="hr-report-query-form" onSubmit={submit}>
        <input maxLength={500} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="مثلاً کدام تلاش‌ها نیاز به بازبینی دارند؟" aria-label="سؤال تحقیقی" disabled={running} />
        <button className="btn primary" type="submit" disabled={!examId || !question.trim() || running}>{running ? "در حال بررسی..." : "شروع بررسی"}</button>
      </form>
      {running && <div className="agent-run-status" role="status">در حال بررسی داده‌های آزمون با ابزارهای فقط‌خواندنی...</div>}
      {error && <div className="hr-report-error" role="alert">{error}</div>}

      {result && (
        <div className="agent-result-context">
          <span className="eyebrow">پرسش بررسی‌شده</span>
          <p>{submittedQuestion}</p>
        </div>
      )}

      {result && (
        <ol className="agent-trace" aria-live="polite">
          {result.steps.slice(0, visible).map((step, index) => (
            <li key={index} className={`agent-step agent-step-${step.kind}`}>
              <span className="agent-step-kind">{stepLabels[step.kind]}</span>
              <div>
                <p>{step.text_fa}</p>
                {step.tool && <code dir="ltr">{step.tool}({JSON.stringify(step.args ?? {})})</code>}
                {step.kind === "observe" && step.row_count !== undefined && (
                  <small>{step.row_count.toLocaleString("fa-IR")} ردیف</small>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}

      {result && !done && (
        <div className="agent-run-status" role="status">مراحل بررسی در حال نمایش است...</div>
      )}

      {result && done && (
        <div className="hr-report-result agent-final-result">
          <div className={`agent-result-status ${!result.supported ? "is-unsupported" : result.evidence.length === 0 ? "is-empty" : "is-supported"}`}>{result.supported ? "بررسی تکمیل شد" : "پرسش پشتیبانی نمی‌شود"}</div>
          <div className="hr-report-result-answer">{result.answer_fa}</div>
          {result.supported && result.evidence.length === 0 && (
            <div className="agent-empty-evidence">موردی مطابق معیارهای این بررسی پیدا نشد.</div>
          )}
          {result.evidence.length > 0 && (
            <div className="agent-evidence-wrap">
              <table className="agent-evidence">
                <caption className="sr-only">شواهد تلاش‌های پیشنهادی برای بازبینی</caption>
                <thead>
                  <tr><th>داوطلب</th><th>نمره</th><th>وضعیت تلاش</th><th>تصمیم HR</th><th>ضبط</th><th>رخداد</th><th>دلیل انتخاب</th><th></th></tr>
                </thead>
                <tbody>
                  {result.evidence.map((row) => (
                    <tr key={row.attempt_id}>
                      <td>{row.candidate_name}<code dir="ltr">{row.attempt_id.slice(0, 8)}</code></td>
                      <td>{row.score_pct === null ? "—" : `${row.score_pct.toLocaleString("fa-IR")}٪`}</td>
                      <td>{statusLabels[row.status] ?? row.status}</td>
                      <td>{row.decision ? decisionLabels[row.decision] ?? row.decision : "ثبت‌نشده"}</td>
                      <td>{row.recording}</td>
                      <td>{row.event_count.toLocaleString("fa-IR")}</td>
                      <td>{row.reason_fa}</td>
                      <td><Link className="hr-report-attempt-link" href={`/hr/attempts/${encodeURIComponent(row.attempt_id)}`}>بررسی پرونده <span aria-hidden="true">←</span></Link></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      <div className="hr-report-note agent-disclaimer">{result?.disclaimer_fa || DISCLAIMER}</div>
    </section>
  );
}
