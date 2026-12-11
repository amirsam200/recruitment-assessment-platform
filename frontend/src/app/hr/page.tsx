"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { Exam } from "@/types/hr";

const statusLabels: Record<Exam["status"], string> = {
  CREATED: "پیش‌نویس",
  PUBLISHED: "منتشرشده",
  CANCELLED: "لغوشده",
};

export default function HRDashboardPage() {
  const router = useRouter();
  const [exams, setExams] = useState<Exam[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadExams = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setExams(await api.getExams());
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof ApiError ? err.message : "دریافت فهرست آزمون‌ها با مشکل مواجه شد.");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => { void loadExams(); }, [loadExams]);

  const publishedCount = exams.filter((exam) => exam.status === "PUBLISHED").length;
  const draftCount = exams.filter((exam) => exam.status === "CREATED").length;
  const cancelledCount = exams.filter((exam) => exam.status === "CANCELLED").length;

  return (
    <div className="hr-dashboard stack">
      <section className="hr-page-intro">
        <div>
          <span className="eyebrow">مرکز کنترل استخدام</span>
          <h1 className="title">داشبورد منابع انسانی</h1>
          <p className="subtitle">نمای کلی آزمون‌ها و وضعیت انتشار آن‌ها</p>
        </div>
        <button className="btn primary hr-create-button" onClick={() => router.push("/hr/exams/new")}>
          <span aria-hidden="true">＋</span> ایجاد آزمون جدید
        </button>
      </section>

      <section className="hr-stat-grid" aria-label="آمار آزمون‌ها">
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon neutral">▤</span><span className="hr-stat-label">کل آزمون‌ها</span></div>
          <strong>{loading ? "…" : exams.length.toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">تمام آزمون‌های ثبت‌شده</span>
        </article>
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon green">✓</span><span className="hr-stat-label">آزمون‌های منتشرشده</span></div>
          <strong className="green-text">{loading ? "…" : publishedCount.toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">آماده پذیرش داوطلب</span>
        </article>
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon red">✎</span><span className="hr-stat-label">پیش‌نویس‌ها</span></div>
          <strong className="red-text">{loading ? "…" : draftCount.toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">در انتظار تکمیل و انتشار</span>
        </article>
        <article className="hr-stat-card">
          <div className="hr-stat-top"><span className="hr-stat-icon muted-icon">−</span><span className="hr-stat-label">آزمون‌های لغوشده</span></div>
          <strong>{loading ? "…" : cancelledCount.toLocaleString("fa-IR")}</strong>
          <span className="hr-stat-caption">از چرخه انتشار خارج شده</span>
        </article>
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
                    <td className="nowrap">{new Date(exam.link_start_at).toLocaleString("fa-IR")}</td>
                    <td className="nowrap">{new Date(exam.link_end_at).toLocaleString("fa-IR")}</td>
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
