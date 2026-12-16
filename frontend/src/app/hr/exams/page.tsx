"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { Exam, ExamStatus } from "@/types/hr";

const numberFormat = new Intl.NumberFormat("fa-IR");
const dateFormat = new Intl.DateTimeFormat("fa-IR", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Tehran",
});

const statusLabels: Record<ExamStatus, string> = {
  CREATED: "پیش‌نویس",
  PUBLISHED: "منتشرشده",
  CANCELLED: "لغوشده",
};

function examStatusClass(status: ExamStatus): string {
  return status === "PUBLISHED" ? "published" : status === "CANCELLED" ? "cancelled" : "draft";
}

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "نامشخص" : dateFormat.format(date);
}

export default function HRExamsPage() {
  const router = useRouter();
  const [exams, setExams] = useState<Exam[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<ExamStatus | "ALL">("ALL");

  const loadExams = useCallback(async (refresh = false) => {
    if (refresh) setRefreshing(true);
    else setLoading(true);
    setError("");

    try {
      setExams(await api.getExams());
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "دریافت فهرست آزمون‌ها ناموفق بود.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [router]);

  useEffect(() => {
    void loadExams();
  }, [loadExams]);

  const filteredExams = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    return exams.filter(exam => {
      if (statusFilter !== "ALL" && exam.status !== statusFilter) return false;
      return !term || exam.title.toLocaleLowerCase().includes(term);
    });
  }, [exams, search, statusFilter]);

  return (
    <main className="hr-exec-dashboard stack">
      <section className="hr-exec-heading">
        <div>
          <span className="eyebrow">مدیریت آزمون‌ها</span>
          <h1 className="title">فهرست آزمون‌ها</h1>
          <p className="subtitle">آزمون‌های فضای کاری را مشاهده و برای مدیریت جزئیات هر آزمون وارد پرونده آن شوید.</p>
        </div>
        <div className="hr-exec-heading-actions">
          <button className="btn secondary" type="button" onClick={() => void loadExams(true)} disabled={loading || refreshing}>
            {refreshing ? "در حال به‌روزرسانی..." : "به‌روزرسانی"}
          </button>
          <button className="btn primary" type="button" onClick={() => router.push("/hr/exams/new")}>
            ایجاد آزمون <span aria-hidden="true">＋</span>
          </button>
        </div>
      </section>

      <section className="card stack hr-attempts-filter-card">
        <div className="candidate-section-heading">
          <div><span className="eyebrow">جست‌وجو و پالایش</span><h2>آزمون‌ها</h2></div>
          <span className="exam-count-chip">{numberFormat.format(filteredExams.length)} نتیجه</span>
        </div>
        <div className="hr-attempts-filter-grid">
          <label className="candidate-entry-field">
            <span>جست‌وجوی عنوان آزمون</span>
            <input value={search} onChange={event => setSearch(event.target.value)} placeholder="عنوان آزمون" />
          </label>
          <label className="candidate-entry-field">
            <span>وضعیت آزمون</span>
            <select value={statusFilter} onChange={event => setStatusFilter(event.target.value as ExamStatus | "ALL")}>
              <option value="ALL">همه وضعیت‌ها</option>
              <option value="PUBLISHED">منتشرشده</option>
              <option value="CREATED">پیش‌نویس</option>
              <option value="CANCELLED">لغوشده</option>
            </select>
          </label>
        </div>
      </section>

      {error && <div className="error" role="alert">{error}</div>}

      <section className="card stack">
        <div className="candidate-section-heading">
          <div><span className="eyebrow">فضای کاری منابع انسانی</span><h2>همه آزمون‌ها</h2></div>
          <span className="exam-count-chip">{numberFormat.format(exams.length)} آزمون ثبت‌شده</span>
        </div>

        {loading ? (
          <div className="exam-empty-state"><span className="hr-loading-dot" /><p className="muted">در حال دریافت فهرست آزمون‌ها...</p></div>
        ) : error && exams.length === 0 ? (
          <div className="exam-empty-state">
            <strong>دریافت فهرست آزمون‌ها ممکن نشد</strong>
            <p className="muted">پس از رفع خطا، دوباره تلاش کنید.</p>
            <button className="btn secondary" type="button" onClick={() => void loadExams()}>تلاش مجدد</button>
          </div>
        ) : filteredExams.length === 0 ? (
          <div className="exam-empty-state">
            <strong>{exams.length ? "آزمونی با این فیلتر پیدا نشد" : "هنوز آزمونی ثبت نشده است"}</strong>
            <p className="muted">{exams.length ? "عبارت جست‌وجو یا وضعیت انتخاب‌شده را تغییر دهید." : "برای شروع، اولین آزمون را ایجاد کنید."}</p>
            {!exams.length && <button className="btn primary" type="button" onClick={() => router.push("/hr/exams/new")}>ایجاد اولین آزمون</button>}
          </div>
        ) : (
          <div className="exam-attempt-list">
            {filteredExams.map(exam => (
              <article className="exam-attempt-row" key={exam.id}>
                <div className="exam-candidate-avatar" aria-hidden="true">▤</div>
                <div className="exam-candidate-info">
                  <strong>{exam.title}</strong>
                  <span className={`hr-exec-exam-status ${examStatusClass(exam.status)}`}>{statusLabels[exam.status]}</span>
                  <span>مدت آزمون: {numberFormat.format(exam.duration_minutes)} دقیقه</span>
                  <span>شروع اعتبار: {formatDate(exam.link_start_at)}</span>
                  <span>پایان اعتبار: {formatDate(exam.link_end_at)}</span>
                </div>
                <button className="btn primary" type="button" onClick={() => router.push(`/hr/exams/${encodeURIComponent(exam.id)}`)}>
                  مشاهده و مدیریت <span aria-hidden="true">←</span>
                </button>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
