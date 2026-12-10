
"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { ExamCreate } from "@/types/hr";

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

    if (
      !Number.isInteger(durationMinutes) ||
      durationMinutes < 20 ||
      durationMinutes > 25
    ) {
      setError("مدت‌زمان آزمون باید عددی صحیح بین ۲۰ تا ۲۵ دقیقه باشد.");
      return;
    }

    if (!startDate || !endDate || !startTime || !endTime) {
      setError("تمام فیلدهای مربوط به زمان اعتبار لینک را تکمیل کنید.");
      return;
    }

    const start = new Date(`${startDate}T${startTime}`);
    const end = new Date(`${endDate}T${endTime}`);

    if (
      Number.isNaN(start.getTime()) ||
      Number.isNaN(end.getTime())
    ) {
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

      setError(
        err instanceof ApiError
          ? err.message
          : "ثبت آزمون با مشکل مواجه شد. لطفاً دوباره تلاش کنید."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page">
      <div className="container">
        <div className="card stack">
          <div>
            <h1 className="title">ایجاد آزمون جدید</h1>
            <p className="subtitle">
              اطلاعات اولیه آزمون استخدامی را وارد کنید.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="stack">
            <div className="field">
              <label htmlFor="title">عنوان آزمون</label>
              <input
                id="title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="مثلاً آزمون استخدامی کارشناس فروش"
                maxLength={255}
                required
                disabled={loading}
              />
            </div>

            <div className="field">
              <label htmlFor="duration">مدت‌زمان آزمون (دقیقه)</label>
              <input
                id="duration"
                type="number"
                min={20}
                max={25}
                step={1}
                value={duration}
                onChange={(e) => setDuration(e.target.value)}
                required
                disabled={loading}
              />
              <span className="muted" style={{ fontSize: 13 }}>
                طبق محدودیت فعلی سامانه، مدت آزمون باید بین ۲۰ تا ۲۵ دقیقه باشد.
              </span>
            </div>

            <div className="notice stack">
              <h3 style={{ margin: 0 }}>شروع اعتبار لینک آزمون</h3>

              <div className="field">
                <label htmlFor="startDate">تاریخ شروع</label>
                <input
                  id="startDate"
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  required
                  disabled={loading}
                />
              </div>

              <div className="field">
                <label htmlFor="startTime">ساعت شروع</label>
                <input
                  id="startTime"
                  type="time"
                  value={startTime}
                  onChange={(e) => setStartTime(e.target.value)}
                  required
                  disabled={loading}
                />
              </div>
            </div>

            <div className="notice stack">
              <h3 style={{ margin: 0 }}>پایان اعتبار لینک آزمون</h3>

              <div className="field">
                <label htmlFor="endDate">تاریخ پایان</label>
                <input
                  id="endDate"
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  required
                  disabled={loading}
                />
              </div>

              <div className="field">
                <label htmlFor="endTime">ساعت پایان</label>
                <input
                  id="endTime"
                  type="time"
                  value={endTime}
                  onChange={(e) => setEndTime(e.target.value)}
                  required
                  disabled={loading}
                />
              </div>
            </div>

            {error && (
              <div className="error" role="alert">
                {error}
              </div>
            )}

            <div className="actions">
              <button
                type="submit"
                className="btn primary"
                disabled={loading}
              >
                {loading ? "در حال ثبت آزمون..." : "ثبت آزمون"}
              </button>

              <button
                type="button"
                className="btn secondary"
                onClick={() => router.push("/hr")}
                disabled={loading}
              >
                انصراف
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
