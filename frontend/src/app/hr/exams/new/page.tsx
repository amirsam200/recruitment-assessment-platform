"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { ExamCreate } from "@/types/hr";
import { BrandLogo } from "@/components/brand-logo";
import { JalaliDatePicker } from "@/components/jalali-date-picker";

export default function NewExamPage() {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [duration, setDuration] = useState("25");
  const [startDate, setStartDate] = useState("");
  const [startTime, setStartTime] = useState("09:00");
  const [endDate, setEndDate] = useState("");
  const [endTime, setEndTime] = useState("17:00");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!title.trim()) {
      setError("عنوان آزمون را وارد کنید.");
      return;
    }
    const durationMinutes = Number(duration);
    if (!Number.isInteger(durationMinutes) || durationMinutes < 20 || durationMinutes > 25) {
      setError("مدت‌زمان آزمون باید عددی صحیح بین ۲۰ تا ۲۵ دقیقه باشد.");
      return;
    }
    if (!startDate || !endDate || !startTime || !endTime) {
      setError("تمام فیلدهای مربوط به زمان اعتبار لینک را تکمیل کنید.");
      return;
    }
    const start = new Date(`${startDate}T${startTime}`);
    const end = new Date(`${endDate}T${endTime}`);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) {
      setError("تاریخ یا ساعت واردشده معتبر نیست.");
      return;
    }
    if (end <= start) {
      setError("زمان پایان اعتبار لینک باید بعد از زمان شروع باشد.");
      return;
    }
    const payload: ExamCreate = {
      title: title.trim(),
      duration_minutes: durationMinutes,
      link_start_at: start.toISOString(),
      link_end_at: end.toISOString(),
    };
    setLoading(true);
    try {
      await api.createExam(payload);
      router.replace("/hr");
      router.refresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof ApiError ? err.message : "ثبت آزمون با مشکل مواجه شد. لطفاً دوباره تلاش کنید.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="page admin-form-page">
      <div className="container admin-form-container">
        <header className="admin-form-topbar">
          <BrandLogo />
          <button type="button" className="btn secondary" onClick={() => router.push("/hr")} disabled={loading}>
            بازگشت به داشبورد
          </button>
        </header>

        <section className="admin-form-hero">
          <div className="admin-form-hero-mark">＋</div>
          <div>
            <span className="eyebrow">مدیریت آزمون‌ها</span>
            <h1>ساخت آزمون جدید</h1>
            <p>اطلاعات پایه را ثبت کنید تا فضای آزمون برای طراحی سؤال‌ها آماده شود.</p>
          </div>
          <span className="admin-form-step">مرحله ۱ از ۲</span>
        </section>

        <form onSubmit={handleSubmit} className="card stack admin-form-card">
          <div className="admin-form-section-heading">
            <div>
              <span className="eyebrow">مشخصات اصلی</span>
              <h2>اطلاعات آزمون</h2>
              <p>عنوان و مدت‌زمانی را مشخص کنید که داوطلب برای پاسخ‌گویی در اختیار دارد.</p>
            </div>
            <span className="admin-form-section-icon">۱</span>
          </div>

          <div className="admin-form-fields">
            <div className="field admin-form-field admin-form-field-wide">
              <label htmlFor="title">عنوان آزمون <b>*</b></label>
              <input id="title" type="text" value={title} onChange={(e) => setTitle(e.target.value)}
                placeholder="مثلاً آزمون استخدامی کارشناس فروش" maxLength={255} required disabled={loading} />
              <span className="muted">یک عنوان روشن انتخاب کنید تا در فهرست آزمون‌ها به‌راحتی پیدا شود.</span>
            </div>
            <div className="field admin-form-field">
              <label htmlFor="duration">مدت‌زمان آزمون <b>*</b></label>
              <div className="admin-input-suffix">
                <input id="duration" type="number" min={20} max={25} step={1} value={duration}
                  onChange={(e) => setDuration(e.target.value)} required disabled={loading} />
                <span>دقیقه</span>
              </div>
              <span className="muted">محدوده مجاز فعلی: ۲۰ تا ۲۵ دقیقه</span>
            </div>
          </div>

          <div className="admin-form-divider" />

          <div className="admin-form-section-heading">
            <div>
              <span className="eyebrow">زمان‌بندی دسترسی</span>
              <h2>اعتبار لینک دعوت</h2>
              <p>بازه‌ای را تعیین کنید که داوطلب بتواند از لینک دعوت برای ورود به آزمون استفاده کند.</p>
            </div>
            <span className="admin-form-section-icon">۲</span>
          </div>

          <div className="admin-date-grid">
            <section className="admin-date-panel">
              <div className="admin-date-panel-heading">
                <span className="admin-date-icon start">↗</span>
                <div><strong>شروع اعتبار</strong><small>از این زمان لینک فعال می‌شود</small></div>
              </div>
              <div className="field admin-form-field">
                <label htmlFor="startDate">تاریخ شروع <b>*</b></label>
                <JalaliDatePicker id="startDate" value={startDate} onChange={setStartDate} disabled={loading} placeholder="انتخاب تاریخ شروع" />
              </div>
              <div className="field admin-form-field">
                <label htmlFor="startTime">ساعت شروع <b>*</b></label>
                <input id="startTime" type="time" value={startTime} onChange={(e) => setStartTime(e.target.value)} required disabled={loading} />
              </div>
            </section>
            <section className="admin-date-panel">
              <div className="admin-date-panel-heading">
                <span className="admin-date-icon end">↙</span>
                <div><strong>پایان اعتبار</strong><small>پس از این زمان لینک غیرفعال می‌شود</small></div>
              </div>
              <div className="field admin-form-field">
                <label htmlFor="endDate">تاریخ پایان <b>*</b></label>
                <JalaliDatePicker id="endDate" value={endDate} onChange={setEndDate} disabled={loading} placeholder="انتخاب تاریخ پایان" />
              </div>
              <div className="field admin-form-field">
                <label htmlFor="endTime">ساعت پایان <b>*</b></label>
                <input id="endTime" type="time" value={endTime} onChange={(e) => setEndTime(e.target.value)} required disabled={loading} />
              </div>
            </section>
          </div>

          <div className="admin-form-hint"><span>ⓘ</span> زمان پایان اعتبار باید بعد از زمان شروع باشد. زمان‌ها بر اساس منطقه زمانی مرورگر ثبت می‌شوند.</div>

          {error && <div className="error" role="alert">{error}</div>}

          <footer className="admin-form-footer">
            <button type="button" className="btn secondary" onClick={() => router.push("/hr")} disabled={loading}>انصراف</button>
            <button type="submit" className="btn primary admin-form-submit" disabled={loading}>
              {loading ? "در حال ثبت آزمون..." : "ثبت آزمون و ادامه"}
              <span aria-hidden="true">←</span>
            </button>
          </footer>
        </form>
      </div>
    </main>
  );
}
