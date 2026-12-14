"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import { BrandLogo } from "@/components/brand-logo";

export default function OperationsLoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await api.operationsLogin(username.trim(), password);
      router.replace(result.user.role === "TECH_SUPPORT" ? "/support" : "/ops");
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401
        ? "نام کاربری یا رمز عبور صحیح نیست."
        : err instanceof Error ? err.message : "ورود به پنل عملیات ناموفق بود.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-page">
      <section className="card login-card stack">
        <div className="login-brand"><BrandLogo compact /></div>
        <div style={{ textAlign: "center" }}>
          <h1 className="title" style={{ fontSize: 25 }}>ورود به پنل عملیات</h1>
          <p className="subtitle">ورود یکپارچه مدیر عملیات و پشتیبان فنی</p>
        </div>
        <form onSubmit={submit} className="stack" style={{ gap: 16 }}>
          <div className="field">
            <label htmlFor="ops-username">نام کاربری</label>
            <input id="ops-username" autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required disabled={loading} />
          </div>
          <div className="field">
            <label htmlFor="ops-password">رمز عبور</label>
            <input id="ops-password" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required disabled={loading} />
          </div>
          {error && <div className="error" role="alert">{error}</div>}
          <button className="btn primary" type="submit" disabled={loading}>{loading ? "در حال ورود..." : "ورود به پنل عملیات"}</button>
        </form>
        <p className="muted" style={{ fontSize: 12, textAlign: "center", margin: 0 }}>این نشست از پنل منابع انسانی مستقل است.</p>
      </section>
    </main>
  );
}
