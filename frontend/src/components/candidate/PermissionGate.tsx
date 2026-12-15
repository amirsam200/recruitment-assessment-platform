"use client";

import { useEffect, useState } from "react";
import { checkSupportedBrowser } from "@/lib/browser";

type PermissionStatus = "checking" | "ready" | "requesting" | "error";

function permissionErrorMessage(error: unknown): string {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError" || error.name === "SecurityError") {
      return "دسترسی دوربین یا اشتراک‌گذاری صفحه رد شد. مجوزهای مرورگر را بررسی کنید و دوباره تلاش کنید.";
    }
    if (error.name === "NotFoundError") {
      return "دوربین سازگار پیدا نشد. اتصال دوربین را بررسی کنید.";
    }
    if (error.name === "NotReadableError" || error.name === "AbortError") {
      return "دوربین یا صفحه‌نمایش در دسترس نیست یا برنامه دیگری از آن استفاده می‌کند. پس از رفع مشکل دوباره تلاش کنید.";
    }
  }
  return "آماده‌سازی دوربین یا اشتراک‌گذاری صفحه انجام نشد. مجوزها و اتصال دستگاه را بررسی کنید.";
}

export function PermissionGate({
  onReady,
}: {
  onReady: (streams: { camera: MediaStream; screen: MediaStream }) => void | Promise<void>;
}) {
  const [status, setStatus] = useState<PermissionStatus>("checking");
  const [message, setMessage] = useState("در حال بررسی مرورگر...");
  const [cameraReady, setCameraReady] = useState(false);

  useEffect(() => {
    const result = checkSupportedBrowser();
    if (!result.supported) {
      setStatus("error");
      setMessage(result.reason ?? "مرورگر پشتیبانی نمی‌شود.");
    } else {
      setStatus("ready");
      setMessage("مرورگر شما با پیش‌نیازهای فنی آزمون سازگار است.");
    }
  }, []);

  async function requestPermissions() {
    if (status === "requesting") return;
    let camera: MediaStream | null = null;
    let screen: MediaStream | null = null;
    setStatus("requesting");
    setCameraReady(false);
    setMessage("در حال درخواست دسترسی دوربین...");
    try {
      camera = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      setCameraReady(true);
      setMessage("دوربین آماده است. اکنون پنجره انتخاب صفحه‌نمایش را تأیید کنید.");
      screen = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      setMessage("دسترسی‌ها تأیید شد. در حال ثبت شروع آزمون...");
      await onReady({ camera, screen });
      // Keep the button disabled until the start request has settled. If the
      // parent reports a start failure, the preflight page remains retryable.
      setStatus("ready");
      setMessage("در صورت نمایش خطای شروع، می‌توانید دوباره تلاش کنید.");
      setCameraReady(false);
    } catch (error) {
      camera?.getTracks().forEach((track) => track.stop());
      screen?.getTracks().forEach((track) => track.stop());
      setCameraReady(false);
      setStatus("error");
      setMessage(permissionErrorMessage(error));
    }
  }

  return (
    <div className="stack">
      <div className={status === "error" ? "error" : status === "requesting" ? "warning" : "success"} role="status" aria-live="polite">
        {message}
      </div>
      <div className="notice">
        <strong>پیش‌نیازهای شروع:</strong>
        <ul>
          <li>Windows desktop با نسخه پایدار Chrome یا Edge</li>
          <li>دسترسی فعال دوربین</li>
          <li>انتخاب و تأیید اشتراک‌گذاری صفحه‌نمایش</li>
          <li>اتصال اینترنت پایدار</li>
          <li>میکروفون درخواست یا ضبط نمی‌شود.</li>
        </ul>
      </div>
      <div className="candidate-permission-checklist" aria-label="وضعیت بررسی دسترسی‌ها">
        <div className={cameraReady ? "ready" : ""}><span aria-hidden="true">{cameraReady ? "✓" : "1"}</span> دوربین</div>
        <div className={status === "requesting" && cameraReady ? "active" : ""}><span aria-hidden="true">{status === "requesting" && cameraReady ? "…" : "2"}</span> اشتراک‌گذاری صفحه</div>
      </div>
      <div className="actions">
        <button className="btn primary" disabled={status === "checking" || status === "requesting"} onClick={() => void requestPermissions()}>
          {status === "requesting" ? "در حال بررسی دسترسی‌ها..." : status === "error" ? "تلاش دوباره برای بررسی دسترسی‌ها" : "بررسی دسترسی و شروع آزمون"}
        </button>
      </div>
    </div>
  );
}
