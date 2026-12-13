"use client";

import { useEffect, useState } from "react";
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

const statusLabels: Record<string, string> = {
  Submitted: "تحویل‌شده",
  "Timed Out": "پایان زمان",
  Interrupted: "قطع‌شده",
  "In Progress": "در حال انجام",
  "Not Started": "شروع‌نشده",
  Cancelled: "لغوشده",
};

const PLANNER_LABEL = "برنامه‌ریز: قانون‌محور (بدون مدل زبانی)";
const DISCLAIMER = "این فهرست پیشنهاد بازبینی است، نه حکم. رخداد نشانه‌ی بازبینی است نه اثبات تقلب؛ تصمیم با HR است.";

export default function InvestigatorAgent({ examId }: { examId: string }) {
  const router = useRouter();
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AgentInvestigationOut | null>(null);
  const [visible, setVisible] = useState(0);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!result || visible >= result.steps.length) return;
    const timer = window.setTimeout(() => setVisible((n) => n + 1), STEP_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [result, visible]);

  useEffect(() => { setResult(null); setVisible(0); }, [examId]);

  async function investigate(text: string) {
    if (!examId || !text.trim()) return;
    setQuestion(text);
    setRunning(true);
    setError("");
    setResult(null);
    setVisible(0);
    try {
      setResult(await api.investigateHR(examId, text.trim()));
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        router.replace("/login");
        return;
      }
      setError(e instanceof Error ? e.message : "اجرای ایجنت بازرس ناموفق بود.");
    } finally {
      setRunning(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void investigate(question);
  }

  const done = result !== null && visible >= result.steps.length;

  return (
    <section className="hr-report-query agent-section" aria-labelledby="agent-title">
      <div className="agent-head">
        <div>
          <span className="eyebrow">تحقیق مرحله‌به‌مرحله</span>
          <h2 id="agent-title">ایجنت بازرس</h2>
          <p>یک سؤال تحقیقی بپرسید؛ ایجنت برنامه می‌چیند، با ابزارهای فقط‌خواندنی داده را بررسی می‌کند و در صورت نیاز برنامه را اصلاح می‌کند.</p>
        </div>
        <span className="agent-planner-badge">{result ? (result.planner === "rules" ? PLANNER_LABEL : result.planner) : PLANNER_LABEL}</span>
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

      <form className="hr-report-query-form" onSubmit={submit}>
        <input maxLength={500} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="مثلاً کدام تلاش‌ها نیاز به بازبینی دارند؟" aria-label="سؤال تحقیقی" />
        <button className="btn primary" type="submit" disabled={!examId || !question.trim() || running}>{running ? "در حال بررسی..." : "شروع بررسی"}</button>
      </form>
      {error && <div className="hr-report-error" role="alert">{error}</div>}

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

      {result && done && (
        <div className="hr-report-result">
          <div className="hr-report-result-answer">{result.answer_fa}</div>
          {result.evidence.length > 0 && (
            <div className="agent-evidence-wrap">
              <table className="agent-evidence">
                <thead>
                  <tr><th>داوطلب</th><th>نمره</th><th>وضعیت</th><th>ضبط</th><th>رخداد</th><th>دلیل انتخاب</th><th></th></tr>
                </thead>
                <tbody>
                  {result.evidence.map((row) => (
                    <tr key={row.attempt_id}>
                      <td>{row.candidate_name}<code dir="ltr">{row.attempt_id.slice(0, 8)}</code></td>
                      <td>{row.score_pct === null ? "—" : `${row.score_pct.toLocaleString("fa-IR")}٪`}</td>
                      <td>{statusLabels[row.status] ?? row.status}</td>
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
