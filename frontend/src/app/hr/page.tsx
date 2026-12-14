"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { Exam } from "@/types/hr";
import type { HRDashboardSummary } from "@/types/api";

const statusLabels: Record<Exam["status"], string> = {
  CREATED: "پیش‌نویس",
  PUBLISHED: "منتشرشده",
  CANCELLED: "لغوشده",
};

export default function HRDashboardPage() {
  const router = useRouter();
  const [exams, setExams] = useState<Exam[]>([]);
  const [summary, setSummary] = useState<HRDashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [summaryError, setSummaryError] = useState(false);
  const [error, setError] = useState("");

  const loadExams = useCallback(async () => {
    setLoading(true);
    setSummaryLoading(true);
    setError("");
    setSummaryError(false);

    const [examResult, summaryResult] = await Promise.allSettled([
      api.getExams(),
      api.getDashboardSummary(),
    ]);

    const authError = [examResult, summaryResult].find(
      result => result.status === "rejected" && result.reason instanceof ApiError && result.reason.status === 401
    );
    if (authError) {
      router.replace("/login");
      setLoading(false);
      setSummaryLoading(false);
      return;
    }

    if (examResult.status === "fulfilled") {
      setExams(examResult.value);
    } else {
      setError(examResult.reason instanceof ApiError
        ? examResult.reason.message
        : "دریافت فهرست آزمون‌ها با مشکل مواجه شد.");
    }

    if (summaryResult.status === "fulfilled") {
      setSummary(summaryResult.value);
    } else {
      setSummary(null);
      setSummaryError(true);
    }

    setLoading(false);
    setSummaryLoading(false);
  }, [router]);

  useEffect(() => { void loadExams(); }, [loadExams]);


  return (
    <div className="hr-dashboard stack">
      <section className="hr-page-intro">
        <div>
          <span className="eyebrow">مرکز کنترل استخدام</span>
          <h1 className="title">داشبورد منابع انسانی</h1>
          <p className="subtitle">نمای عملیاتی آزمون‌ها، داوطلبان و تصمیم‌های منابع انسانی</p>
        </div>
        <button className="btn primary hr-create-button" onClick={() => router.push("/hr/exams/new")}>
          <span aria-hidden="true">＋</span> ایجاد آزمون جدید
        </button>
      </section>

      <section className="hr-stat-grid" aria-label="آمار عملیاتی">
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon green">◉</span><span className="hr-stat-label">آزمون‌های فعال</span></div>
          <strong className="green-text">{summaryLoading ? "…" : summaryError ? "—" : (summary?.active_exams ?? 0).toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">آزمون‌های منتشرشده و آماده پذیرش</span>
        </article>
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon neutral">♙</span><span className="hr-stat-label">کل داوطلبان</span></div>
          <strong>{summaryLoading ? "…" : summaryError ? "—" : (summary?.total_candidates ?? 0).toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">ثبت‌شده در تمام آزمون‌ها</span>
        </article>
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon neutral">✓</span><span className="hr-stat-label">تلاش‌های تکمیل‌شده</span></div>
          <strong>{summaryLoading ? "…" : summaryError ? "—" : (summary?.completed_attempts ?? 0).toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">تحویل‌شده، پایان‌یافته یا قطع‌شده</span>
        </article>
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon red">◷</span><span className="hr-stat-label">تصمیم‌های در انتظار</span></div>
          <strong className="red-text">{summaryLoading ? "…" : summaryError ? "—" : (summary?.pending_decisions ?? 0).toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">نیازمند بررسی و تصمیم HR</span>
        </article>
        {summaryError && <p className="muted" role="status">دریافت آمار داشبورد موقتاً ناموفق بود؛ فهرست و مدیریت آزمون‌ها در دسترس است.</p>}
      </section>

      <section className="card hr-exams-card stack" id="exams">
        <div className="section-heading hr-exams-heading">
          <div>
            <span className="eyebrow">مدیریت ارزیابی‌ها</span>
            <h2>آزمون‌ها</h2>
            <p className="subtitle">فهرست آزمون‌های ثبت‌شده در سامانه</p>
          </div>
          <span className="hr-record-count">{exams.length.toLocaleString("fa-IR")} آزمون</span>
        </div>
        {error && <div className="error" role="alert">{error}<button className="btn secondary" style={{ marginRight: 12 }} onClick={() => void loadExams()}>تلاش مجدد</button></div>}
        {loading ? <div className="hr-empty-state"><span className="hr-loading-dot" /><p>در حال دریافت فهرست آزمون‌ها...</p></div> :
          exams.length === 0 && !error ? (
            <div className="hr-empty-state">
              <span className="hr-empty-icon">▤</span>
              <strong>هنوز آزمونی ثبت نشده است</strong>
              <p className="muted">برای شروع فرایند ارزیابی، اولین آزمون را ایجاد کنید.</p>
              <button className="btn primary" onClick={() => router.push("/hr/exams/new")}>ایجاد اولین آزمون</button>
            </div>
          ) : (
            <div className="hr-table-wrap">
              <table className="dashboard-table hr-dashboard-table">
                <thead><tr>{["عنوان آزمون", "مدت‌زمان", "وضعیت", "شروع لینک", "پایان لینک", "عملیات"].map((heading) => <th key={heading}>{heading}</th>)}</tr></thead>
                <tbody>{exams.map((exam) => (
                  <tr key={exam.id}>
                    <td><strong className="hr-exam-title">{exam.title}</strong></td>
                    <td className="nowrap">{exam.duration_minutes.toLocaleString("fa-IR")} دقیقه</td>
                    <td><span className={exam.status === "PUBLISHED" ? "pill ok" : exam.status === "CANCELLED" ? "pill bad" : "pill"}>{statusLabels[exam.status] ?? exam.status}</span></td>
                    <td className="nowrap">{new Date(exam.link_start_at).toLocaleString("fa-IR", { timeZone: "Asia/Tehran" })}</td>
                    <td className="nowrap">{new Date(exam.link_end_at).toLocaleString("fa-IR", { timeZone: "Asia/Tehran" })}</td>
                    <td><button className="btn secondary hr-manage-button" onClick={() => router.push(`/hr/exams/${exam.id}`)}>مدیریت آزمون <span aria-hidden="true">←</span></button></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
      </section>
    </div>
  );
}
