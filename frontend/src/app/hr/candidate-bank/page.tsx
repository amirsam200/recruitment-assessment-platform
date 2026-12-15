"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, api } from "@/lib/api-client";
import type { CandidateProfile, CandidateProfileCreate, Exam } from "@/types/hr";

const emptyForm: CandidateProfileCreate = { first_name: "", last_name: "", email: "", phone: "" };

export default function CandidateBankPage() {
  const router = useRouter();
  const [profiles, setProfiles] = useState<CandidateProfile[]>([]);
  const [exams, setExams] = useState<Exam[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [search, setSearch] = useState("");
  const [includeInactive, setIncludeInactive] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const pageSize = 50;
  const [form, setForm] = useState<CandidateProfileCreate>(emptyForm);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [selectedExamId, setSelectedExamId] = useState("");
  const [message, setMessage] = useState("");
  const [addedExamId, setAddedExamId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [duplicateMatches, setDuplicateMatches] = useState<CandidateProfile[]>([]);
  const [duplicateCheckKey, setDuplicateCheckKey] = useState("");
  const requestSequence = useRef(0);

  const loadData = useCallback(async (offset = 0, append = false) => {
    const requestId = ++requestSequence.current;
    setLoading(true);
    setError("");
    try {
      const [profileRows, examRows] = await Promise.all([
        api.getCandidateBank({ search: search.trim() || undefined, includeInactive, limit: pageSize, offset }),
        api.getExams(),
      ]);
      if (requestId !== requestSequence.current) return;
      setProfiles(current => append ? [...current, ...profileRows] : profileRows);
      setHasMore(profileRows.length === pageSize);
      setExams(examRows);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) { router.replace("/login"); return; }
      if (requestId === requestSequence.current) {
        setError(err instanceof ApiError ? err.message : "دریافت بانک داوطلبان ناموفق بود.");
      }
    } finally {
      if (requestId === requestSequence.current) setLoading(false);
    }
  }, [includeInactive, router, search]);

  useEffect(() => {
    const timer = window.setTimeout(() => { void loadData(); }, search.trim() ? 300 : 0);
    return () => window.clearTimeout(timer);
  }, [loadData, search]);

  function resetForm() {
    setForm(emptyForm);
    setEditingId(null);
    setDuplicateMatches([]);
    setDuplicateCheckKey("");
  }

  function editProfile(profile: CandidateProfile) {
    setEditingId(profile.id);
    setForm({ first_name: profile.first_name, last_name: profile.last_name, email: profile.email ?? "", phone: profile.phone ?? "" });
    setDuplicateMatches([]); setDuplicateCheckKey("");
    setMessage(""); setError("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function submitProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setError(""); setMessage(""); setAddedExamId(null);
    try {
      const payload = {
        first_name: form.first_name.trim(),
        last_name: form.last_name.trim(),
        email: form.email?.trim() || null,
        phone: form.phone?.trim() || null,
      };
      if (!payload.email && !payload.phone) { setError("ثبت حداقل یکی از راه‌های ارتباطی الزامی است."); return; }

      const checkKey = JSON.stringify({ ...payload, excludeProfileId: editingId });
      if (duplicateCheckKey !== checkKey) {
        const matches = await api.findPossibleDuplicateCandidateProfiles({
          email: payload.email,
          phone: payload.phone,
          excludeProfileId: editingId,
        });
        setDuplicateMatches(matches);
        if (matches.length > 0) {
          setDuplicateCheckKey(checkKey);
          return;
        }
      }

      if (editingId) {
        await api.updateCandidateProfile(editingId, payload);
        setMessage("اطلاعات پروفایل داوطلب به‌روزرسانی شد.");
      } else {
        await api.createCandidateProfile(payload);
        setMessage("داوطلب با موفقیت به بانک اضافه شد.");
      }
      resetForm(); await loadData();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) { router.replace("/login"); return; }
      setError(err instanceof ApiError ? err.message : "ذخیره اطلاعات داوطلب ناموفق بود.");
    } finally { setSaving(false); }
  }

  async function toggleActive(profile: CandidateProfile) {
    setSaving(true); setError(""); setMessage(""); setAddedExamId(null);
    try {
      await api.updateCandidateProfile(profile.id, { is_active: !profile.is_active });
      setMessage(profile.is_active ? "پروفایل غیرفعال شد." : "پروفایل دوباره فعال شد.");
      await loadData();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) { router.replace("/login"); return; }
      setError(err instanceof ApiError ? err.message : "تغییر وضعیت پروفایل ناموفق بود.");
    }
    finally { setSaving(false); }
  }

  async function addToExam(profile: CandidateProfile) {
    const targetExamId = selectedExamId;
    if (!targetExamId) { setError("ابتدا آزمون مقصد را انتخاب کنید."); return; }
    setSaving(true); setError(""); setMessage(""); setAddedExamId(null);
    try {
      await api.addCandidateProfileToExam(targetExamId, profile.id);
      setMessage(profile.first_name + " " + profile.last_name + " به آزمون اضافه شد.");
      setAddedExamId(targetExamId);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) { router.replace("/login"); return; }
      setError(err instanceof ApiError ? err.message : "افزودن داوطلب به آزمون ناموفق بود.");
    }
    finally { setSaving(false); }
  }

  const availableExams = exams.filter(exam => exam.status !== "CANCELLED");

  return (
    <main className="container stack candidate-bank-page">
      <section id="candidate-create" className="card stack">
        <div>
          <span className="eyebrow">مدیریت منابع انسانی</span>
          <h1 className="title">بانک داوطلبان</h1>
          <p className="subtitle">پروفایل هر فرد را یک‌بار ثبت کنید و در آزمون‌های مختلف سازمان به کار ببرید.</p>
        </div>
        {error && <div className="error" role="alert">{error}</div>}
        {duplicateMatches.length > 0 && (
          <div className="card stack" role="alert" style={{ borderColor: "var(--warning, #b7791f)" }}>
            <strong>احتمال ثبت پروفایل تکراری</strong>
            <p className="muted">در همین سازمان، پروفایلی با ایمیل یا شماره تلفن واردشده پیدا شد. ممکن است این اطلاعات متعلق به همان فرد یا فرد دیگری با راه ارتباطی مشترک باشد.</p>
            <ul>
              {duplicateMatches.map(item => (
                <li key={item.id}>{item.first_name} {item.last_name}{item.email ? " · " + item.email : ""}{item.phone ? " · " + item.phone : ""}{!item.is_active ? " · غیرفعال" : ""}</li>
              ))}
            </ul>
            <p className="muted">اگر فرد جدیدی است یا اطلاعات تماس مشترک است، می‌توانید با تأیید خود ثبت را ادامه دهید.</p>
          </div>
        )}
        {message && (
          <div className="stack" role="status" style={{ gap: 8 }}>
            <div className="badge candidate-bank-success">{message}</div>
            {addedExamId && (
              <div>
                <button className="btn secondary" type="button" onClick={() => router.push(`/hr/exams/${addedExamId}/candidates`)}>
                  رفتن به مدیریت داوطلبان و ساخت لینک دعوت
                </button>
              </div>
            )}
          </div>
        )}
        <form className="stack" onSubmit={submitProfile}>
          <div className="section-heading">
            <h2 className="title" style={{ fontSize: 18 }}>{editingId ? "ویرایش پروفایل" : "ثبت داوطلب جدید"}</h2>
            {editingId && <button className="btn secondary" type="button" onClick={resetForm} disabled={saving}>انصراف از ویرایش</button>}
          </div>
          <div className="grid candidate-bank-form-grid">
            <div className="field"><label htmlFor="candidate-first-name">نام</label><input id="candidate-first-name" disabled={saving} value={form.first_name} onChange={e => { setForm(current => ({ ...current, first_name: e.target.value })); setDuplicateMatches([]); setDuplicateCheckKey(""); }} maxLength={100} required /></div>
            <div className="field"><label htmlFor="candidate-last-name">نام خانوادگی</label><input id="candidate-last-name" disabled={saving} value={form.last_name} onChange={e => { setForm(current => ({ ...current, last_name: e.target.value })); setDuplicateMatches([]); setDuplicateCheckKey(""); }} maxLength={100} required /></div>
            <div className="field"><label htmlFor="candidate-email">ایمیل</label><input id="candidate-email" disabled={saving} type="email" value={form.email ?? ""} onChange={e => { setForm(current => ({ ...current, email: e.target.value })); setDuplicateMatches([]); setDuplicateCheckKey(""); }} maxLength={320} /></div>
            <div className="field"><label htmlFor="candidate-phone">شماره تلفن</label><input id="candidate-phone" disabled={saving} type="tel" value={form.phone ?? ""} onChange={e => { setForm(current => ({ ...current, phone: e.target.value })); setDuplicateMatches([]); setDuplicateCheckKey(""); }} maxLength={30} /></div>
          </div>
          <p className="muted">ثبت ایمیل یا شماره تلفن الزامی است. اطلاعات پروفایل در سطح سازمان نگهداری می‌شود.</p>
          <p className="muted">هنگام افزودن داوطلب به آزمون، اطلاعات فعلی پروفایل به‌عنوان نسخه مستقل در همان آزمون ثبت می‌شود. ویرایش بعدی پروفایل بانک، اطلاعات داوطلب در آزمون‌های قبلی را تغییر نمی‌دهد.</p>
          <div><button className="btn primary" type="submit" disabled={saving}>{saving ? "در حال بررسی و ذخیره..." : duplicateMatches.length > 0 ? "ثبت با وجود هشدار" : editingId ? "ذخیره تغییرات" : "افزودن به بانک داوطلبان"}</button></div>
        </form>
      </section>

      <section id="candidate-list" className="card stack">
        <div className="section-heading candidate-bank-toolbar">
          <div><h2 className="title" style={{ fontSize: 18 }}>فهرست داوطلبان</h2><p className="subtitle">نتایج جست‌وجو فقط شامل پروفایل‌های سازمان فعلی است.</p></div>
          <button className="btn secondary" onClick={() => void loadData()} disabled={loading}>به‌روزرسانی</button>
        </div>
        <div className="grid candidate-bank-filter-grid">
          <div className="field"><label htmlFor="candidate-search">جست‌وجو</label><input id="candidate-search" value={search} onChange={e => setSearch(e.target.value)} onKeyDown={e => { if (e.key === "Enter") void loadData(); }} placeholder="نام، نام خانوادگی، ایمیل یا تلفن" /></div>
          <label className="candidate-bank-check"><input type="checkbox" checked={includeInactive} onChange={e => setIncludeInactive(e.target.checked)} />نمایش پروفایل‌های غیرفعال</label>
        </div>
        <div className="field candidate-bank-exam-select">
          <label htmlFor="candidate-target-exam">آزمون مقصد برای افزودن داوطلب</label>
          <select id="candidate-target-exam" disabled={saving} value={selectedExamId} onChange={e => setSelectedExamId(e.target.value)}>
            <option value="">انتخاب آزمون</option>
            {availableExams.map(exam => <option key={exam.id} value={exam.id}>{exam.title} · {exam.status === "PUBLISHED" ? "منتشرشده" : "پیش‌نویس"}</option>)}
          </select>
        </div>
        {loading ? <p className="muted">در حال دریافت بانک داوطلبان...</p> : profiles.length === 0 ? (
          <div className="exam-empty-state"><span className="hr-empty-icon">◎</span><strong>داوطلبی پیدا نشد</strong><p className="muted">می‌توانید اولین پروفایل را از فرم بالا ثبت کنید.</p></div>
        ) : (
          <div className="candidate-bank-list">
            {profiles.map(profile => (
              <article key={profile.id} className="candidate-bank-row">
                <div className="candidate-bank-person"><strong>{profile.first_name} {profile.last_name}</strong><span>{profile.email || "بدون ایمیل"}</span><span>{profile.phone || "بدون شماره تلفن"}</span></div>
                <span className={profile.is_active && !profile.anonymized_at ? "badge candidate-bank-active" : "badge candidate-bank-inactive"}>{profile.anonymized_at ? "ناشناس‌سازی‌شده" : profile.is_active ? "فعال" : "غیرفعال"}</span>
                <div className="candidate-bank-actions">
                  <button className="btn secondary" onClick={() => editProfile(profile)} disabled={saving || !!profile.anonymized_at}>ویرایش</button>
                  <button className="btn secondary" onClick={() => void toggleActive(profile)} disabled={saving || !!profile.anonymized_at}>{profile.anonymized_at ? "غیرقابل‌بازیابی" : profile.is_active ? "غیرفعال‌سازی" : "فعال‌سازی"}</button>
                  <button className="btn primary" onClick={() => void addToExam(profile)} disabled={saving || !profile.is_active || !!profile.anonymized_at || !selectedExamId}>افزودن به آزمون</button>
                </div>
              </article>
            ))}
          </div>
        )}
        {!loading && hasMore && <button className="btn secondary" type="button" onClick={() => void loadData(profiles.length, true)} disabled={loading}>نمایش ۵۰ داوطلب بعدی</button>}
      </section>
    </main>
  );
}
