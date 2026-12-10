
"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api, ApiError, getImageUrl } from "@/lib/api-client";
import type { ExamDetail } from "@/types/hr";
import type { AttemptListItemOut } from "@/types/api";

export default function ExamDetailsPage() {
  const params = useParams<{ examId: string }>();
  const examId = params.examId;
  const router = useRouter();

  const [exam, setExam] = useState<ExamDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [publishing, setPublishing] = useState(false);
  const [deletingQuestionId, setDeletingQuestionId] = useState<string | null>(null);
  const [attempts, setAttempts] = useState<AttemptListItemOut[]>([]);
  const [attemptsLoading, setAttemptsLoading] = useState(true);
  const [attemptsError, setAttemptsError] = useState("");

  const loadExam = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const examResult = await api.getExam(examId);
      setExam(examResult);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }

      setError(
        err instanceof ApiError
          ? err.message
          : "دریافت اطلاعات آزمون با مشکل مواجه شد."
      );
    } finally {
      setLoading(false);
    }
  }, [examId, router]);

  useEffect(() => {
    loadExam();
  }, [loadExam]);

  const loadAttempts = useCallback(async () => {
    setAttemptsLoading(true);
    setAttemptsError("");
    try {
      setAttempts(await api.getHRAttempts(examId));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setAttemptsError(err instanceof ApiError ? err.message : "دریافت تلاش‌های داوطلبان ناموفق بود.");
    } finally {
      setAttemptsLoading(false);
    }
  }, [examId, router]);

  useEffect(() => {
    void loadAttempts();
  }, [loadAttempts]);


  async function handlePublish() {
    if (!window.confirm("آیا از انتشار این آزمون اطمینان دارید؟")) {
      return;
    }

    setPublishing(true);
    setError("");

    try {
      await api.publishExam(examId);
      const updatedExam = await api.getExam(examId);
      setExam(updatedExam);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }

      setError(
        err instanceof ApiError
          ? err.message
          : "انتشار آزمون با مشکل مواجه شد."
      );
    } finally {
      setPublishing(false);
    }
  }

  async function handleDeleteQuestion(questionId: string) {
    if (!window.confirm("آیا از حذف این سؤال و گزینه‌های آن مطمئن هستید؟")) {
      return;
    }

    setDeletingQuestionId(questionId);
    setError("");

    try {
      await api.deleteQuestion(questionId);
      const updatedExam = await api.getExam(examId);
      setExam(updatedExam);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }

      setError(
        err instanceof ApiError
          ? err.message
          : "حذف سؤال با مشکل مواجه شد."
      );
    } finally {
      setDeletingQuestionId(null);
    }
  }

  if (loading) {
    return (
      <div className="page">
        <div className="container card">
          <p className="subtitle">در حال دریافت اطلاعات آزمون...</p>
        </div>
      </div>
    );
  }

  if (error && !exam) {
    return (
      <div className="page">
        <div className="container card stack">
          <div className="error">{error}</div>

          <button className="btn secondary" onClick={loadExam}>
            تلاش مجدد
          </button>

          <button
            className="btn secondary"
            onClick={() => router.push("/hr")}
          >
            بازگشت به داشبورد
          </button>
        </div>
      </div>
    );
  }

  if (!exam) return null;

  return (
    <div className="page">
      <div className="container stack">
        <section className="card stack">
          <div className="actions">
            <button
              className="btn secondary"
              onClick={() => router.push("/hr")}
            >
              بازگشت به داشبورد
            </button>
          </div>

          <div>
            <h1 className="title">{exam.title}</h1>

            <div className="status-row">
              <span className="pill">
                {exam.status === "CREATED"
                  ? "پیش‌نویس"
                  : exam.status === "PUBLISHED"
                    ? "منتشرشده"
                    : "لغوشده"}
              </span>

              <span className="pill">
                مدت آزمون: {exam.duration_minutes} دقیقه
              </span>
            </div>
          </div>

          <div className="notice">
            <p>
              شروع اعتبار لینک:{" "}
              {new Date(exam.link_start_at).toLocaleString("fa-IR")}
            </p>

            <p>
              پایان اعتبار لینک:{" "}
              {new Date(exam.link_end_at).toLocaleString("fa-IR")}
            </p>
          </div>

          {error && <div className="error">{error}</div>}

          <div className="actions">
            <button
              className="btn primary"
              onClick={() =>
                router.push(`/hr/exams/${examId}/questions/new`)
              }
              disabled={exam.status !== "CREATED"}
            >
              افزودن سؤال
            </button>

            <button
              className="btn primary"
              onClick={handlePublish}
              disabled={
                publishing ||
                exam.status !== "CREATED" ||
                exam.questions.length === 0
              }
            >
              {publishing ? "در حال انتشار..." : "انتشار آزمون"}
            </button>
          </div>

          {exam.status === "CREATED" &&
            exam.questions.length === 0 && (
              <p className="muted">
                برای انتشار آزمون، ابتدا حداقل یک سؤال اضافه کنید.
              </p>
            )}
        </section>

        <section className="card stack">
          <h2 style={{ margin: 0 }}>سؤالات آزمون</h2>

          {exam.questions.length === 0 ? (
            <div className="notice">
              هنوز سؤالی برای این آزمون ثبت نشده است.
            </div>
          ) : (
            exam.questions.map((question, index) => (
              <div
                key={question.id}
                className="notice stack"
                style={{ gap: 10 }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 12,
                    flexWrap: "wrap",
                  }}
                >
                  <strong>سؤال {index + 1}</strong>

                  <div className="actions">
                    <span className="pill">
                      امتیاز: {question.score}
                    </span>

                    <button
                      className="btn secondary"
                      onClick={() =>
                        router.push(
                          `/hr/exams/${examId}/questions/${question.id}/edit`
                        )
                      }
                      disabled={exam.status !== "CREATED"}
                    >
                      ویرایش سؤال
                    </button>
                    <button
                      className="btn secondary"
                      onClick={() => void handleDeleteQuestion(question.id)}
                      disabled={
                        exam.status !== "CREATED" ||
                        deletingQuestionId !== null
                      }
                    >
                      {deletingQuestionId === question.id
                        ? "در حال حذف..."
                        : "حذف سؤال"}
                    </button>
                  </div>
                </div>

                <p style={{ margin: 0, lineHeight: 1.9 }}>
                  {question.text}
                </p>

                {question.image_url && (
                  <img
                    src={getImageUrl(question.image_url) ?? ""}
                    alt={`تصویر سؤال ${index + 1}`}
                    style={{
                      maxWidth: "100%",
                      maxHeight: 260,
                      objectFit: "contain",
                      borderRadius: 10,
                    }}
                  />
                )}

                <div className="stack" style={{ gap: 8 }}>
                  {question.options
                    .slice()
                    .sort(
                      (a, b) => a.display_order - b.display_order
                    )
                    .map((option) => (
                      <div
                        key={option.id}
                        className={
                          option.id === question.correct_option_id
                            ? "success"
                            : "notice"
                        }
                        style={{ padding: 10 }}
                      >
                        {option.text}

                        {option.image_url && (
                          <img
                            src={getImageUrl(option.image_url) ?? ""}
                            alt="تصویر گزینه"
                            style={{
                              display: "block",
                              maxWidth: "100%",
                              maxHeight: 180,
                              objectFit: "contain",
                              borderRadius: 10,
                              marginTop: 8,
                            }}
                          />
                        )}

                        {option.id === question.correct_option_id &&
                          " (پاسخ صحیح)"}
                      </div>
                    ))}
                </div>
              </div>
            ))
          )}
        </section>

        <section className="card stack">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
            <h2 style={{ margin: 0 }}>تلاش‌های داوطلبان</h2>
            <div className="actions">
              <button className="btn secondary" onClick={() => router.push(`/hr/exams/${examId}/candidates`)}>مدیریت داوطلبان</button>
              <button className="btn secondary" onClick={() => void loadAttempts()} disabled={attemptsLoading}>{attemptsLoading ? "در حال دریافت..." : "به‌روزرسانی"}</button>
            </div>
          </div>
          {attemptsError && <div className="error">{attemptsError}</div>}
          {attemptsLoading ? <p className="muted">در حال دریافت...</p> : attempts.length === 0 ? (
            <div className="notice">هنوز هیچ تلاشی برای این آزمون ثبت نشده است.</div>
          ) : attempts.map(({ attempt, candidate }) => (
            <div key={attempt.id} className="notice" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div>
                <strong>{candidate.first_name} {candidate.last_name}</strong>
                <div className="muted">{candidate.email || candidate.phone || "بدون اطلاعات تماس"}</div>
                <div className="muted">وضعیت: {({NOT_STARTED:"شروع‌نشده",IN_PROGRESS:"در حال انجام",SUBMITTED:"ارسال‌شده",TIMED_OUT:"پایان زمان",INTERRUPTED:"متوقف‌شده",CANCELLED:"لغوشده"} as Record<string,string>)[attempt.status] || attempt.status}</div>
                <div className="muted">امتیاز: {attempt.score ?? "ثبت‌نشده"} / {attempt.max_score ?? "؟"}</div>
              </div>
              <button className="btn primary" onClick={() => router.push(`/hr/attempts/${attempt.id}`)}>مشاهده جزئیات</button>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
