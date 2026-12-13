export interface BrowserCheck {
  supported: boolean;
  reason?: string;
}

export function checkSupportedBrowser(): BrowserCheck {
  if (typeof window === "undefined" || typeof navigator === "undefined") {
    return { supported: false, reason: "این بررسی باید در مرورگر انجام شود." };
  }

  const ua = navigator.userAgent;
  const isWindows = /Windows NT/i.test(ua);
  const isEdge = /Edg\//i.test(ua);
  const isChrome = /Chrome\//i.test(ua) && !isEdge;
  const hasMedia = !!navigator.mediaDevices?.getUserMedia && !!navigator.mediaDevices?.getDisplayMedia;
  const hasRecorder = typeof MediaRecorder !== "undefined";
  const userAgentData = (navigator as Navigator & {
    userAgentData?: { brands?: Array<{ brand: string; version: string }> };
  }).userAgentData;
  const browserBrands = userAgentData?.brands ?? [];
  const hasNonStableChannel = browserBrands.some(({ brand }) =>
    /\b(beta|dev|canary|nightly|unstable)\b/i.test(brand)
  );
  const hasSupportedStableBrand = browserBrands.some(({ brand }) =>
    brand === "Google Chrome" || brand === "Microsoft Edge"
  );

  if (!isWindows) return { supported: false, reason: "نسخه MVP فقط Windows desktop را پشتیبانی می‌کند." };
  if (!isChrome && !isEdge) return { supported: false, reason: "لطفاً از نسخه پایدار Chrome یا Edge استفاده کنید." };
  if (hasNonStableChannel || (browserBrands.length > 0 && !hasSupportedStableBrand)) {
    return { supported: false, reason: "لطفاً فقط از نسخه پایدار Google Chrome یا Microsoft Edge استفاده کنید." };
  }
  if (!hasMedia || !hasRecorder) return { supported: false, reason: "مرورگر شما APIهای لازم برای ضبط را ندارد." };
  return { supported: true };
}

export function pickMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  const candidates = [
    "video/webm;codecs=vp9,opus",
    "video/webm;codecs=vp8,opus",
    "video/webm",
  ];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type));
}
