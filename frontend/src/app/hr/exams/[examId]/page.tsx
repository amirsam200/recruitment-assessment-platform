
"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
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
  const [unpublishing, setUnpublishing] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [deletingQuestionId, setDeletingQuestionId] = useState<string | null>(null);
  const [attempts, setAttempts] = useState<AttemptListItemOut[]>([]);
  const [attemptsLoading, setAttemptsLoading] = useState(true);
  const [attemptsError, setAttemptsError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [recordingFilter, setRecordingFilter] = useState("");
  const [decisionFilter, setDecisionFilter] = useState("");
  const [downloadingExcel, setDownloadingExcel] = useState(false);
  const [excelError, setExcelError] = useState("");

  async function downloadExcel() {
    setDownloadingExcel(true);
    setExcelError("");
    try {
      const { blob, filename } = await api.downloadExamExcel(examId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setExcelError(err instanceof ApiError ? err.message : "دریافت فایل Excel با مشکل مواجه شد.");
    } finally {
      setDownloadingExcel(false);
    }
  }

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
      setAttempts(await api.getHRAttempts(examId, {
        status: statusFilter || undefined,
        recording: recordingFilter ? (recordingFilter as "COMPLETE" | "INCOMPLETE") : undefined,
        decision: decisionFilter || undefined,
      }));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setAttemptsError(err instanceof ApiError ? err.message : "دریافت تلاش‌های داوطلبان ناموفق بود.");
    } finally {
      setAttemptsLoading(false);
    }
  }, [examId, router, statusFilter, recordingFilter, decisionFilter]);

  useEffect(() => {
    void loadAttempts();
  }, [loadAttempts]);

  const resultAnalytics = useMemo(() => {
    const scoredAttempts = attempts.flatMap(({ attempt }) => {
      if (attempt.score === null || attempt.max_score === null) return [];
      const score = Number(attempt.score);
      const maxScore = Number(attempt.max_score);
      if (!Number.isFinite(score) || !Number.isFinite(maxScore) || maxScore <= 0) return [];
      return [{ percentage: (score / maxScore) * 100 }];
    });

    const averagePercentage = scoredAttempts.length
      ? scoredAttempts.reduce((sum, item) => sum + item.percentage, 0) / scoredAttempts.length
      : null;

    return {
      total: attempts.length,
      scored: scoredAttempts.length,
      averagePercentage,
      accepted: attempts.filter(({ decision }) => decision === "ACCEPT").length,
      rejected: attempts.filter(({ decision }) => decision === "REJECT").length,
      needsReview: attempts.filter(({ decision }) => decision === "NEEDS_REVIEW").length,
      pendingDecision: attempts.filter(({ attempt, decision }) => decision === null && ["SUBMITTED", "TIMED_OUT", "INTERRUPTED"].includes(attempt.status)).length,
    };
  }, [attempts]);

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

  async function handleUnpublishExam() {
    if (!window.confirm("آزمون به پیش‌نویس بازمی‌گردد و تا انتشار مجدد شروع آن ممکن نخواهد بود. ادامه می‌دهید؟")) return;
    setUnpublishing(true);
    setError("");
    try {
      await api.unpublishExam(examId);
      const updatedExam = await api.getExam(examId);
      setExam(updatedExam);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof ApiError ? err.message : "بازگردانی آزمون به پیش‌نویس ناموفق بود.");
    } finally {
      setUnpublishing(false);
    }
  }

  async function handleCancelExam() {
    if (!window.confirm("با لغو آزمون، لینک‌های داوطلبان غیرفعال می‌شوند. سوابق تلاش‌های قبلی حفظ می‌شوند. آیا مطمئن هستید؟")) {
      return;
    }

    setCancelling(true);
    setError("");

    try {
      await api.cancelExam(examId);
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
          : "لغو آزمون با مشکل مواجه شد."
      );
    } finally {
      setCancelling(false);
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
    <div className="exam-detail-page stack">
      <section className="exam-overview-card card stack">
        <div className="exam-overview-top">
          <div className="exam-title-group">
            <span className="eyebrow">جزئیات ارزیابی</span>
            <h1 className="title">{exam.title}</h1>
            <div className="exam-meta-pills">
              <span className={`pill ${exam.status === "PUBLISHED" ? "ok" : exam.status === "CANCELLED" ? "bad" : ""}`}>
                <span className="exam-status-dot" />
                {exam.status === "CREATED" ? "پیش‌نویس" : exam.status === "PUBLISHED" ? "منتشرشده" : "لغوشده"}
              </span>
              <span className="pill exam-duration-pill">مدت آزمون: {exam.duration_minutes.toLocaleString("fa-IR")} دقیقه</span>
            </div>
          </div>
          <button className="btn secondary exam-back-button" onClick={() => router.push("/hr")}>
            <span aria-hidden="true">→</span> بازگشت به داشبورد
          </button>
        </div>

        <div className="exam-validity-grid">
          <div className="exam-validity-item">
            <span className="exam-validity-icon">◷</span>
            <div><span className="exam-validity-label">شروع اعتبار لینک</span><strong>{new Date(exam.link_start_at).toLocaleString("fa-IR", { timeZone: "Asia/Tehran" })}</strong></div>
          </div>
          <div className="exam-validity-item">
            <span className="exam-validity-icon">◷</span>
            <div><span className="exam-validity-label">پایان اعتبار لینک</span><strong>{new Date(exam.link_end_at).toLocaleString("fa-IR", { timeZone: "Asia/Tehran" })}</strong></div>
          </div>
        </div>

        {error && <div className="error">{error}</div>}
        <div className="exam-primary-actions">
          <button className="btn primary" onClick={() => router.push(`/hr/exams/${examId}/questions/new`)} disabled={exam.status !== "CREATED"}>
            <span aria-hidden="true">＋</span> افزودن سؤال
          </button>
          <button className="btn secondary" onClick={handlePublish} disabled={publishing || exam.status !== "CREATED" || exam.questions.length === 0}>
            {publishing ? "در حال انتشار..." : "انتشار آزمون"}
          </button>
          {exam.status === "PUBLISHED" && (
            <button className="btn secondary" onClick={() => void handleUnpublishExam()} disabled={unpublishing || cancelling}>
              {unpublishing ? "در حال بازگردانی..." : "بازگردانی به پیش‌نویس"}
            </button>
          )}
          {exam.status === "PUBLISHED" && (
            <button className="btn secondary exam-delete-button" onClick={() => void handleCancelExam()} disabled={cancelling}>
              {cancelling ? "در حال لغو..." : "لغو آزمون"}
            </button>
          )}
          {exam.status === "CREATED" && exam.questions.length === 0 && <span className="muted exam-publish-hint">برای انتشار، ابتدا حداقل یک سؤال اضافه کنید.</span>}
        </div>
      </section>

      <section className="card exam-section-card stack">
        <div className="exam-section-heading">
          <div><span className="eyebrow">محتوای ارزیابی</span><h2>سؤالات آزمون</h2><p className="subtitle">متن سؤال، گزینه‌ها و پاسخ صحیح</p></div>
          <span className="exam-count-chip">{exam.questions.length.toLocaleString("fa-IR")} سؤال</span>
        </div>

        {exam.questions.length === 0 ? (
          <div className="exam-empty-state"><span className="hr-empty-icon">؟</span><strong>هنوز سؤالی ثبت نشده است</strong><p className="muted">برای تکمیل آزمون، اولین سؤال را اضافه کنید.</p></div>
        ) : (
          <div className="exam-question-list">
            {exam.questions.map((question, index) => (
              <article key={question.id} className="exam-question-card">
                <div className="exam-question-head">
                  <div className="exam-question-number"><span>سؤال</span><strong>{(index + 1).toLocaleString("fa-IR")}</strong></div>
                  <span className="exam-score-chip">بارم سؤال: {Number(question.score).toLocaleString("fa-IR")}</span>
                  <div className="exam-question-actions">
                    <button className="btn secondary" onClick={() => router.push(`/hr/exams/${examId}/questions/${question.id}/edit`)} disabled={exam.status !== "CREATED"}>ویرایش</button>
                    <button className="btn secondary exam-delete-button" onClick={() => void handleDeleteQuestion(question.id)} disabled={exam.status !== "CREATED" || deletingQuestionId !== null}>
                      {deletingQuestionId === question.id ? "در حال حذف..." : "حذف"}
                    </button>
                  </div>
                </div>
                <p className="exam-question-text">{question.text}</p>
                {question.image_url && <img src={getImageUrl(question.image_url) ?? ""} alt={`تصویر سؤال ${index + 1}`} className="exam-question-image" />}
                <div className="exam-options-list">
                  {question.options.slice().sort((a,b) => a.display_order - b.display_order).map((option, optionIndex) => {
                    const isCorrect = option.id === question.correct_option_id;
                    return (
                      <div key={option.id} className={isCorrect ? "exam-option-row correct" : "exam-option-row"}>
                        <span className="exam-option-index">{(optionIndex + 1).toLocaleString("fa-IR")}</span>
                        <div className="exam-option-content">
                          <span>{option.text}</span>
                          {option.image_url && <img src={getImageUrl(option.image_url) ?? ""} alt="تصویر گزینه" className="exam-option-image" />}
                        </div>
                        {isCorrect && <span className="exam-correct-label">✓ پاسخ صحیح</span>}
                      </div>
                    );
                  })}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="card exam-section-card stack">
        <div className="exam-section-heading">
          <div><span className="eyebrow">نتایج ارزیابی</span><h2>تلاش‌های داوطلبان</h2><p className="subtitle">وضعیت و نتیجه شرکت‌کنندگان در این آزمون</p></div>
          <span className="exam-count-chip">{attempts.length.toLocaleString("fa-IR")} نتیجه مطابق فیلتر</span>
        </div>
        <div className="exam-attempt-toolbar">
          <button className="btn secondary" onClick={() => router.push(`/hr/exams/${examId}/candidates`)}>مدیریت داوطلبان</button>
          <button className="btn secondary" onClick={() => void loadAttempts()} disabled={attemptsLoading}>{attemptsLoading ? "در حال دریافت..." : "به‌روزرسانی"}</button>
          <button className="btn secondary" onClick={() => void downloadExcel()} disabled={downloadingExcel}>{downloadingExcel ? "در حال آماده‌سازی..." : "دانلود Excel"}</button>
        </div>
        <div className="exam-attempt-toolbar" aria-label="فیلتر تلاش‌ها">
          <label className="candidate-entry-field">
            <span>وضعیت تلاش</span>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">همه وضعیت‌ها</option>
              <option value="NOT_STARTED">شروع‌نشده</option>
              <option value="IN_PROGRESS">در حال انجام</option>
              <option value="SUBMITTED">ارسال‌شده</option>
              <option value="TIMED_OUT">پایان زمان</option>
              <option value="INTERRUPTED">متوقف‌شده</option>
              <option value="CANCELLED">لغوشده</option>
            </select>
          </label>
          <label className="candidate-entry-field">
            <span>وضعیت ضبط</span>
            <select value={recordingFilter} onChange={(e) => setRecordingFilter(e.target.value)}>
              <option value="">همه وضعیت‌ها</option>
              <option value="COMPLETE">کامل</option>
              <option value="INCOMPLETE">ناقص یا بدون ضبط کامل</option>
            </select>
          </label>
          <label className="candidate-entry-field">
            <span>تصمیم HR</span>
            <select value={decisionFilter} onChange={(e) => setDecisionFilter(e.target.value)}>
              <option value="">همه تصمیم‌ها</option>
              <option value="UNSET">ثبت‌نشده</option>
              <option value="ACCEPT">قبول</option>
              <option value="REJECT">رد</option>
              <option value="NEEDS_REVIEW">نیازمند بازبینی</option>
            </select>
          </label>
        </div>
        {!attemptsLoading && !attemptsError && attempts.length > 0 && (
          <section className="stack" aria-label="خلاصه آماری نتایج">
            <div className="candidate-section-heading">
              <div><span className="eyebrow">نمای کلی</span><h3>خلاصه نتایج مطابق فیلترها</h3></div>
              <span className="exam-count-chip">بر اساس {resultAnalytics.total.toLocaleString("fa-IR")} تلاش</span>
            </div>
            <div className="hr-stat-grid hr-attempts-summary">
              <article className="hr-stat-card">
                <div className="hr-stat-top"><span className="hr-stat-icon neutral">◎</span><span className="hr-stat-label">کل تلاش‌ها</span></div>
                <strong>{resultAnalytics.total.toLocaleString("fa-IR")}</strong>
                <span className="hr-stat-caption">مطابق فیلترهای انتخاب‌شده</span>
              </article>
              <article className="hr-stat-card">
                <div className="hr-stat-top"><span className="hr-stat-icon green">✓</span><span className="hr-stat-label">تلاش‌های نمره‌دار</span></div>
                <strong>{resultAnalytics.scored.toLocaleString("fa-IR")}</strong>
                <span className="hr-stat-caption">دارای نمره معتبر و بارم مثبت</span>
              </article>
              <article className="hr-stat-card">
                <div className="hr-stat-top"><span className="hr-stat-icon neutral">٪</span><span className="hr-stat-label">میانگین درصد نمره</span></div>
                <strong>{resultAnalytics.averagePercentage === null ? "در دسترس نیست" : `${new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 }).format(resultAnalytics.averagePercentage)}٪`}</strong>
                <span className="hr-stat-caption">میانگین نسبت نمره به بارم هر تلاش</span>
              </article>
              <article className="hr-stat-card">
                <div className="hr-stat-top"><span className="hr-stat-icon red">◷</span><span className="hr-stat-label">در انتظار تصمیم HR</span></div>
                <strong>{resultAnalytics.pendingDecision.toLocaleString("fa-IR")}</strong>
                <span className="hr-stat-caption">آماده بررسی و ثبت تصمیم</span>
              </article>
            </div>
            <div className="exam-attempt-toolbar" aria-label="توزیع تصمیم‌های منابع انسانی">
              <span className="exam-count-chip">پذیرفته‌شده: {resultAnalytics.accepted.toLocaleString("fa-IR")}</span>
              <span className="exam-count-chip">ردشده: {resultAnalytics.rejected.toLocaleString("fa-IR")}</span>
              <span className="exam-count-chip">نیازمند بازبینی: {resultAnalytics.needsReview.toLocaleString("fa-IR")}</span>
            </div>
          </section>
        )}
        {attemptsError && <div className="error">{attemptsError}</div>}
        {excelError && <div className="error">{excelError}</div>}
        {attemptsLoading ? <div className="exam-empty-state"><span className="hr-loading-dot" /><p className="muted">در حال دریافت تلاش‌ها...</p></div> :
          attemptsError ? null : attempts.length === 0 ? <div className="exam-empty-state"><span className="hr-empty-icon">◎</span><strong>{statusFilter || recordingFilter || decisionFilter ? "نتیجه‌ای با فیلترهای انتخاب‌شده پیدا نشد" : "هنوز تلاشی ثبت نشده است"}</strong><p className="muted">{statusFilter || recordingFilter || decisionFilter ? "فیلترها را تغییر دهید یا پاک کنید تا نتایج بیشتری ببینید." : "پس از شروع آزمون توسط داوطلبان، نتایج اینجا نمایش داده می‌شود."}</p></div> :
          <div className="exam-attempt-list">
            {attempts.map(({attempt,candidate,decision}, index) => (
              <article key={attempt.id} className="exam-attempt-row">
                <div className="exam-candidate-avatar" aria-label={`شماره ردیف ${index + 1}`}>{(index + 1).toLocaleString("fa-IR")}</div>
                <div className="exam-candidate-info">
                  <strong>{candidate.first_name} {candidate.last_name}</strong>
                  <span>{candidate.email || candidate.phone || "بدون اطلاعات تماس"}</span>
                  <span>وضعیت تلاش: {({NOT_STARTED:"شروع‌نشده",IN_PROGRESS:"در حال انجام",SUBMITTED:"ارسال‌شده",TIMED_OUT:"پایان زمان",INTERRUPTED:"متوقف‌شده",CANCELLED:"لغوشده"} as Record<string,string>)[attempt.status] || attempt.status}</span>
                  <span>زمان شروع: {attempt.started_at ? new Date(attempt.started_at).toLocaleString("fa-IR", { timeZone: "Asia/Tehran" }) : "هنوز شروع نشده"}</span>
                  <span>وضعیت ضبط: {attempt.recording_status === "COMPLETE" ? "کامل" : attempt.recording_status ? "ناقص یا در حال ضبط" : "بدون ضبط"}</span>
                  <span>تصمیم HR: {({ACCEPT:"پذیرفته‌شده",REJECT:"ردشده",NEEDS_REVIEW:"نیازمند بازبینی"} as Record<string,string>)[decision ?? ""] || "ثبت‌نشده"}</span>
                </div>
                <div className="exam-attempt-score"><span>امتیاز کسب‌شده</span><strong>{attempt.score ?? "ثبت‌نشده"} <small>/ {attempt.max_score ?? "؟"}</small></strong></div>
                <button className="btn primary exam-review-button" onClick={() => router.push(`/hr/attempts/${attempt.id}`)}>مشاهده جزئیات <span aria-hidden="true">←</span></button>
              </article>
            ))}
          </div>
        }
      </section>
    </div>
  );
}
