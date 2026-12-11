"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, getImageUrl } from "@/lib/api-client";
import { useAttemptRecorder } from "@/components/candidate/useAttemptRecorder";
import { BrandLogo } from "@/components/brand-logo";
import type { AttemptStateOut } from "@/types/api";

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
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [online, setOnline] = useState(true);
  const wasInProgress = useRef(false);
  const recorder = useAttemptRecorder(attemptId, state?.attempt.status === "IN_PROGRESS", initialStreams);

  const load = useCallback(async () => {
    try {
      const result = await api.getAttempt(attemptId);
      setState(result);
      if (result.attempt.deadline_at) {
        setSecondsLeft(Math.max(0, Math.floor((new Date(result.attempt.deadline_at).getTime() - Date.now()) / 1000)));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "بازیابی آزمون انجام نشد.");
    } finally {
      setLoading(false);
    }
  }, [attemptId]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    const poll = window.setInterval(() => { void load(); }, 5000);
    return () => window.clearInterval(poll);
  }, [load]);

  useEffect(() => {
    const handleOnline = () => { setOnline(true); void api.createEvent(attemptId, "NETWORK_ONLINE"); };
    const handleOffline = () => { setOnline(false); void api.createEvent(attemptId, "NETWORK_OFFLINE"); };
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
    if (!state?.attempt.deadline_at || state.attempt.status !== "IN_PROGRESS") return;
    const timer = window.setInterval(() => {
      const remaining = Math.max(0, Math.floor((new Date(state.attempt.deadline_at!).getTime() - Date.now()) / 1000));
      setSecondsLeft(remaining);
      if (remaining === 0) void load();
    }, 1000);
    return () => window.clearInterval(timer);
  }, [state?.attempt.deadline_at, state?.attempt.status, load]);

  useEffect(() => {
    const onVisibility = () => { void api.createEvent(attemptId, document.hidden ? "TAB_HIDDEN" : "TAB_VISIBLE"); };
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, [attemptId]);

  async function choose(optionId: string) {
    if (!state?.current_question || saving || state.attempt.status !== "IN_PROGRESS") return;
    setError("");
    setSaving(true);
    try {
      await api.saveAnswer(attemptId, state.current_question.question.id, optionId);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "ذخیره پاسخ انجام نشد.");
      await load();
    } finally {
      setSaving(false);
    }
  }

  async function submit() {
    if (submitting || !state || state.attempt.status !== "IN_PROGRESS") return;
    if (!window.confirm("آیا از ثبت نهایی آزمون مطمئن هستید؟ بعد از ثبت امکان ادامه آزمون وجود ندارد.")) return;
    setSubmitting(true);
    setError("");
    try {
      await recorder.stopAndCompleteAll();
      const result = await api.submitAttempt(attemptId);
      sessionStorage.removeItem("okala_attempt_id");
      setState((old) => old ? { ...old, attempt: { ...old.attempt, status: result.status, finished_at: result.finished_at } } : old);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "ثبت نهایی آزمون انجام نشد.");
    } finally {
      setSubmitting(false);
    }
  }

  const current = state?.current_question;
  const answered = state?.answers.length ?? 0;
  const totalQuestions = Math.max(answered + (current ? 1 : 0), state?.attempt.current_question_index ?? 1);

  if (loading) return <div className="candidate-exam-page"><div className="container card">در حال بارگذاری آزمون...</div></div>;
  if (!state) return (
    <div className="candidate-exam-page">
      <div className="candidate-exam-shell">
        <header className="candidate-exam-topbar"><BrandLogo compact /></header>
        <div className="candidate-exam-panel"><div className="error">{error || "آزمون در دسترس نیست."}</div></div>
      </div>
    </div>
  );

  if (state.attempt.status !== "IN_PROGRESS") {
    return (
      <div className="candidate-exam-page">
        <div className="candidate-exam-shell">
          <header className="candidate-exam-topbar"><BrandLogo compact /></header>
          <div className="candidate-exam-panel">
            <h1 className="title">آزمون پایان یافت</h1>
            <div className="success">وضعیت نهایی: {state.attempt.status}</div>
            <p className="subtitle">پاسخ‌ها و نتیجه در سمت سرور ثبت شده‌اند. این صفحه قابل ادامه دادن نیست.</p>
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
            <div className="timer">{formatTime(secondsLeft)}</div>
          </div>

          {!recorder.state.cameraActive && !recorder.state.screenActive && !initialStreams && state.attempt.status === "IN_PROGRESS" && (
            <div className="warning" style={{ marginBottom: 14 }}>
              <div>برای ادامه آزمون، به دلیل بارگذاری مجدد صفحه باید ضبط دوربین و صفحه‌نمایش دوباره فعال شود.</div>
              <button className="btn primary" style={{ marginTop: 10 }} onClick={() => void recorder.startFromUserGesture()}>فعال‌سازی ضبط و ادامه</button>
            </div>
          )}

          {recorder.notice && (
            <div className="warning" style={{ marginBottom: 14 }}>
              <div>{recorder.notice}</div>
              <div className="actions" style={{ marginTop: 10 }}>
                {!recorder.state.screenActive && <button className="btn secondary" onClick={() => void recorder.resume("SCREEN")}>بازگردانی صفحه‌نمایش</button>}
                {!recorder.state.cameraActive && <button className="btn secondary" onClick={() => void recorder.resume("CAMERA")}>بازگردانی دوربین</button>}
              </div>
            </div>
          )}

          {recorder.error && <div className="error" style={{ marginBottom: 14 }}>{recorder.error}</div>}
          {error && <div className="error" style={{ marginBottom: 14 }}>{error}</div>}

          <div className="candidate-question-progress"><div style={{ width: `${Math.min(100, answered / Math.max(1, totalQuestions) * 100)}%` }} /></div>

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
                    disabled={saving}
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
              <p className="muted" style={{ marginTop: 14 }}>با انتخاب گزینه، پاسخ همان لحظه در سرور ذخیره می‌شود و به سؤال بعدی می‌روید.</p>
            </div>
          ) : (
            <div className="stack" style={{ marginTop: 22 }}>
              <div className="success">همه سؤال‌ها پاسخ داده شده‌اند.</div>
              <button className="btn primary" disabled={submitting} onClick={() => void submit()}>
                {submitting ? "در حال ثبت نهایی و تکمیل ضبط..." : "ثبت نهایی آزمون"}
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
