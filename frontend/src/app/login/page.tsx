"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import { BrandLogo } from "@/components/brand-logo";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!username.trim() || !password) {
      setError("لطفاً نام کاربری و رمز عبور را وارد کنید.");
      return;
    }
    setLoading(true);
    try {
      await api.login(username.trim(), password);
      router.replace("/hr/exams/new");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.status === 401 ? "نام کاربری یا رمز عبور صحیح نیست." : err.message);
      } else {
        setError("ارتباط با سرور برقرار نشد. لطفاً دوباره تلاش کنید.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-page">
      <div className="card login-card stack">
        <div className="login-brand"><BrandLogo compact /></div>
        <div style={{ textAlign: "center" }}>
          <h1 className="title" style={{ fontSize: 25 }}>ورود به پنل منابع انسانی</h1>
          <p className="subtitle">برای مدیریت آزمون‌های استخدامی اُکالا وارد حساب کاربری خود شوید.</p>
        </div>
        <form onSubmit={handleSubmit} className="stack" style={{ gap: 16 }}>
          <div className="field">
            <label htmlFor="username">نام کاربری</label>
            <input id="username" type="text" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} disabled={loading} required />
          </div>
          <div className="field">
            <label htmlFor="password">رمز عبور</label>
            <input id="password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} disabled={loading} required />
          </div>
          {error && <div className="error" role="alert">{error}</div>}
          <button type="submit" className="btn primary" disabled={loading}>{loading ? "در حال ورود..." : "ورود به سامانه"}</button>
        </form>
        <div className="login-accent" />
        <p className="muted" style={{ fontSize: 12, textAlign: "center", margin: 0 }}>سامانه ارزیابی استخدامی اُکالا</p>
        <p className="muted" style={{ fontSize: 12, textAlign: "center", margin: 0 }}>
          <a href="/ops/login">ورود پشتیبان فنی / مدیر سامانه</a>
        </p>
      </div>
    </div>
  );
}
