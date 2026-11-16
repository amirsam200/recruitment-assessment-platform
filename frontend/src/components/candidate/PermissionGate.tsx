"use client";

import { useEffect, useState } from "react";
import { checkSupportedBrowser } from "@/lib/browser";

export function PermissionGate({
  onReady,
}: {
  onReady: (streams: { camera: MediaStream; screen: MediaStream }) => void;
}) {
  const [status, setStatus] = useState<"checking" | "ready" | "error">("checking");
  const [message, setMessage] = useState("در حال بررسی مرورگر...");

  useEffect(() => {
    const result = checkSupportedBrowser();
    if (!result.supported) {
      setStatus("error");
      setMessage(result.reason ?? "مرورگر پشتیبانی نمی‌شود.");
    } else {
      setStatus("ready");
      setMessage("مرورگر شما برای MVP مناسب است.");
    }
  }, []);

  async function requestPermissions() {
    try {
      setMessage("درخواست دسترسی دوربین و صفحه‌نمایش...");
      const camera = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      try {
        const screen = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
        onReady({ camera, screen });
      } catch (error) {
        camera.getTracks().forEach((track) => track.stop());
        throw error;
      }
    } catch {
      setStatus("error");
      setMessage("دسترسی به دوربین یا صفحه‌نمایش داده نشد. مجوزها را فعال کنید و دوباره تلاش کنید.");
    }
  }

  return (
    <div className="stack">
      <div className={status === "error" ? "error" : "success"}>{message}</div>
      <div className="notice">
        <strong>پیش‌نیازهای شروع:</strong>
        <ul>
          <li>Windows desktop با Chrome یا Edge پایدار</li>
          <li>دسترسی به دوربین</li>
          <li>اشتراک‌گذاری صفحه</li>
          <li>پایدار بودن اتصال اینترنت در حد امکان</li>
        </ul>
      </div>
      <div className="actions">
        <button className="btn primary" disabled={status !== "ready"} onClick={requestPermissions}>
          بررسی دسترسی و شروع آزمون
        </button>
      </div>
    </div>
  );
}
