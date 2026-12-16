"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api-client";
import { PermissionGate } from "@/components/candidate/PermissionGate";
import { CandidateExam } from "@/components/candidate/CandidateExam";
import { BrandLogo } from "@/components/brand-logo";
import { checkSupportedBrowser } from "@/lib/browser";
import type { CandidateLinkPublicOut } from "@/types/api";

// Bump together with backend CONSENT_VERSION whenever the consent text changes.
const CONSENT_VERSION = process.env.NEXT_PUBLIC_CONSENT_VERSION ?? "v3";
// FR-15: disclose the 90-day policy without promising deletion before the deployment timer is enabled and monitored.
const PRD_CONSENT_TEXT = "این آزمون برای ارزیابی جذب کارآموز است. پس از شروع، تصویر دوربین و محتوای صفحه‌نمایش شما ضبط می‌شود. میکروفون ضبط نمی‌شود. ضبط فقط برای بازبینی منابع انسانی سازمان است و به‌معنی اعلام تقلب نیست. سیاست نگهداری سامانه، حذف داده‌های مرتبط با داوطلب را ۹۰ روز پس از پایان بازه دعوت پیش‌بینی می‌کند. اجرای حذف خودکار به فعال‌سازی و پایش زمان‌بند نگهداشت در محیط سازمان وابسته است؛ تا پیش از تأیید این فرایند، حذف در موعد مقرر تضمین‌شده نیست. با ادامه، این ضبط را می‌پذیرید.";

type Step = "identity" | "consent" | "preflight";

export default function CandidateLinkPage({ params }: { params: Promise<{ token: string }> }) {
  const [token, setToken] = useState("");
  const [info, setInfo] = useState<CandidateLinkPublicOut | null>(null);
  const [step, setStep] = useState<Step>("identity");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [browserUnsupported, setBrowserUnsupported] = useState(false);
  const [startedAttemptId, setStartedAttemptId] = useState<string | null>(null);
  const [streams, setStreams] = useState<{ camera: MediaStream; screen: MediaStream } | null>(null);

  useEffect(() => {
    params.then(({ token: routeToken }) => {
      setToken(routeToken);
      // FR-14: reject unsupported browsers before asking for identity or
      // retrieving candidate/exam details from the invitation link.
      const browserCheck = checkSupportedBrowser();
      if (!browserCheck.supported) {
        setBrowserUnsupported(true);
        setError(browserCheck.reason ?? "مرورگر شما پشتیبانی نمی‌شود.");
        setLoading(false);
        return;
      }
      api.inspectLink(routeToken)
        .then(async (result) => {
          setInfo(result);
          if (!result.valid) {
            setError("این لینک آزمون معتبر یا فعال نیست.");
            return;
          }
          const savedAttemptId = sessionStorage.getItem("okala_attempt_id");
          if (savedAttemptId) {
            try {
              const existing = await api.getAttempt(savedAttemptId);
              if (existing.attempt.status === "IN_PROGRESS") {
                setStartedAttemptId(savedAttemptId);
                // A changed consent version requires the candidate to review
                // the updated local camera-analysis disclosure before resuming.
                setStep(existing.attempt.consent_version === CONSENT_VERSION ? "preflight" : "consent");
              } else {
                sessionStorage.removeItem("okala_attempt_id");
              }
            } catch {
              sessionStorage.removeItem("okala_attempt_id");
            }
          }
        })
        .catch((err) => setError(err instanceof Error ? err.message : "خطا در بررسی لینک."))
        .finally(() => setLoading(false));
    });
  }, [params]);

  async function verify() {
    setError("");
    setWorking(true);
    try {
      await api.verifyIdentity(token, {
        email: email.trim() || undefined,
        phone: phone.trim() || undefined,
      });
      setStep("consent");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "احراز هویت انجام نشد.");
    } finally {
      setWorking(false);
    }
  }

  async function acceptConsent() {
    setError("");
    setWorking(true);
    try {
      await api.consent(token, true, CONSENT_VERSION);
      setStep("preflight");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "ثبت رضایت انجام نشد.");
    } finally {
      setWorking(false);
    }
  }

  async function startWithStreams(streams: { camera: MediaStream; screen: MediaStream }) {
    setError("");
    setWorking(true);
    try {
      const attempt = await api.startAttempt(token, {
        browser_supported: true,
        camera_granted: streams.camera.getVideoTracks().length > 0,
        screen_granted: streams.screen.getVideoTracks().length > 0,
      });
      sessionStorage.setItem("okala_attempt_id", attempt.id);
      setStreams(streams);
      setStartedAttemptId(attempt.id);
    } catch (err) {
      streams.camera.getTracks().forEach((track) => track.stop());
      streams.screen.getTracks().forEach((track) => track.stop());
      setError(err instanceof ApiError ? err.message : "شروع آزمون ناموفق بود.");
    } finally {
      setWorking(false);
    }
  }

  if (startedAttemptId && streams) {
    return <CandidateExam attemptId={startedAttemptId} initialStreams={streams} />;
  }

  if (loading) {
    return <div className="candidate-entry-page"><div className="container card">در حال بررسی لینک...</div></div>;
  }

  return (
    <div className="candidate-entry-page">
      <div className="candidate-entry-shell">
        <header className="candidate-entry-topbar"><BrandLogo /><span className="candidate-portal-label">درگاه امن داوطلب</span></header>
        <section className="candidate-entry-card">
        <div>
          <h1 className="candidate-entry-title">آزمون استخدامی</h1>
          <p className="candidate-entry-subtitle">سامانه ارزیابی آنلاین اُکالا</p>
        </div>

        {info?.valid && (
          <div className="candidate-exam-summary">
            <div><strong>آزمون:</strong> {info.exam_title}</div>
            <div><strong>داوطلب:</strong> {info.candidate_name}</div>
          </div>
        )}

        {error && <div className="error">{error}</div>}

        {browserUnsupported && (
          <div className="stack">
            <h2>مرورگر پشتیبانی نمی‌شود</h2>
            <p className="subtitle">برای ادامه، از نسخه پایدار Google Chrome یا Microsoft Edge روی Windows دسکتاپ استفاده کنید. در این مرحله هیچ اطلاعات هویتی درخواست نمی‌شود.</p>
          </div>
        )}

        {!browserUnsupported && info?.valid && step === "identity" && (
          <div className="stack">
            <h2>۱. احراز هویت</h2>
            <p className="subtitle">اطلاعات تماس ثبت‌شده در دعوت‌نامه را وارد کنید. اگر ایمیل و شماره تلفن هر دو ثبت شده‌اند، هر دو باید دقیقاً مطابق باشند.</p>
            <div className="candidate-entry-field">
              <label htmlFor="email">ایمیل</label>
              <input id="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@example.com" />
            </div>
            <div className="candidate-entry-field">
              <label htmlFor="phone">شماره موبایل</label>
              <input id="phone" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="09xxxxxxxxx" />
            </div>
            <button className="btn primary candidate-entry-primary" disabled={working || (!email.trim() && !phone.trim())} onClick={verify}>
              {working ? "در حال بررسی..." : "تأیید هویت"}
            </button>
          </div>
        )}

        {!browserUnsupported && info?.valid && step === "consent" && (
          <div className="stack">
            <h2>۲. رضایت و اطلاع‌رسانی</h2>
            <p className="candidate-consent-text">{PRD_CONSENT_TEXT}</p>
            <div className="candidate-exam-summary">
              <strong>قبل از شروع آزمون:</strong>
              <ul>
                <li>دوربین و صفحه‌نمایش شما برای مدت آزمون ضبط می‌شود.</li>
                <li>تصویر دوربین در مرورگر شما فقط برای تشخیص محلی حضور یا نبود انسان در کادر تحلیل می‌شود.</li>
                <li>فریم‌های موقتی تحلیل، جدا از ویدئوی ضبط‌شده، به سرور ارسال یا ذخیره نمی‌شوند؛ فقط رخداد، زمان و چند شاخص فنی غیرتصویری محدود ثبت می‌شود.</li>
                <li>این قابلیت هویت فرد را تشخیص نمی‌دهد و عدم تشخیص انسان یا احتمال پوشیدگی تصویر به‌تنهایی اثبات تخلف نیست.</li>
                <li>میکروفون شما درخواست نمی‌شود و صدای محیط ضبط نمی‌شود.</li>
                <li>رویدادهای قابل تشخیص توسط مرورگر، مانند خروج از تب، ثبت می‌شوند.</li>
                <li>رویدادها صرفاً سیگنال بررسی هستند و به‌تنهایی اثبات تقلب محسوب نمی‌شوند.</li>
                <li>در صورت قطع ضبط، سیستم تا ۱۲۰ ثانیه فرصت بازگشت در نظر می‌گیرد.</li>
                <li>پس از رفتن به سؤال بعد، بازگشت به سؤال قبلی ممکن نیست.</li>
              </ul>
            </div>
            <label className="field" style={{ gridTemplateColumns: "auto 1fr", alignItems: "start" }}>
              <input type="checkbox" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />
              <span>موارد بالا را خواندم و با ضبط دوربین و صفحه‌نمایش و تحلیل محلی حضور انسان در تصویر موافقم.</span>
            </label>
            <button className="btn primary candidate-entry-primary" disabled={working || !accepted} onClick={acceptConsent}>
              ادامه
            </button>
          </div>
        )}

        {!browserUnsupported && info?.valid && step === "preflight" && (
          <div className="stack">
            <h2>۳. بررسی نهایی و شروع</h2>
            <p className="subtitle">با کلیک روی دکمه، مرورگر درخواست دسترسی دوربین و اشتراک‌گذاری صفحه را نمایش می‌دهد.</p>
            <PermissionGate onReady={startWithStreams} />
            {working && <div className="warning">در حال آماده‌سازی آزمون...</div>}
          </div>
        )}
        </section>
      </div>
    </div>
  );
}
