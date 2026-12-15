"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { AttemptStatus, HRDashboardAnalytics, HRDashboardExamAnalytics } from "@/types/api";

const numberFormat = new Intl.NumberFormat("fa-IR");
const dateFormat = new Intl.DateTimeFormat("fa-IR", {
  dateStyle: "full",
  timeZone: "Asia/Tehran",
});

const attemptStatuses: { value: AttemptStatus; label: string; tone: string }[] = [
  { value: "NOT_STARTED", label: "شروع‌نشده", tone: "idle" },
  { value: "IN_PROGRESS", label: "در حال انجام", tone: "active" },
  { value: "SUBMITTED", label: "تحویل‌شده", tone: "complete" },
  { value: "TIMED_OUT", label: "اتمام زمان", tone: "warning" },
  { value: "INTERRUPTED", label: "قطع‌شده", tone: "warning" },
  { value: "CANCELLED", label: "لغوشده", tone: "muted" },
];

const examStatusLabels: Record<HRDashboardExamAnalytics["status"], string> = {
  CREATED: "پیش‌نویس",
  PUBLISHED: "منتشرشده",
  CANCELLED: "لغوشده",
};

function formatNumber(value: number): string {
  return numberFormat.format(Number.isFinite(value) ? value : 0);
}

function formatPercent(value: number | null): string {
  return value === null || !Number.isFinite(value) ? "—" : `${numberFormat.format(value)}٪`;
}

function examStatusClass(status: HRDashboardExamAnalytics["status"]): string {
  return status === "PUBLISHED" ? "published" : status === "CANCELLED" ? "cancelled" : "draft";
}

export default function HRDashboardPage() {
  const router = useRouter();
  const [data, setData] = useState<HRDashboardAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"ALL" | HRDashboardExamAnalytics["status"]>("ALL");

  const load = useCallback(async (refresh = false) => {
    if (refresh) setRefreshing(true);
    setLoading(true);
    setError("");
    try {
      const result = await api.getDashboardAnalytics();
      setData(result);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "دریافت اطلاعات داشبورد ناموفق بود.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [router]);

  useEffect(() => { void load(); }, [load]);

  const summary = data?.summary;
  const filteredExams = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    return [...(data?.exams ?? [])]
      .filter(exam => statusFilter === "ALL" || exam.status === statusFilter)
      .filter(exam => !term || exam.title.toLocaleLowerCase().includes(term))
      .sort((a, b) => b.pending_decisions - a.pending_decisions || b.attempt_count - a.attempt_count);
  }, [data, search, statusFilter]);

  const priorityExams = useMemo(
    () => [...(data?.exams ?? [])]
      .filter(exam => exam.pending_decisions > 0)
      .sort((a, b) => b.pending_decisions - a.pending_decisions)
      .slice(0, 4),
    [data]
  );

  const statusTotal = summary?.total_attempts ?? 0;
  const todayLabel = dateFormat.format(new Date());

  if (!loading && error && !data) {
    return (
      <main className="hr-exec-dashboard stack">
        <section className="hr-exec-heading">
          <div>
            <span className="eyebrow">مرکز فرمان منابع انسانی</span>
            <h1 className="title">نمای کلی عملکرد</h1>
            <p className="subtitle">تصویر یکپارچه‌ای از آزمون‌ها، مشارکت داوطلبان و صف تصمیم‌های منابع انسانی</p>
          </div>
          <div className="hr-exec-heading-actions">
            <span className="hr-exec-date">{todayLabel}</span>
            <button className="btn secondary" type="button" onClick={() => void load(true)} disabled={refreshing}>
              <span aria-hidden="true">↻</span> تلاش مجدد
            </button>
          </div>
        </section>
        <div className="hr-exec-error" role="alert">
          <span>{error}</span>
          <button className="btn secondary" type="button" onClick={() => void load()}>دریافت دوباره اطلاعات</button>
        </div>
        <section className="hr-exec-panel hr-exec-empty">
          <strong>اطلاعات داشبورد در دسترس نیست</strong>
          <p>هیچ عددی به‌عنوان صفر نمایش داده نمی‌شود تا خطای دریافت داده با نبود داده اشتباه گرفته نشود.</p>
        </section>
      </main>
    );
  }

  return (
    <main className="hr-exec-dashboard stack">
      <section className="hr-exec-heading">
        <div>
          <span className="eyebrow">مرکز فرمان منابع انسانی</span>
          <h1 className="title">نمای کلی عملکرد</h1>
          <p className="subtitle">تصویر یکپارچه‌ای از آزمون‌ها، مشارکت داوطلبان و صف تصمیم‌های منابع انسانی</p>
        </div>
        <div className="hr-exec-heading-actions">
          <span className="hr-exec-date">{todayLabel}</span>
          <button className="btn secondary" type="button" onClick={() => void load(true)} disabled={loading || refreshing}>
            <span aria-hidden="true">↻</span> {refreshing ? "در حال به‌روزرسانی..." : "به‌روزرسانی"}
          </button>
          <button className="btn primary" type="button" onClick={() => router.push("/hr/exams/new")}>
            <span aria-hidden="true">＋</span> آزمون جدید
          </button>
        </div>
      </section>

      {error && (
        <div className="hr-exec-error" role="alert">
          <span>{error}</span>
          <button className="btn secondary" type="button" onClick={() => void load()}>تلاش مجدد</button>
        </div>
      )}

      <section className="hr-exec-hero" aria-label="خلاصه عملکرد">
        <div className="hr-exec-hero-copy">
          <span className="hr-exec-overline">نمای سازمانی · تمام آزمون‌ها</span>
          <h2>از ثبت‌نام تا تصمیم نهایی</h2>
          <p>شاخص‌ها بر اساس داده‌های ثبت‌شده در همه آزمون‌های فضای کاری محاسبه شده‌اند.</p>
          <div className="hr-exec-hero-meta">
            <span><i className="hr-exec-live-dot" /> داده‌های سامانه</span>
            <span>بدون امتیازدهی یا تصمیم استخدامی خودکار</span>
          </div>
        </div>
        <div className="hr-exec-completion">
          <div className="hr-exec-completion-value">
            <strong>{loading ? "…" : formatPercent(summary?.completion_rate ?? 0)}</strong>
            <span>نرخ تکمیل تلاش‌ها</span>
          </div>
          <div className="hr-exec-progress-track" role="img" aria-label={`نرخ تکمیل ${summary?.completion_rate ?? 0} درصد`}>
            <span style={{ width: `${Math.min(100, Math.max(0, summary?.completion_rate ?? 0))}%` }} />
          </div>
          <small>{loading ? "در حال محاسبه" : `${formatNumber(summary?.completed_attempts ?? 0)} از ${formatNumber(summary?.total_attempts ?? 0)} تلاش به وضعیت نهایی رسیده‌اند`}</small>
        </div>
      </section>

      <section className="hr-exec-kpis" aria-label="شاخص‌های کلیدی">
        <article className="hr-exec-kpi">
          <div className="hr-exec-kpi-head"><span className="hr-exec-kpi-icon teal">▤</span><span>آزمون‌های منتشرشده</span></div>
          <strong>{loading ? "…" : formatNumber(summary?.active_exams ?? 0)}</strong>
          <small>از {formatNumber(summary?.total_exams ?? 0)} آزمون ثبت‌شده</small>
        </article>
        <article className="hr-exec-kpi">
          <div className="hr-exec-kpi-head"><span className="hr-exec-kpi-icon violet">♙</span><span>ثبت‌نام داوطلبان</span></div>
          <strong>{loading ? "…" : formatNumber(summary?.total_candidates ?? 0)}</strong>
          <small>{formatNumber(summary?.started_attempts ?? 0)} شروع کرده‌اند · نرخ شروع {formatPercent(summary?.start_rate ?? 0)}</small>
        </article>
        <article className="hr-exec-kpi">
          <div className="hr-exec-kpi-head"><span className="hr-exec-kpi-icon blue">◎</span><span>کل تلاش‌ها</span></div>
          <strong>{loading ? "…" : formatNumber(summary?.total_attempts ?? 0)}</strong>
          <small>{formatNumber(summary?.scored_attempts ?? 0)} تلاش دارای نمره معتبر</small>
        </article>
        <article className="hr-exec-kpi urgent">
          <div className="hr-exec-kpi-head"><span className="hr-exec-kpi-icon amber">◷</span><span>در انتظار تصمیم HR</span></div>
          <strong>{loading ? "…" : formatNumber(summary?.pending_decisions ?? 0)}</strong>
          <small>تلاش‌های نهایی‌شده بدون تصمیم ثبت‌شده</small>
          <button type="button" onClick={() => router.push("/hr/attempts?queue=pending-decisions")}>مشاهده صف تصمیم‌ها <span aria-hidden="true">←</span></button>
        </article>
      </section>

      <section className="hr-exec-analysis-grid">
        <article className="hr-exec-panel hr-exec-status-panel">
          <div className="hr-exec-panel-heading">
            <div><span className="eyebrow">وضعیت مشارکت</span><h2>توزیع تلاش‌ها</h2></div>
            <span className="hr-exec-total-badge">{formatNumber(statusTotal)} تلاش</span>
          </div>
          <div className="hr-exec-status-list">
            {attemptStatuses.map(status => {
              const count = summary?.status_counts[status.value] ?? 0;
              const width = statusTotal ? count / statusTotal * 100 : 0;
              return (
                <div className="hr-exec-status-row" key={status.value}>
                  <div className="hr-exec-status-label"><span className={`hr-exec-status-dot ${status.tone}`} /><span>{status.label}</span></div>
                  <div className="hr-exec-status-bar"><span className={status.tone} style={{ width: `${width}%` }} /></div>
                  <strong>{loading ? "…" : formatNumber(count)}</strong>
                  <small>{statusTotal ? formatPercent(Number((width).toFixed(1))) : "۰٪"}</small>
                </div>
              );
            })}
          </div>
          <div className="hr-exec-status-foot">
            <span>میانگین نمره تلاش‌های نمره‌دار</span>
            <strong>{loading ? "…" : formatPercent(summary?.average_score_percentage ?? null)}</strong>
          </div>
        </article>

        <article className="hr-exec-panel hr-exec-decisions-panel">
          <div className="hr-exec-panel-heading">
            <div><span className="eyebrow">خروجی بررسی انسانی</span><h2>تصمیم‌های ثبت‌شده</h2></div>
            <span className="hr-exec-total-badge">مستقل از نمره</span>
          </div>
          <div className="hr-exec-decision-total">
            <strong>{loading ? "…" : formatNumber(
              (summary?.decisions.ACCEPT ?? 0) +
              (summary?.decisions.REJECT ?? 0) +
              (summary?.decisions.NEEDS_REVIEW ?? 0)
            )}</strong>
            <span>تصمیم ثبت‌شده</span>
          </div>
          <div className="hr-exec-decision-list">
            <div><span className="hr-exec-decision-mark accept" /><span>پذیرفته‌شده</span><strong>{loading ? "…" : formatNumber(summary?.decisions.ACCEPT ?? 0)}</strong></div>
            <div><span className="hr-exec-decision-mark reject" /><span>ردشده</span><strong>{loading ? "…" : formatNumber(summary?.decisions.REJECT ?? 0)}</strong></div>
            <div><span className="hr-exec-decision-mark review" /><span>نیازمند بازبینی</span><strong>{loading ? "…" : formatNumber(summary?.decisions.NEEDS_REVIEW ?? 0)}</strong></div>
          </div>
          <p className="hr-exec-disclaimer">این بخش فقط تصمیم‌هایی را نشان می‌دهد که توسط کاربر منابع انسانی ثبت شده‌اند.</p>
        </article>
      </section>

      <section className="hr-exec-panel hr-exec-exams-panel" id="exams">
        <div className="hr-exec-panel-heading hr-exec-exams-heading">
          <div><span className="eyebrow">مقایسه عملکرد</span><h2>عملکرد آزمون‌ها</h2><p>مقایسه حجم مشارکت، تکمیل و وضعیت تصمیم‌ها در هر آزمون</p></div>
          <button className="btn secondary" type="button" onClick={() => router.push("/hr/reports")}>گزارش و تحلیل <span aria-hidden="true">←</span></button>
        </div>
        <div className="hr-exec-filters">
          <label className="hr-exec-search">
            <span aria-hidden="true">⌕</span>
            <input value={search} onChange={event => setSearch(event.target.value)} placeholder="جست‌وجوی عنوان آزمون" aria-label="جست‌وجوی عنوان آزمون" />
          </label>
          <label className="hr-exec-status-filter">
            <span>وضعیت آزمون</span>
            <select value={statusFilter} onChange={event => setStatusFilter(event.target.value as typeof statusFilter)}>
              <option value="ALL">همه آزمون‌ها</option>
              <option value="PUBLISHED">منتشرشده</option>
              <option value="CREATED">پیش‌نویس</option>
              <option value="CANCELLED">لغوشده</option>
            </select>
          </label>
          <span className="hr-exec-result-count">{formatNumber(filteredExams.length)} آزمون</span>
        </div>

        {loading ? (
          <div className="hr-exec-empty"><span className="hr-loading-dot" /><p>در حال محاسبه عملکرد آزمون‌ها...</p></div>
        ) : filteredExams.length === 0 ? (
          <div className="hr-exec-empty">
            <strong>{data?.exams.length ? "آزمونی با این فیلتر پیدا نشد" : "هنوز داده‌ای برای تحلیل وجود ندارد"}</strong>
            <p>{data?.exams.length ? "عبارت جست‌وجو یا وضعیت انتخاب‌شده را تغییر دهید." : "با ایجاد آزمون و ثبت‌نام داوطلبان، شاخص‌های تحلیلی در این بخش نمایش داده می‌شوند."}</p>
            {!data?.exams.length && <button className="btn primary" type="button" onClick={() => router.push("/hr/exams/new")}>ایجاد اولین آزمون</button>}
          </div>
        ) : (
          <div className="hr-exec-table-wrap">
            <table className="hr-exec-table">
              <thead>
                <tr>
                  <th>آزمون</th>
                  <th>وضعیت</th>
                  <th>ثبت‌نام</th>
                  <th>تلاش‌ها</th>
                  <th>نرخ تکمیل</th>
                  <th>میانگین نمره</th>
                  <th>در انتظار تصمیم</th>
                  <th>جزئیات</th>
                </tr>
              </thead>
              <tbody>
                {filteredExams.map(exam => (
                  <tr key={exam.exam_id}>
                    <td><strong className="hr-exec-exam-name">{exam.title}</strong></td>
                    <td><span className={`hr-exec-exam-status ${examStatusClass(exam.status)}`}>{examStatusLabels[exam.status]}</span></td>
                    <td>{formatNumber(exam.candidate_count)}</td>
                    <td>
                      <strong>{formatNumber(exam.attempt_count)}</strong>
                      <small className="hr-exec-attempt-subline">
                        {formatNumber(exam.started_attempts)} شروع‌شده · {formatPercent(exam.start_rate)}
                      </small>
                    </td>
                    <td>
                      <div className="hr-exec-table-progress">
                        <span>{formatPercent(exam.completion_rate)}</span>
                        <div><i style={{ width: `${Math.min(100, Math.max(0, exam.completion_rate))}%` }} /></div>
                      </div>
                    </td>
                    <td>{formatPercent(exam.average_score_percentage)}</td>
                    <td><span className={exam.pending_decisions ? "hr-exec-pending-count" : "hr-exec-zero-count"}>{formatNumber(exam.pending_decisions)}</span></td>
                    <td><button className="hr-exec-row-action" type="button" onClick={() => router.push(`/hr/attempts?queue=pending-decisions&examId=${encodeURIComponent(exam.exam_id)}`)}>مشاهده <span aria-hidden="true">←</span></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="hr-exec-priority-grid">
        <article className="hr-exec-panel hr-exec-priority-panel">
          <div className="hr-exec-panel-heading">
            <div><span className="eyebrow">اولویت رسیدگی</span><h2>صف تصمیم‌های باز</h2></div>
            <span className="hr-exec-priority-count">{formatNumber(summary?.pending_decisions ?? 0)} مورد</span>
          </div>
          {loading ? <div className="hr-exec-priority-empty">در حال دریافت اطلاعات...</div> : priorityExams.length === 0 ? (
            <div className="hr-exec-priority-empty"><span>✓</span><strong>مورد معوقی ثبت نشده است</strong><small>در حال حاضر تلاش نهایی‌شده‌ای بدون تصمیم HR وجود ندارد.</small></div>
          ) : (
            <div className="hr-exec-priority-list">
              {priorityExams.map(exam => (
                <button key={exam.exam_id} type="button" onClick={() => router.push(`/hr/attempts?queue=pending-decisions&examId=${encodeURIComponent(exam.exam_id)}`)}>
                  <span className="hr-exec-priority-icon">◷</span>
                  <span className="hr-exec-priority-info"><strong>{exam.title}</strong><small>{formatNumber(exam.pending_decisions)} تلاش منتظر تصمیم · مشاهده صف</small></span>
                  <span className="hr-exec-priority-arrow" aria-hidden="true">←</span>
                </button>
              ))}
            </div>
          )}
        </article>
        <aside className="hr-exec-method-note">
          <span className="hr-exec-note-icon">i</span>
          <div>
            <strong>راهنمای خواندن شاخص‌ها</strong>
            <p>نرخ تکمیل، سهم تلاش‌های تحویل‌شده، پایان‌یافته از نظر زمان یا قطع‌شده از کل تلاش‌هاست. میانگین نمره فقط از تلاش‌هایی محاسبه می‌شود که نمره و حداکثر نمره معتبر دارند.</p>
            <p>تعداد داوطلبان، مجموع ثبت‌نام‌ها در آزمون‌هاست؛ اگر یک فرد در چند آزمون ثبت‌نام کرده باشد، در هر آزمون یک‌بار شمرده می‌شود.</p>
          </div>
        </aside>
      </section>
    </main>
  );
}
