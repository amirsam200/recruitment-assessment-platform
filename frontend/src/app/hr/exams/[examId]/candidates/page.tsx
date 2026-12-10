"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { Candidate, CandidateCreate } from "@/types/hr";

export default function ExamCandidatesPage() {
  const { examId } = useParams<{ examId: string }>();
  const router = useRouter();
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [link, setLink] = useState("");
  const [form, setForm] = useState<CandidateCreate>({ first_name: "", last_name: "", email: "", phone: "" });

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try { setCandidates(await api.getCandidates(examId)); }
    catch (e) {
      if (e instanceof ApiError && e.status === 401) { router.replace("/login"); return; }
      setError(e instanceof Error ? e.message : "دریافت فهرست داوطلبان ناموفق بود.");
    } finally { setLoading(false); }
  }, [examId, router]);

  useEffect(() => { void load(); }, [load]);

  async function addCandidate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setLink("");
    try {
      await api.createCandidate(examId, { ...form, email: form.email?.trim() || null, phone: form.phone?.trim() || null });
      setForm({ first_name: "", last_name: "", email: "", phone: "" });
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "ثبت داوطلب ناموفق بود."); }
    finally { setBusy(false); }
  }

  async function createLink(candidateId: string) {
    setBusy(true); setError(""); setLink("");
    try {
      const result = await api.createCandidateLink(examId, candidateId);
      setLink(result.url);
    } catch (e) { setError(e instanceof Error ? e.message : "ساخت لینک ناموفق بود."); }
    finally { setBusy(false); }
  }

  return <div className="page"><div className="container stack">
    <section className="card stack">
      <div className="actions"><button className="btn secondary" onClick={() => router.push(`/hr/exams/${examId}`)}>بازگشت به آزمون</button></div>
      <h1 className="title">مدیریت داوطلبان</h1>
      <p className="muted">ثبت اطلاعات داوطلبان و تولید لینک اختصاصی آزمون</p>
      <form className="stack" onSubmit={addCandidate}>
        <div className="grid" style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(220px,1fr))",gap:12}}>
          <label>نام<input className="input" required value={form.first_name} onChange={e=>setForm(v=>({...v,first_name:e.target.value}))}/></label>
          <label>نام خانوادگی<input className="input" required value={form.last_name} onChange={e=>setForm(v=>({...v,last_name:e.target.value}))}/></label>
          <label>ایمیل<input className="input" type="email" value={form.email ?? ""} onChange={e=>setForm(v=>({...v,email:e.target.value}))}/></label>
          <label>شماره تماس<input className="input" value={form.phone ?? ""} onChange={e=>setForm(v=>({...v,phone:e.target.value}))}/></label>
        </div>
        <p className="muted">ثبت ایمیل یا شماره تماس الزامی است.</p>
        <button className="btn primary" disabled={busy || (!form.email?.trim() && !form.phone?.trim())}>{busy ? "در حال انجام..." : "ثبت داوطلب"}</button>
      </form>
      {error && <div className="error">{error}</div>}
      {link && <div className="success stack"><strong>لینک اختصاصی ساخته شد</strong><input readOnly value={link}/><button type="button" className="btn secondary" onClick={()=>void navigator.clipboard.writeText(link)}>کپی لینک</button><small>با فشردن دوباره این دکمه، همین لینک فعال دوباره نمایش داده می‌شود و نیازی به ساخت لینک جدید نیست.</small></div>}
    </section>
    <section className="card stack">
      <div className="actions" style={{justifyContent:"space-between"}}><h2>فهرست داوطلبان</h2><button className="btn secondary" onClick={()=>void load()} disabled={loading}>به‌روزرسانی</button></div>
      {loading ? <p className="muted">در حال دریافت...</p> : candidates.length === 0 ? <div className="notice">هنوز داوطلبی ثبت نشده است.</div> : candidates.map(c=><div key={c.id} className="notice" style={{display:"flex",justifyContent:"space-between",alignItems:"center",gap:12,flexWrap:"wrap"}}><div><strong>{c.first_name} {c.last_name}</strong><div className="muted">{c.email || "بدون ایمیل"} · {c.phone || "بدون شماره تماس"}</div></div><button className="btn secondary" disabled={busy} onClick={()=>void createLink(c.id)}>مشاهده / کپی لینک دعوت</button></div>)}
    </section>
  </div></div>;
}
