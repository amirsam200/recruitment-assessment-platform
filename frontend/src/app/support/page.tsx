"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { OperationsAdmin, SupportEvent, SupportHealth } from "@/types/ops";

function statusLabel(value: string) {
  const labels: Record<string, string> = {
    healthy: "سالم",
    unavailable: "در دسترس نیست",
    configured: "پیکربندی شده",
    incomplete: "پیکربندی ناقص",
    unsupported: "پشتیبانی نمی‌شود",
    available: "در دسترس",
    not_verified: "بررسی زنده نشده",
    degraded: "دارای اختلال",
    local: "ذخیره‌سازی محلی",
    s3: "ذخیره‌سازی سازگار با S3",
  };
  return labels[value] || value;
}

function statusClass(value: string) {
  return value === "healthy" || value === "available" || value === "configured"
    ? "badge candidate-bank-active"
    : "badge candidate-bank-inactive";
}

export default function TechnicalSupportPage() {
  const router = useRouter();
  const [user, setUser] = useState<OperationsAdmin | null>(null);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [themeReady, setThemeReady] = useState(false);

  useEffect(() => {
    const saved = window.localStorage.getItem("okala-hr-theme");
    const initial = saved === "dark" ? "dark" : "light";
    setTheme(initial);
    document.documentElement.dataset.theme = initial;
    setThemeReady(true);
  }, []);

  useEffect(() => {
    if (!themeReady) return;
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem("okala-hr-theme", theme);
  }, [theme, themeReady]);
  const [health, setHealth] = useState<SupportHealth | null>(null);
  const [events, setEvents] = useState<SupportEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setRefreshing(true);
    setError("");
    try {
      const [healthResult, eventResult] = await Promise.all([
        api.getSupportHealth(),
        api.getSupportEvents(100),
      ]);
      setHealth(healthResult);
      setEvents(eventResult);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت فنی ناموفق بود.");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const current = await api.getOperationsAdmin();
        if (!active) return;
        if (current.role !== "TECH_SUPPORT") {
          router.replace("/ops");
          return;
        }
        setUser(current);
        await refresh();
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          router.replace("/ops/login");
          return;
        }
        if (active) setError(err instanceof Error ? err.message : "بررسی نشست پشتیبان ناموفق بود.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    return () => { active = false; };
  }, [router, refresh]);

  async function logout() {
    await api.operationsLogout();
    router.replace("/ops/login");
  }

  if (loading) {
    return <main className="page"><div className="container"><div className="card">در حال بررسی نشست پشتیبان فنی...</div></div></main>;
  }

  return (
    <main className="page">
      <div className="container stack" style={{ maxWidth: 1080 }}>
        <header className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
          <div>
            <p className="muted" style={{ margin: 0 }}>پنل پشتیبان فنی اُکالا</p>
            <h1 className="title" style={{ margin: "6px 0" }}>سلامت سرویس و رخدادهای عملیاتی</h1>
            <p className="subtitle" style={{ margin: 0 }}>کاربر: {user?.name}</p>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn secondary" onClick={() => void refresh()} disabled={refreshing}>{refreshing ? "در حال به‌روزرسانی..." : "به‌روزرسانی"}</button>
            <button type="button" className="btn secondary hr-theme-toggle" onClick={() => setTheme(current => current === "light" ? "dark" : "light")} aria-label={theme === "light" ? "فعال‌سازی حالت تاریک" : "فعال‌سازی حالت روشن"} aria-pressed={theme === "dark"}><span aria-hidden="true">{theme === "light" ? "☾" : "☀"}</span><span>{theme === "light" ? "حالت تاریک" : "حالت روشن"}</span></button><button className="btn secondary" onClick={logout}>خروج</button>
          </div>
        </header>

        <div className="card" role="note" style={{ lineHeight: 1.9 }}>
          دسترسی این پنل عمداً محدود است. پشتیبان فنی به متن سؤال، گزینه‌ها، کلید پاسخ، پاسخ داوطلب، ویدئوها، اطلاعات تماس و فایل Excel دسترسی ندارد.
        </div>

        {error && <div className="error" role="alert">{error}</div>}

        <section className="card stack">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
            <h2 className="title" style={{ margin: 0 }}>وضعیت اجزای سامانه</h2>
            {health && <span className="muted" style={{ fontSize: 12 }}>آخرین بررسی: {new Date(health.checked_at).toLocaleString("fa-IR")}</span>}
          </div>
          {health ? (
            <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: 12 }}>
              <div className="card stack"><span className="muted">برنامه</span><strong className={statusClass(health.application)}>{statusLabel(health.application)}</strong></div>
              <div className="card stack"><span className="muted">پایگاه داده</span><strong className={statusClass(health.database)}>{statusLabel(health.database)}</strong></div>
              <div className="card stack"><span className="muted">نوع ذخیره‌سازی</span><strong>{statusLabel(health.storage_backend)}</strong></div>
              <div className="card stack"><span className="muted">پیکربندی ذخیره‌سازی</span><strong className={statusClass(health.storage_configuration)}>{statusLabel(health.storage_configuration)}</strong></div>
              <div className="card stack"><span className="muted">دسترسی ذخیره‌سازی</span><strong className={statusClass(health.storage_access)}>{statusLabel(health.storage_access)}</strong></div>
            </div>
          ) : <p className="muted">وضعیت فنی هنوز دریافت نشده است.</p>}
          <p className="muted" style={{ margin: 0, fontSize: 12, lineHeight: 1.8 }}>
            برای ذخیره‌سازی S3، این نسخه وجود تنظیمات را نشان می‌دهد و اتصال زنده به سرویس یا سلامت Bucket را ادعا نمی‌کند.
          </p>
        </section>

        <section className="card stack">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
            <h2 className="title" style={{ margin: 0 }}>آخرین خطاهای عملیاتی</h2>
            <span className="muted" style={{ fontSize: 12 }}>{events.length} رخداد</span>
          </div>
          <p className="muted" style={{ margin: 0, fontSize: 12, lineHeight: 1.8 }}>
            فقط شناسه خطا، زمان، مسیر API، روش درخواست و نوع استثنا نمایش داده می‌شود. رخدادها مربوط به بافر محدود همین نمونه در حال اجرا هستند و جایگزین سامانه متمرکز ثبت و نگهداری لاگ نیستند.
          </p>
          <div style={{ overflowX: "auto" }}>
            <table>
              <thead><tr><th>شناسه خطا</th><th>زمان</th><th>مسیر</th><th>روش</th><th>نوع خطا</th></tr></thead>
              <tbody>
                {events.map(event => <tr key={event.error_id}>
                  <td><code>{event.error_id || "بدون شناسه"}</code></td>
                  <td>{new Date(event.occurred_at).toLocaleString("fa-IR")}</td>
                  <td dir="ltr">{event.route}</td>
                  <td dir="ltr">{event.method}</td>
                  <td dir="ltr">{event.exception_type}</td>
                </tr>)}
                {events.length === 0 && <tr><td colSpan={5} className="muted">در بافر این نمونه خطای ثبت‌شده‌ای وجود ندارد.</td></tr>}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </main>
  );
}
