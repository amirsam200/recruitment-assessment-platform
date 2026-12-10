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
  const [loggingOut, setLoggingOut] = useState(false);

  const loadExams = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const result = await api.getExams();
      setExams(result);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }

      setError(
        err instanceof ApiError
          ? err.message
          : "دریافت فهرست آزمون‌ها با مشکل مواجه شد."
      );
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    loadExams();
  }, [loadExams]);

  async function handleLogout() {
    setLoggingOut(true);
    setError("");

    try {
      await api.logout();
      router.replace("/login");
      router.refresh();
    } catch {
      setError("خروج از حساب انجام نشد. لطفاً دوباره تلاش کنید.");
      setLoggingOut(false);
    }
  }

  return (
    <div className="page">
      <div className="container stack">
        <header className="card">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 16,
              flexWrap: "wrap",
            }}
          >
            <div>
              <h1 className="title">پنل منابع انسانی اُکالا</h1>
              <p className="subtitle">
                مدیریت آزمون‌های استخدامی و داوطلبان
              </p>
            </div>

            <button
              className="btn secondary"
              onClick={handleLogout}
              disabled={loggingOut}
            >
              {loggingOut ? "در حال خروج..." : "خروج از حساب"}
            </button>
          </div>
        </header>

        <section className="card stack">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 12,
              flexWrap: "wrap",
            }}
          >
            <div>
              <h2 style={{ margin: "0 0 8px" }}>آزمون‌ها</h2>
              <p className="muted" style={{ margin: 0 }}>
                فهرست آزمون‌های ثبت‌شده در سامانه
              </p>
            </div>

            <button
              className="btn primary"
              onClick={() => router.push("/hr/exams/new")}
            >
              ایجاد آزمون جدید
            </button>
          </div>

          {error && (
            <div className="error" role="alert">
              {error}
              <button
                className="btn secondary"
                style={{ marginRight: 12 }}
                onClick={loadExams}
              >
                تلاش مجدد
              </button>
            </div>
          )}

          {loading ? (
            <p className="muted">در حال دریافت فهرست آزمون‌ها...</p>
          ) : exams.length === 0 && !error ? (
            <div className="notice">
              هنوز آزمونی در سامانه ثبت نشده است.
              <p className="muted">
                برای شروع، روی «ایجاد آزمون جدید» کلیک کنید.
              </p>
            </div>
          ) : (
            <div style={{ overflowX: "auto" }}>
              <table
                style={{
                  width: "100%",
                  borderCollapse: "collapse",
                  textAlign: "right",
                }}
              >
                <thead>
                  <tr>
                    {[
                      "عنوان آزمون",
                      "مدت‌زمان",
                      "وضعیت",
                      "شروع لینک",
                      "پایان لینک",
                      "عملیات",
                    ].map((heading) => (
                      <th
                        key={heading}
                        style={{
                          padding: 12,
                          borderBottom: "1px solid var(--border)",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {heading}
                      </th>
                    ))}
                  </tr>
                </thead>

                <tbody>
                  {exams.map((exam) => (
                    <tr key={exam.id}>
                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid var(--border)",
                        }}
                      >
                        {exam.title}
                      </td>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid var(--border)",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {exam.duration_minutes} دقیقه
                      </td>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid var(--border)",
                          whiteSpace: "nowrap",
                        }}
                      >
                        <span className="pill">
                          {statusLabels[exam.status] ?? exam.status}
                        </span>
                      </td>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid var(--border)",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {new Date(exam.link_start_at).toLocaleString("fa-IR")}
                      </td>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid var(--border)",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {new Date(exam.link_end_at).toLocaleString("fa-IR")}
                      </td>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid var(--border)",
                          whiteSpace: "nowrap",
                        }}
                      >
                        <button
                          className="btn secondary"
                          onClick={() =>
                            router.push(`/hr/exams/${exam.id}`)
                          }
                        >
                          مدیریت آزمون
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}