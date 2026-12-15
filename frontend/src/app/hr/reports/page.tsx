"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, ApiError } from "@/lib/api-client";
import type { AIQueryOut } from "@/types/api";
import type { Exam } from "@/types/hr";
import InvestigatorAgent from "@/components/hr/InvestigatorAgent";

const reports = [
  { title: "توزیع وضعیت تلاش‌ها", description: "تعداد تلاش‌ها بر اساس وضعیت داوطلبان", question: "تعداد تلاش‌ها بر اساس وضعیت", icon: "◷" },
  { title: "آمار نمره‌ها", description: "میانگین، کمترین و بیشترین نمره", question: "میانگین نمره داوطلبان چقدر است؟", icon: "▥" },
  { title: "بیشترین رخداد نظارتی", description: "۱۰ تلاش با بیشترین تعداد رخداد", question: "کدام تلاش بیشترین رویداد را داشته است؟", icon: "◎" },
  { title: "ضبط‌های ناقص", description: "تلاش‌های دارای قطعه ضبط ناقص یا ناتمام", question: "کدام تلاش‌ها ضبط ناقص دارند؟", icon: "▣" },
];

const intentLabels: Record<string, string> = {
  STATUS_COUNT: "توزیع وضعیت تلاش‌ها",
  SCORE_STATS: "آمار نمره‌ها",
  MOST_EVENTS: "بیشترین رخداد نظارتی",
  INCOMPLETE_RECORDINGS: "ضبط‌های ناقص",
};

export default function HRReportsPage() {
  const router = useRouter();
  const [exams, setExams] = useState<Exam[]>([]);
  const [examId, setExamId] = useState("");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AIQueryOut | null>(null);
  const [resultExamId, setResultExamId] = useState("");
  const [loading, setLoading] = useState(true);
  const [querying, setQuerying] = useState(false);
  const [error, setError] = useState("");
  const requestIdRef = useRef(0);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const rows = await api.getExams();
      setExams(rows);
      setExamId((current) => current || rows[0]?.id || "");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        router.replace("/login");
        return;
      }
      setError(e instanceof Error ? e.message : "دریافت فهرست آزمون‌ها ناموفق بود.");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => { void load(); }, [load]);

  function changeExam(nextExamId: string) {
    // Changing scope cancels the relevance of any in-flight response.
    requestIdRef.current += 1;
    setExamId(nextExamId);
    setResult(null);
    setResultExamId("");
    setQuerying(false);
    setError("");
  }

  async function runReport(text: string) {
    const requestedExamId = examId;
    if (!requestedExamId || !text.trim() || querying) return;
    const requestId = ++requestIdRef.current;
    setQuestion(text);
    setQuerying(true);
    setError("");
    setResult(null);
    setResultExamId("");
    try {
      const response = await api.queryHRReport(requestedExamId, text.trim());
      if (requestId !== requestIdRef.current) return;
      setResult(response);
      setResultExamId(requestedExamId);
    } catch (e) {
      if (requestId !== requestIdRef.current) return;
      if (e instanceof ApiError && e.status === 401) {
        router.replace("/login");
        return;
      }
      setError(e instanceof Error ? e.message : "اجرای گزارش ناموفق بود.");
    } finally {
      if (requestId === requestIdRef.current) setQuerying(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (querying) return;
    void runReport(question);
  }

  const resultExamTitle = exams.find((exam) => exam.id === resultExamId)?.title || "آزمون انتخاب‌شده";

  return (
    <main className="hr-reports-page">
      <section className="hr-reports-intro">
        <div>
          <span className="eyebrow">هوشمندی منابع انسانی</span>
          <h1>گزارش و تحلیل</h1>
          <p>گزارش‌های عددی آزمون را ببینید یا درباره داده‌های آن به زبان فارسی سؤال بپرسید.</p>
        </div>
      </section>

      <section className="hr-report-scope">
        <label htmlFor="report-exam">آزمون مورد بررسی</label>
        <select id="report-exam" value={examId} onChange={(e) => changeExam(e.target.value)}>
          <option value="">{loading ? "در حال دریافت آزمون‌ها..." : "انتخاب آزمون"}</option>
          {exams.map((exam) => <option key={exam.id} value={exam.id}>{exam.title}</option>)}
        </select>
        <span className="muted">{exams.length.toLocaleString("fa-IR")} آزمون در دسترس</span>
      </section>

      <section className="hr-report-quick-grid" aria-label="گزارش‌های آماده">
        {reports.map((report) => (
          <button key={report.title} type="button" className="hr-report-quick" disabled={!examId || querying} onClick={() => void runReport(report.question)}>
            <span aria-hidden="true">{report.icon}</span>
            <strong>{report.title}</strong>
            <small>{report.description}</small>
          </button>
        ))}
      </section>

      <section className="hr-report-query">
        <div>
          <h2>پرسش از داده‌های آزمون</h2>
          <p>فعلاً پرسش‌ها باید در یکی از چهار حوزه گزارش‌های آماده باشند. پاسخ بر اساس داده‌های ثبت‌شده در سامانه محاسبه می‌شود.</p>
        </div>
        <form className="hr-report-query-form" onSubmit={submit}>
          <input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="مثلاً میانگین نمره داوطلبان چقدر است؟" aria-label="پرسش گزارشی" disabled={querying} />
          <button className="btn primary" type="submit" disabled={!examId || !question.trim() || querying}>{querying ? "در حال محاسبه..." : "دریافت پاسخ"}</button>
        </form>
        {!examId && !loading && <div className="hr-report-error">برای شروع، ابتدا یک آزمون انتخاب کنید.</div>}
        {querying && <div className="agent-run-status" role="status">در حال محاسبه گزارش برای آزمون انتخاب‌شده...</div>}
        {error && <div className="hr-report-error" role="alert">{error}</div>}
      </section>

      {result && resultExamId === examId && (
        <section className="hr-report-result" aria-live="polite">
          <div className="eyebrow">نتیجه مربوط به آزمون: {resultExamTitle}</div>
          {result.supported ? (
            <>
              <div className="eyebrow">{intentLabels[result.intent || ""] || "نتیجه گزارش"}</div>
              <div className="hr-report-result-answer">{result.answer}</div>
              <div className="hr-report-result-meta">
                <span>منبع پاسخ: {result.answer_source === "model" ? "صورت‌بندی مدل زبانی" : "محاسبه قطعی سامانه"}</span>
                <span>•</span>
                <span>داده‌ها از آزمون «{resultExamTitle}»</span>
              </div>
              {result.result && Array.isArray(result.result.attempts) && result.result.attempts.length > 0 && (
                <div className="hr-report-attempts">
                  <h3>{result.intent === "MOST_EVENTS" ? "تلاش‌های دارای بیشترین رخداد" : "تلاش‌های دارای ضبط ناقص"}</h3>
                  <div className="hr-report-attempt-list">
                    {(result.result.attempts as Array<{ attempt_id: string; event_count?: number; type?: string; status?: string }>).map((item, index) => (
                      <div className="hr-report-attempt-row" key={item.attempt_id + "-" + (item.type || "") + "-" + (item.status || "") + "-" + index}>
                        <div>
                          <strong>{result.intent === "MOST_EVENTS" ? Number(item.event_count || 0).toLocaleString("fa-IR") + " رخداد" : (item.type === "CAMERA" ? "دوربین" : item.type === "SCREEN" ? "صفحه‌نمایش" : "ضبط") + "، " + (item.status === "RECORDING" ? "در حال ضبط" : item.status === "INCOMPLETE" ? "ناقص" : item.status || "نامشخص")}</strong>
                          <code dir="ltr">{item.attempt_id}</code>
                        </div>
                        <Link href={"/hr/attempts/" + encodeURIComponent(item.attempt_id)} className="hr-report-attempt-link">بررسی پرونده <span aria-hidden="true">←</span></Link>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {result.result && <details><summary>مشاهده جزئیات داده محاسبه‌شده</summary><pre>{JSON.stringify(result.result, null, 2)}</pre></details>}
            </>
          ) : (
            <div className="hr-report-error">
              <strong>این پرسش در گزارش‌های فعلی پشتیبانی نمی‌شود.</strong>
              <p>{result.reason || "یکی از چهار گزارش آماده را انتخاب کنید یا پرسش را با همان موضوع بازنویسی کنید."}</p>
            </div>
          )}
        </section>
      )}

      <div className="hr-report-note">
        اعداد و نتایج از پایگاه داده محاسبه می‌شوند. مدل زبانی در صورت فعال بودن Provider فقط متن پاسخ را صورت‌بندی می‌کند و مرجع محاسبات نیست. این گزارش‌ها برای پشتیبانی از بررسی انسانی هستند و تصمیم استخدامی خودکار نمی‌گیرند.
      </div>
      <InvestigatorAgent examId={examId} />
    </main>
  );
}
