"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, getImageUrl } from "@/lib/api-client";
import { useAttemptRecorder } from "@/components/candidate/useAttemptRecorder";
import { useCameraPresenceMonitor } from "@/components/candidate/useCameraPresenceMonitor";
import { BrandLogo } from "@/components/brand-logo";
import type { AttemptStateOut } from "@/types/api";

function getCompletionCopy(status: string) {
  switch (status) {
    case "SUBMITTED":
      return {
        title: "آزمون با موفقیت ارسال شد",
        message: "پاسخ‌های ثبت‌شده شما دریافت شده‌اند. این تلاش دیگر قابل ویرایش یا ادامه نیست.",
        tone: "success",
      };
    case "TIMED_OUT":
      return {
        title: "زمان آزمون به پایان رسید",
        message: "زمان مجاز آزمون تمام شده است. پاسخ‌هایی که تا آن لحظه ثبت کرده‌اید حفظ شده‌اند.",
        tone: "warning",
      };
    case "INTERRUPTED":
      return {
        title: "آزمون متوقف شد",
        message: "امکان بازیابی ضبط در مهلت تعیین‌شده فراهم نشد. پاسخ‌های ثبت‌شده تا پیش از توقف حفظ شده‌اند.",
        tone: "warning",
      };
    case "CANCELLED":
      return {
        title: "این آزمون لغو شده است",
        message: "این تلاش به دلیل لغو آزمون قابل ادامه نیست. برای اطلاع از وضعیت بعدی با برگزارکننده تماس بگیرید.",
        tone: "neutral",
      };
    default:
      return {
        title: "امکان ادامه آزمون وجود ندارد",
        message: "وضعیت این تلاش اجازه ادامه آزمون را نمی‌دهد. برای پیگیری با برگزارکننده تماس بگیرید.",
        tone: "neutral",
      };
  }
}

function formatTime(seconds: number) {
  const s = Math.max(0, seconds);
  const mm = Math.floor(s / 60).toString().padStart(2, "0");
  const ss = Math.floor(s % 60).toString().padStart(2, "0");
  return `${mm}:${ss}`;
}

export function CandidateExam({
  attemptId,
  initialStreams,
}: {
  attemptId: string;
  initialStreams: { camera: MediaStream; screen: MediaStream } | null;
}) {
  const [state, setState] = useState<AttemptStateOut | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [pauseSecondsLeft, setPauseSecondsLeft] = useState(120);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [online, setOnline] = useState(true);
  const [sessionLost, setSessionLost] = useState(false);
  const wasInProgress = useRef(false);
  const loadRequestSequence = useRef(0);
  const lastQuestionProgressAt = useRef(Date.now());
  const idleStartedAt = useRef<number | null>(null);
  const skipInFlight = useRef(false);
  const recorder = useAttemptRecorder(attemptId, state?.attempt.status === "IN_PROGRESS", initialStreams);
  useCameraPresenceMonitor(attemptId, recorder.cameraStream);

  const load = useCallback(async () => {
    const requestId = ++loadRequestSequence.current;
    try {
      const result = await api.getAttempt(attemptId);
      if (requestId !== loadRequestSequence.current) return;
      setState(result);
      if (result.attempt.deadline_at) {
        const deadline = new Date(result.attempt.deadline_at).getTime();
        const pausedAt = result.attempt.paused_at ? new Date(result.attempt.paused_at).getTime() : null;
        setSecondsLeft(Math.max(0, Math.floor((pausedAt !== null ? deadline - pausedAt : deadline - Date.now()) / 1000)));
      }
    } catch (err) {
      if (requestId !== loadRequestSequence.current) return;
      if (err instanceof ApiError && err.code === "SESSION_REPLACED") {
        setSessionLost(true);
        setError("این آزمون در مرورگر دیگری فعال شده است. برای جلوگیری از تداخل، این نشست متوقف شد.");
        void recorder.stopAndCompleteAll().catch(() => undefined);
      } else {
        setError(err instanceof ApiError ? err.message : "بازیابی آزمون انجام نشد.");
      }
    } finally {
      if (requestId === loadRequestSequence.current) setLoading(false);
    }
  }, [attemptId, recorder.stopAndCompleteAll]);

  useEffect(() => { setOnline(navigator.onLine); void load(); }, [load]);

  useEffect(() => {
    const poll = window.setInterval(() => {
      if (!sessionLost && !saving && !submitting && state?.attempt.status === "IN_PROGRESS") void load();
    }, 5000);
    return () => window.clearInterval(poll);
  }, [load, sessionLost, saving, submitting, state?.attempt.status]);

  useEffect(() => {
    const handleOnline = () => { setOnline(true); void api.createEvent(attemptId, "NETWORK_ONLINE").catch(() => undefined); };
    const handleOffline = () => { setOnline(false); void api.createEvent(attemptId, "NETWORK_OFFLINE").catch(() => undefined); };
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [attemptId]);

  useEffect(() => {
    if (state?.attempt.status === "IN_PROGRESS") {
      wasInProgress.current = true;
      return;
    }
    if (wasInProgress.current) {
      wasInProgress.current = false;
      void recorder.stopAndCompleteAll().catch(() => setError("تکمیل ضبط انجام نشد. لطفاً وضعیت فایل‌های ضبط را بررسی کنید."));
    }
  }, [state?.attempt.status, recorder.stopAndCompleteAll]);

  useEffect(() => {
    const status = state?.attempt.status;
    if (status === "CANCELLED") {
      idleStartedAt.current = null;
      return;
    }
    if (
      !["SUBMITTED", "TIMED_OUT", "INTERRUPTED"].includes(status ?? "") ||
      idleStartedAt.current === null
    ) return;
    const durationMs = Date.now() - idleStartedAt.current;
    idleStartedAt.current = null;
    void api.createEvent(attemptId, "IDLE_ENDED", durationMs);
  }, [attemptId, state?.attempt.status]);

  const resumeEventForPause = useRef<string | null>(null);

  useEffect(() => {
    const pausedAt = state?.attempt.paused_at;
    if (!pausedAt) {
      resumeEventForPause.current = null;
      return;
    }
    if (!recorder.state.cameraActive || !recorder.state.screenActive || resumeEventForPause.current === pausedAt) return;

    resumeEventForPause.current = pausedAt;
    void api.createEvent(attemptId, "RECORDING_RESUMED")
      .then(() => load())
      .catch((err) => {
        resumeEventForPause.current = null;
        if (err instanceof ApiError && err.code === "RECORDING_NOT_PAUSED") {
          // The server may have committed the resume while its response was lost.
          // Reconcile authoritative attempt state instead of retrying a false resume.
          void load();
          return;
        }
        setError("ازسرگیری ضبط در سرور ثبت نشد. اتصال را بررسی کنید و دوباره وضعیت ضبط را بررسی کنید.");
      });
  }, [attemptId, state, recorder.state.cameraActive, recorder.state.screenActive, load]);

  useEffect(() => {
    if (!state?.attempt.deadline_at || state.attempt.status !== "IN_PROGRESS") return;
    if (state.attempt.paused_at) {
      const pauseStartedAt = new Date(state.attempt.paused_at).getTime();
      const frozen = Math.max(0, Math.floor((new Date(state.attempt.deadline_at).getTime() - pauseStartedAt) / 1000));
      setSecondsLeft(frozen);
      const updateRecoveryTimer = () => {
        setPauseSecondsLeft(Math.max(0, 120 - Math.floor((Date.now() - pauseStartedAt) / 1000)));
      };
      updateRecoveryTimer();
      const recoveryTimer = window.setInterval(updateRecoveryTimer, 1000);
      return () => window.clearInterval(recoveryTimer);
    }
    setPauseSecondsLeft(120);
    const timer = window.setInterval(() => {
      const remaining = Math.max(0, Math.floor((new Date(state.attempt.deadline_at!).getTime() - Date.now()) / 1000));
      setSecondsLeft(remaining);
      if (remaining === 0) void load();
    }, 1000);
    return () => window.clearInterval(timer);
  }, [state?.attempt.deadline_at, state?.attempt.paused_at, state?.attempt.status, load]);

  useEffect(() => {
    // Visibility telemetry belongs to the active exam window only. The HR
    // report must not accumulate tab events after submission or timeout.
    if (state?.attempt.status !== "IN_PROGRESS") return;
    const onVisibility = () => {
      if (state.attempt.status !== "IN_PROGRESS") return;
      void api.createEvent(attemptId, document.hidden ? "TAB_HIDDEN" : "TAB_VISIBLE");
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, [attemptId, state?.attempt.status]);

  useEffect(() => {
    if (state?.attempt.status !== "IN_PROGRESS") return;
    const logClipboard = (type: "COPY" | "PASTE" | "CUT") => (event: ClipboardEvent) => {
      event.preventDefault();
      void api.createEvent(attemptId, type);
    };
    const onCopy = logClipboard("COPY");
    const onPaste = logClipboard("PASTE");
    const onCut = logClipboard("CUT");
    document.addEventListener("copy", onCopy);
    document.addEventListener("paste", onPaste);
    document.addEventListener("cut", onCut);

    const idleTimer = window.setInterval(() => {
      const now = Date.now();
      // PRD DD-10 defines inactivity by answer changes or advancing questions,
      // not by incidental mouse/keyboard movement.
      if (idleStartedAt.current === null && now - lastQuestionProgressAt.current >= 180_000) {
        idleStartedAt.current = now;
        void api.createEvent(attemptId, "IDLE_STARTED");
      }
    }, 5000);

    return () => {
      document.removeEventListener("copy", onCopy);
      document.removeEventListener("paste", onPaste);
      document.removeEventListener("cut", onCut);
      window.clearInterval(idleTimer);
    };
  }, [attemptId, state?.attempt.status]);

  function markQuestionProgress() {
    const now = Date.now();
    if (idleStartedAt.current !== null) {
      void api.createEvent(attemptId, "IDLE_ENDED", now - idleStartedAt.current);
      idleStartedAt.current = null;
    }
    lastQuestionProgressAt.current = now;
  }

  async function choose(optionId: string) {
    if (!state?.current_question || saving || state.attempt.status !== "IN_PROGRESS" || state.attempt.paused_at) return;
    if (!recorder.state.cameraActive || !recorder.state.screenActive) {
      setError("تا زمان فعال‌شدن هر دو ضبط دوربین و صفحه‌نمایش، امکان ثبت پاسخ وجود ندارد.");
      return;
    }
    loadRequestSequence.current += 1;
    setError("");
    setSaving(true);
    try {
      await api.saveAnswer(attemptId, state.current_question.question.id, optionId);
      markQuestionProgress();
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "ذخیره پاسخ انجام نشد.");
      await load();
    } finally {
      setSaving(false);
    }
  }

  async function goNext() {
    const current = state?.current_question;
    if (!current) return;
    // Unanswered: keep the existing skip flow and its own confirmation.
    if (!current.selected_option_id) {
      await skipCurrent();
      return;
    }
    if (
      submitting ||
      saving ||
      skipInFlight.current ||
      !state ||
      state.attempt.status !== "IN_PROGRESS" ||
      state.attempt.paused_at ||
      !online
    ) return;
    if (!recorder.state.cameraActive || !recorder.state.screenActive) {
      setError("تا زمان فعال‌شدن هر دو ضبط دوربین و صفحه‌نمایش، امکان رفتن به سؤال بعد وجود ندارد.");
      return;
    }
    if (!window.confirm("پس از رفتن به سؤال بعد، امکان بازگشت نیست.")) return;
    loadRequestSequence.current += 1;
    skipInFlight.current = true;
    setSaving(true);
    setError("");
    try {
      const updated = await api.nextQuestion(attemptId);
      markQuestionProgress();
      setState(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "رفتن به سؤال بعد انجام نشد.");
      await load();
    } finally {
      skipInFlight.current = false;
      setSaving(false);
    }
  }

  async function skipCurrent() {
    if (
      submitting ||
      saving ||
      skipInFlight.current ||
      !state?.current_question ||
      state.attempt.status !== "IN_PROGRESS" ||
      state.attempt.paused_at ||
      !online
    ) return;
    if (!recorder.state.cameraActive || !recorder.state.screenActive) {
      setError("تا زمان فعال‌شدن هر دو ضبط دوربین و صفحه‌نمایش، امکان عبور از سؤال وجود ندارد.");
      return;
    }
    if (!window.confirm("این سؤال بدون پاسخ ثبت می‌شود. می‌توانید به سؤال بعدی بروید. ادامه می‌دهید؟")) return;
    loadRequestSequence.current += 1;
    skipInFlight.current = true;
    setSaving(true);
    setError("");
    try {
      const updated = await api.skipCurrentQuestion(attemptId);
      markQuestionProgress();
      setState(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "عبور از سؤال انجام نشد.");
      await load();
    } finally {
      skipInFlight.current = false;
      setSaving(false);
    }
  }

  async function submit() {
    if (submitting || !state || state.attempt.status !== "IN_PROGRESS") return;
    const unanswered = Math.max(0, state.total_questions - state.answers.length);
    const confirmation = unanswered > 0
      ? `تعداد ${unanswered} سؤال بی‌پاسخ باقی می‌ماند و برای آن‌ها صفر ثبت می‌شود. آیا از ثبت نهایی آزمون مطمئن هستید؟`
      : "آیا از ثبت نهایی آزمون مطمئن هستید؟ بعد از ثبت امکان ادامه آزمون وجود ندارد.";
    if (!window.confirm(confirmation)) return;
    loadRequestSequence.current += 1;
    setSubmitting(true);
    setError("");
    try {
      await recorder.stopAndCompleteAll();
      const result = await api.submitAttempt(attemptId);
      sessionStorage.removeItem("okala_attempt_id");
      setState((old) => old ? { ...old, attempt: { ...old.attempt, status: result.status, finished_at: result.finished_at } } : old);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "ثبت نهایی آزمون انجام نشد.");
      void load();
    } finally {
      setSubmitting(false);
    }
  }

  const current = state?.current_question;
  const answered = state?.answers.length ?? 0;
  const totalQuestions = state?.total_questions ?? 0;
  const progressedQuestions = current ? current.position : totalQuestions;

  if (loading) return <div className="candidate-exam-page"><div className="container card">در حال بارگذاری آزمون...</div></div>;
  if (sessionLost) return (
    <div className="candidate-exam-page"><div className="candidate-exam-shell"><header className="candidate-exam-topbar"><BrandLogo compact /></header><div className="candidate-exam-panel"><div className="error">{error}</div></div></div></div>
  );

  if (!state) return (
    <div className="candidate-exam-page">
      <div className="candidate-exam-shell">
        <header className="candidate-exam-topbar"><BrandLogo compact /></header>
        <div className="candidate-exam-panel"><div className="error">{error || "آزمون در دسترس نیست."}</div><button className="btn secondary" disabled={!online} onClick={() => { setLoading(true); setError(""); void load(); }}>تلاش دوباره برای دریافت وضعیت آزمون</button></div>
      </div>
    </div>
  );

  if (state.attempt.status !== "IN_PROGRESS") {
    const completion = getCompletionCopy(state.attempt.status);
    return (
      <div className="candidate-exam-page">
        <div className="candidate-exam-shell">
          <header className="candidate-exam-topbar"><BrandLogo compact /><span className="pill">درگاه داوطلب</span></header>
          <div className="candidate-exam-panel candidate-completion-panel">
            <div className={`candidate-completion-mark ${completion.tone}`} aria-hidden="true">
              {completion.tone === "success" ? "✓" : completion.tone === "warning" ? "!" : "i"}
            </div>
            <div className="candidate-completion-copy">
              <h1 className="title">{completion.title}</h1>
              <p className="subtitle">{completion.message}</p>
            </div>
            <div className={`candidate-completion-status ${completion.tone}`}>
              وضعیت: {state.attempt.status === "SUBMITTED" ? "ارسال‌شده" :
                state.attempt.status === "TIMED_OUT" ? "پایان مهلت" :
                state.attempt.status === "INTERRUPTED" ? "متوقف‌شده" :
                state.attempt.status === "CANCELLED" ? "لغوشده" : "غیرفعال"}
            </div>
            <div className="candidate-completion-summary">
              <div><span>تعداد سؤال‌ها</span><strong>{state.total_questions.toLocaleString("fa-IR")}</strong></div>
              <div><span>پاسخ‌های ثبت‌شده</span><strong>{state.answers.length.toLocaleString("fa-IR")}</strong></div>
              <div><span>بی‌پاسخ</span><strong>{Math.max(0, state.total_questions - state.answers.length).toLocaleString("fa-IR")}</strong></div>
            </div>
            <p className="candidate-completion-footnote">نتیجه ارزیابی از طریق برگزارکننده آزمون پیگیری می‌شود. این صفحه را می‌توانید ببندید.</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="candidate-exam-page">
      <div className="candidate-exam-shell">
        <header className="candidate-exam-topbar"><BrandLogo compact /><span className="pill">محیط آزمون داوطلب</span></header>
        <div className="candidate-exam-panel">
          <div className="candidate-exam-statusbar">
            <div>
              <h1 className="title" style={{ fontSize: 22 }}>آزمون آنلاین</h1>
              <div className="status-row">
                <span className={`pill ${recorder.state.cameraActive ? "ok" : "bad"}`}>دوربین: {recorder.state.cameraActive ? "فعال" : "قطع"}</span>
                <span className={`pill ${recorder.state.screenActive ? "ok" : "bad"}`}>صفحه: {recorder.state.screenActive ? "فعال" : "قطع"}</span>
                <span className={`pill ${online ? "ok" : "bad"}`}>شبکه: {online ? "متصل" : "آفلاین"}</span>
              </div>
            </div>
            <div className={`timer ${secondsLeft <= 60 ? "urgent" : ""}`} role="timer" aria-label={`زمان باقی‌مانده ${formatTime(secondsLeft)}`}>{formatTime(secondsLeft)}</div>
          </div>

          {!recorder.state.cameraActive && !recorder.state.screenActive &&
            (!initialStreams || Boolean(recorder.error || error)) && state.attempt.status === "IN_PROGRESS" && (
            <div className="warning" style={{ marginBottom: 14 }}>
              <div>{recorder.error || "برای ادامه آزمون، به دلیل بارگذاری مجدد صفحه باید ضبط دوربین و صفحه‌نمایش دوباره فعال شود."}</div>
              <button className="btn primary" style={{ marginTop: 10 }} disabled={recorder.starting} onClick={() => void (async () => {
                await recorder.startFromUserGesture();
                await load();
              })()}>{recorder.starting ? "در حال فعال‌سازی..." : "فعال‌سازی ضبط و ادامه"}</button>
            </div>
          )}

          {(recorder.notice || state.attempt.paused_at) && (
            <div className="warning" style={{ marginBottom: 14 }}>
              <div>{recorder.notice || "ضبط آزمون متوقف شده است. تایمر و ثبت پاسخ‌های جدید تا فعال‌شدن هر دو ضبط متوقف می‌ماند."}</div>
              {state.attempt.paused_at && <div style={{ marginTop: 6 }}>مهلت بازیابی تقریبی: {formatTime(pauseSecondsLeft)}</div>}
              {state.attempt.paused_at && (
                <div className="actions" style={{ marginTop: 10 }}>
                  {!recorder.state.screenActive && <button className="btn secondary" disabled={recorder.resuming.SCREEN} onClick={() => void recorder.resume("SCREEN")}>{recorder.resuming.SCREEN ? "در حال بازگردانی..." : "بازگردانی صفحه‌نمایش"}</button>}
                  {!recorder.state.cameraActive && <button className="btn secondary" disabled={recorder.resuming.CAMERA} onClick={() => void recorder.resume("CAMERA")}>{recorder.resuming.CAMERA ? "در حال بازگردانی..." : "بازگردانی دوربین"}</button>}
                </div>
              )}
            </div>
          )}

          {!online && <div className="warning" role="alert" style={{ marginBottom: 14 }}>اتصال اینترنت قطع است. تا برقراری مجدد ارتباط، پاسخ‌ها ثبت نمی‌شوند.</div>}
          {recorder.error && <div className="error" style={{ marginBottom: 14 }}>{recorder.error}</div>}
          {error && <div className="error" style={{ marginBottom: 14 }}>{error}</div>}

          <div className="candidate-progress-wrap"><div className="candidate-progress-meta"><span>پیشرفت آزمون</span><strong>{current ? `${(current.position + 1).toLocaleString("fa-IR")} از ${totalQuestions.toLocaleString("fa-IR")}` : totalQuestions.toLocaleString("fa-IR")}</strong></div><div className="candidate-question-progress" role="progressbar" aria-label="پیشرفت آزمون" aria-valuemin={0} aria-valuemax={totalQuestions} aria-valuenow={Math.min(totalQuestions, progressedQuestions + (current ? 1 : 0))}><div style={{ width: `${Math.min(100, (progressedQuestions + (current ? 1 : 0)) / Math.max(1, totalQuestions) * 100)}%` }} /></div><div className="candidate-progress-meta"><span>پاسخ‌های ثبت‌شده</span><strong>{answered.toLocaleString("fa-IR")} از {totalQuestions.toLocaleString("fa-IR")}</strong></div></div>

          {current ? (
            <div style={{ marginTop: 22 }}>
              <div className="muted">سؤال {current.position + 1}</div>
              <p className="question">{current.question.text}</p>
              {current.question.image_url && (
                <img
                  src={getImageUrl(current.question.image_url) ?? ""}
                  alt="تصویر سؤال"
                  style={{
                    maxWidth: "100%",
                    maxHeight: 320,
                    objectFit: "contain",
                    marginTop: 14,
                    borderRadius: 12,
                  }}
                />
              )}
              <div className="candidate-options-list">
                {[...current.question.options].sort((a, b) => a.display_order - b.display_order).map((option, index) => (
                  <button
                    key={option.id}
                    className={`candidate-answer-option ${current.selected_option_id === option.id ? "selected" : ""}`}
                    disabled={saving || !online || Boolean(state.attempt.paused_at) || !recorder.state.cameraActive || !recorder.state.screenActive}
                    onClick={() => void choose(option.id)}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 12,
                      textAlign: "right",
                    }}
                  >
                    <span className="option-index">{index + 1}</span>

                    <span style={{ flex: 1 }}>
                      {option.text}

                      {option.image_url && (
                        <img
                          src={getImageUrl(option.image_url) ?? ""}
                          alt={`تصویر گزینه ${index + 1}`}
                          style={{
                            display: "block",
                            maxWidth: "100%",
                            maxHeight: 180,
                            objectFit: "contain",
                            marginTop: 10,
                            borderRadius: 8,
                          }}
                        />
                      )}
                    </span>
                  </button>
                ))}
              </div>
              <p className="muted" style={{ marginTop: 14 }}>با انتخاب گزینه، پاسخ همان لحظه در سرور ذخیره می‌شود. تا وقتی روی همین سؤال هستید می‌توانید گزینه را تغییر دهید؛ پس از رفتن به سؤال بعد، امکان بازگشت نیست.</p>
              <div className="actions" style={{ marginTop: 14 }}>
                <button className="btn secondary" disabled={saving || submitting || !online || Boolean(state.attempt.paused_at) || !recorder.state.cameraActive || !recorder.state.screenActive} onClick={() => void goNext()}>
                  {current.selected_option_id ? "سؤال بعدی" : "سؤال بعدی (بدون پاسخ)"}
                </button>
              </div>
            </div>
          ) : (
            <div className="success" style={{ marginTop: 22 }}>به آخرین سؤال رسیده‌اید.</div>
          )}
          <div className="actions" style={{ marginTop: 18 }}>
            <button className="btn primary" disabled={submitting || saving || !online} onClick={() => void submit()}>
              {submitting ? "در حال ثبت نهایی و تکمیل ضبط..." : "پایان آزمون"}
            </button>
            <span className="muted">سؤال‌های بی‌پاسخ: {Math.max(0, totalQuestions - answered).toLocaleString("fa-IR")}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
