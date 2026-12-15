"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { AttemptListItemOut, AttemptStatus, HRDecisionValue } from "@/types/api";
import type { Exam } from "@/types/hr";

const statusLabels: Record<AttemptStatus, string> = {
  NOT_STARTED: "شروع‌نشده",
  IN_PROGRESS: "در حال انجام",
  SUBMITTED: "تحویل‌شده",
  TIMED_OUT: "اتمام زمان",
  INTERRUPTED: "قطع‌شده",
  CANCELLED: "لغوشده",
};

const decisionLabels: Record<HRDecisionValue, string> = {
  ACCEPT: "پذیرفته‌شده",
  REJECT: "ردشده",
  NEEDS_REVIEW: "نیازمند بازبینی",
};

const recordingLabels: Record<string, string> = {
  COMPLETE: "کامل",
  INCOMPLETE: "ناقص",
  INTERRUPTED: "قطع‌شده",
  RECORDING: "در حال ضبط",
};

const dateFormatter = new Intl.DateTimeFormat("fa-IR", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Tehran",
});

function formatDate(value: string | null): string {
  return value ? dateFormatter.format(new Date(value)) : "شروع نشده";
}

function formatNumber(value: string | number | null): string {
  return value === null ? "ثبت‌نشده" : Number(value).toLocaleString("fa-IR");
}

export default function HRAttemptsPage() {
  const router = useRouter();
  const loadSequence = useRef(0);
  const [pendingQueue, setPendingQueue] = useState(false);
  const [attempts, setAttempts] = useState<AttemptListItemOut[]>([]);
  const [exams, setExams] = useState<Exam[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [examFilter, setExamFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<AttemptStatus | "">("");
  const [recordingFilter, setRecordingFilter] = useState<"COMPLETE" | "INCOMPLETE" | "">("");
  const [decisionFilter, setDecisionFilter] = useState<HRDecisionValue | "UNSET" | "">("");

  const load = useCallback(async (isRefresh = false) => {
    const requestId = ++loadSequence.current;
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError("");

    try {
      const [attemptRows, examRows] = await Promise.all([
        api.getHRAttempts(),
        api.getExams(),
      ]);
      if (requestId !== loadSequence.current) return;
      setAttempts(attemptRows);
      setExams(examRows);
    } catch (err) {
      if (requestId !== loadSequence.current) return;
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "دریافت تلاش‌های داوطلبان ناموفق بود.");
    } finally {
      if (requestId === loadSequence.current) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  }, [router]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const isPendingQueue = params.get("queue") === "pending-decisions";
    setPendingQueue(isPendingQueue);
    if (isPendingQueue) {
      setDecisionFilter("UNSET");
      setExamFilter(params.get("examId") ?? "");
      setStatusFilter("");
    }
  }, []);

  const examTitles = useMemo(
    () => new Map(exams.map(exam => [exam.id, exam.title])),
    [exams]
  );

  const filteredAttempts = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    return attempts.filter(({ attempt, candidate, decision }) => {
      if (examFilter && attempt.exam_id !== examFilter) return false;
      if (statusFilter && attempt.status !== statusFilter) return false;
      if (pendingQueue && (!["SUBMITTED", "TIMED_OUT", "INTERRUPTED"].includes(attempt.status) || decision !== null)) return false;
      if (recordingFilter === "COMPLETE" && attempt.recording_status !== "COMPLETE") return false;
      if (recordingFilter === "INCOMPLETE" && attempt.recording_status === "COMPLETE") return false;
      if (decisionFilter === "UNSET" && decision !== null) return false;
      if (decisionFilter && decisionFilter !== "UNSET" && decision !== decisionFilter) return false;
      if (!term) return true;

      const haystack = [
        candidate.first_name,
        candidate.last_name,
        candidate.email ?? "",
        candidate.phone ?? "",
        examTitles.get(attempt.exam_id) ?? "",
      ].join(" ").toLocaleLowerCase();
      return haystack.includes(term);
    });
  }, [attempts, decisionFilter, examFilter, examTitles, pendingQueue, recordingFilter, search, statusFilter]);

  return (
    <main className="hr-attempts-page stack">
      <section className="hr-page-intro">
        <div>
          <span className="eyebrow">مدیریت آزمون‌ها</span>
          <h1 className="title">تلاش‌های داوطلبان</h1>
          <p className="subtitle">فهرست یکپارچه تلاش‌ها در تمام آزمون‌ها، همراه با وضعیت، نمره و مسیر بازبینی.</p>
        </div>
        <button className="btn secondary" type="button" onClick={() => void load(true)} disabled={loading || refreshing}>
          {refreshing ? "در حال به‌روزرسانی..." : "به‌روزرسانی"}
        </button>
      </section>

      <section className="hr-stat-grid hr-attempts-summary" aria-label="خلاصه تلاش‌ها">
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon neutral">◎</span><span className="hr-stat-label">کل تلاش‌ها</span></div>
          <strong>{loading ? "…" : attempts.length.toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">در تمام آزمون‌های فضای کاری</span>
        </article>
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon green">✓</span><span className="hr-stat-label">تحویل‌شده</span></div>
          <strong>{loading ? "…" : attempts.filter(row => row.attempt.status === "SUBMITTED").length.toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">آماده بازبینی و تصمیم HR</span>
        </article>
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon red">◷</span><span className="hr-stat-label">نیازمند پیگیری</span></div>
          <strong>{loading ? "…" : attempts.filter(row => ["IN_PROGRESS", "INTERRUPTED", "TIMED_OUT"].includes(row.attempt.status)).length.toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">در حال انجام، قطع‌شده یا پایان زمان</span>
        </article>
      </section>

      {pendingQueue && (
        <section className="hr-exec-error" role="status">
          <div>
            <strong>صف تصمیم‌های باز</strong>
            <p>فقط تلاش‌های نهایی‌شده بدون تصمیم HR نمایش داده می‌شوند. تلاش‌های شروع‌نشده و در حال انجام در این صف نیستند.</p>
          </div>
          <button className="btn secondary" type="button" onClick={() => {
            setPendingQueue(false);
            setDecisionFilter("");
            setExamFilter("");
            setStatusFilter("");
            router.replace("/hr/attempts");
          }}>نمایش همه تلاش‌ها</button>
        </section>
      )}

      <section className="card stack hr-attempts-filter-card">
        <div className="candidate-section-heading">
          <div><span className="eyebrow">جست‌وجو و پالایش</span><h2>فیلتر تلاش‌ها</h2></div>
          <span className="exam-count-chip">{filteredAttempts.length.toLocaleString("fa-IR")} نتیجه</span>
        </div>
        <div className="hr-attempts-filter-grid">
          <label className="candidate-entry-field">
            <span>جست‌وجوی داوطلب یا آزمون</span>
            <input value={search} onChange={event => setSearch(event.target.value)} placeholder="نام، ایمیل، تلفن یا عنوان آزمون" />
          </label>
          <label className="candidate-entry-field">
            <span>آزمون</span>
            <select value={examFilter} onChange={event => setExamFilter(event.target.value)}>
              <option value="">همه آزمون‌ها</option>
              {exams.map(exam => <option key={exam.id} value={exam.id}>{exam.title}</option>)}
            </select>
          </label>
          <label className="candidate-entry-field">
            <span>وضعیت تلاش</span>
            <select value={statusFilter} onChange={event => setStatusFilter(event.target.value as AttemptStatus | "")}>
              <option value="">همه وضعیت‌ها</option>
              {Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label className="candidate-entry-field">
            <span>تصمیم منابع انسانی</span>
            <select value={decisionFilter} disabled={pendingQueue} onChange={event => setDecisionFilter(event.target.value as HRDecisionValue | "UNSET" | "")}>
              <option value="">همه تصمیم‌ها</option>
              <option value="UNSET">ثبت‌نشده</option>
              <option value="ACCEPT">پذیرفته‌شده</option>
              <option value="REJECT">ردشده</option>
              <option value="NEEDS_REVIEW">نیازمند بازبینی</option>
            </select>
          </label>
          <label className="candidate-entry-field">
            <span>وضعیت ضبط</span>
            <select value={recordingFilter} onChange={event => setRecordingFilter(event.target.value as "COMPLETE" | "INCOMPLETE" | "")}>
              <option value="">همه وضعیت‌ها</option>
              <option value="COMPLETE">کامل</option>
              <option value="INCOMPLETE">ناقص یا بدون ضبط کامل</option>
            </select>
          </label>
        </div>
        {(search || examFilter || statusFilter || recordingFilter || decisionFilter) && (
          <button className="btn secondary hr-attempts-clear" type="button" onClick={() => {
            setSearch("");
            setExamFilter("");
            setStatusFilter("");
            setRecordingFilter("");
            setDecisionFilter(pendingQueue ? "UNSET" : "");
          }}>پاک‌کردن فیلترها</button>
        )}
      </section>

      <section className="card stack">
        <div className="candidate-section-heading">
          <div><span className="eyebrow">پرونده‌های ارزیابی</span><h2>فهرست تلاش‌ها</h2></div>
          <span className="exam-count-chip">{attempts.length.toLocaleString("fa-IR")} تلاش ثبت‌شده</span>
        </div>

        {error && <div className="error">{error}</div>}
        {loading ? (
          <div className="exam-empty-state"><span className="hr-loading-dot" /><p className="muted">در حال دریافت تلاش‌ها...</p></div>
        ) : error && attempts.length === 0 ? (
          <div className="exam-empty-state"><strong>دریافت اطلاعات ممکن نشد</strong><p className="muted">پس از رفع خطا، فهرست را دوباره به‌روزرسانی کنید.</p></div>
        ) : attempts.length === 0 ? (
          <div className="exam-empty-state"><span className="hr-empty-icon">◎</span><strong>هنوز تلاشی ثبت نشده است</strong><p className="muted">پس از احراز هویت داوطلب در لینک دعوت، تلاش او در این فهرست ظاهر می‌شود.</p></div>
        ) : filteredAttempts.length === 0 ? (
          <div className="exam-empty-state"><span className="hr-empty-icon">⌕</span><strong>نتیجه‌ای با این فیلترها پیدا نشد</strong><p className="muted">فیلترها را تغییر دهید یا پاک کنید.</p></div>
        ) : (
          <div className="exam-attempt-list">
            {filteredAttempts.map(({ attempt, candidate, decision }, index) => (
              <article key={attempt.id} className="exam-attempt-row">
                <div className="exam-candidate-avatar" aria-hidden="true">{(index + 1).toLocaleString("fa-IR")}</div>
                <div className="exam-candidate-info">
                  <strong>{candidate.first_name} {candidate.last_name}</strong>
                  <span>{examTitles.get(attempt.exam_id) ?? "آزمون حذف‌شده یا در دسترس نیست"}</span>
                  <span>{candidate.email || candidate.phone || "بدون اطلاعات تماس"}</span>
                  <span>وضعیت: {statusLabels[attempt.status]}</span>
                  <span>زمان شروع: {formatDate(attempt.started_at)}</span>
                  <span>وضعیت ضبط: {attempt.recording_status ? recordingLabels[attempt.recording_status] ?? attempt.recording_status : "بدون ضبط"}</span>
                  <span>تصمیم HR: {decision ? decisionLabels[decision] : "ثبت‌نشده"}</span>
                </div>
                <div className="exam-attempt-score">
                  <span>امتیاز کسب‌شده</span>
                  <strong>{formatNumber(attempt.score)} <small>/ {formatNumber(attempt.max_score)}</small></strong>
                </div>
                <button className="btn primary exam-review-button" type="button" onClick={() => router.push(`/hr/attempts/${attempt.id}`)}>
                  بازبینی پرونده <span aria-hidden="true">←</span>
                </button>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
