"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { Candidate, CandidateCreate } from "@/types/hr";

export default function ExamCandidatesPage() {
  const { examId } = useParams<{ examId: string }>();
  const router = useRouter();
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [linkCandidateId, setLinkCandidateId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [link, setLink] = useState("");
  const [linkExamId, setLinkExamId] = useState<string | null>(null);
  const pageGenerationRef = useRef(0);
  const [copied, setCopied] = useState(false);
  const [search, setSearch] = useState("");
  const [form, setForm] = useState<CandidateCreate>({ first_name: "", last_name: "", email: "", phone: "" });

  const load = useCallback(async () => {
    const generation = pageGenerationRef.current;
    setLoading(true);
    setError("");
    try {
      const rows = await api.getCandidates(examId);
      if (generation === pageGenerationRef.current) setCandidates(rows);
    } catch (e) {
      if (generation !== pageGenerationRef.current) return;
      if (e instanceof ApiError && e.status === 401) { router.replace("/login"); return; }
      setError(e instanceof Error ? e.message : "دریافت فهرست داوطلبان ناموفق بود.");
    } finally {
      if (generation === pageGenerationRef.current) setLoading(false);
    }
  }, [examId, router]);

  useEffect(() => {
    setCandidates([]);
    setSearch("");
    setLink("");
    setLinkExamId(null);
    setLinkCandidateId(null);
    void load();
    return () => { pageGenerationRef.current += 1; };
  }, [examId, load]);

  const filteredCandidates = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    if (!term) return candidates;
    return candidates.filter((candidate) =>
      `${candidate.first_name} ${candidate.last_name} ${candidate.email ?? ""} ${candidate.phone ?? ""}`
        .toLocaleLowerCase()
        .includes(term)
    );
  }, [candidates, search]);

  async function addCandidate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const generation = pageGenerationRef.current;
    setSubmitting(true);
    setError("");
    setLink("");
    setCopied(false);
    try {
      await api.createCandidate(examId, {
        ...form,
        first_name: form.first_name.trim(),
        last_name: form.last_name.trim(),
        email: form.email?.trim() || null,
        phone: form.phone?.trim() || null,
      });
      if (generation !== pageGenerationRef.current) return;
      setForm({ first_name: "", last_name: "", email: "", phone: "" });
      await load();
    } catch (e) {
      if (generation === pageGenerationRef.current) setError(e instanceof Error ? e.message : "ثبت داوطلب ناموفق بود.");
    } finally {
      if (generation === pageGenerationRef.current) setSubmitting(false);
    }
  }

  async function createLink(candidateId: string) {
    const generation = pageGenerationRef.current;
    setLinkCandidateId(candidateId);
    setError("");
    setLink("");
    setCopied(false);
    try {
      const result = await api.createCandidateLink(examId, candidateId);
      if (generation !== pageGenerationRef.current) return;
      setLink(result.url);
      setLinkExamId(examId);
    } catch (e) {
      if (generation === pageGenerationRef.current) setError(e instanceof Error ? e.message : "ساخت لینک ناموفق بود.");
    } finally {
      if (generation === pageGenerationRef.current) setLinkCandidateId(null);
    }
  }

  async function copyLink() {
    if (!link) return;
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
    } catch {
      setError("کپی خودکار انجام نشد. لینک را از کادر انتخاب و کپی کنید.");
    }
  }

  return (
    <div className="candidate-management-page stack">
      <div className="candidate-page-heading">
        <div>
          <span className="eyebrow">مدیریت آزمون</span>
          <h1 className="title">مدیریت داوطلبان</h1>
          <p className="subtitle">ثبت اطلاعات افراد و ساخت لینک دعوت اختصاصی برای شرکت در آزمون</p>
        </div>
        <button className="btn secondary candidate-back-button" onClick={() => router.push(`/hr/exams/${examId}`)}>
          <span aria-hidden="true">→</span>
          بازگشت به آزمون
        </button>
      </div>

      {error && <div className="error" role="alert">{error}</div>}

      <section className="card candidate-form-card">
        <div className="candidate-section-heading">
          <div className="candidate-heading-icon"><span aria-hidden="true">＋</span></div>
          <div>
            <h2>افزودن داوطلب جدید</h2>
            <p className="muted">اطلاعات تماس برای ارسال و بازیابی لینک دعوت استفاده می‌شود.</p>
          </div>
        </div>

        <form className="candidate-form" onSubmit={addCandidate}>
          <div className="candidate-fields-grid">
            <label className="candidate-field">
              <span>نام <b>*</b></span>
              <input
                required
                disabled={submitting}
                autoComplete="given-name"
                placeholder="مثلاً علی"
                value={form.first_name}
                onChange={(e) => setForm((v) => ({ ...v, first_name: e.target.value }))}
              />
            </label>
            <label className="candidate-field">
              <span>نام خانوادگی <b>*</b></span>
              <input
                required
                disabled={submitting}
                autoComplete="family-name"
                placeholder="مثلاً محمدی"
                value={form.last_name}
                onChange={(e) => setForm((v) => ({ ...v, last_name: e.target.value }))}
              />
            </label>
            <label className="candidate-field">
              <span>ایمیل</span>
              <input
                type="email"
                disabled={submitting}
                autoComplete="email"
                placeholder="name@example.com"
                dir="ltr"
                value={form.email ?? ""}
                onChange={(e) => setForm((v) => ({ ...v, email: e.target.value }))}
              />
            </label>
            <label className="candidate-field">
              <span>شماره تماس</span>
              <input
                type="tel"
                disabled={submitting}
                autoComplete="tel"
                placeholder="09xxxxxxxxx"
                dir="ltr"
                value={form.phone ?? ""}
                onChange={(e) => setForm((v) => ({ ...v, phone: e.target.value }))}
              />
            </label>
          </div>
          <div className="candidate-form-footer">
            <p className="candidate-form-hint"><span aria-hidden="true">ⓘ</span> وارد کردن حداقل یکی از دو راه ارتباطی، ایمیل یا شماره تماس، الزامی است.</p>
            <button className="btn primary candidate-submit-button" type="submit" disabled={submitting || (!form.email?.trim() && !form.phone?.trim()) || !form.first_name.trim() || !form.last_name.trim()}>
              {submitting ? "در حال ثبت..." : "ثبت داوطلب"}
              <span aria-hidden="true">＋</span>
            </button>
          </div>
        </form>

        {link && linkExamId === examId && (
          <div className="candidate-link-panel" role="status">
            <div className="candidate-link-copy">
              <span className="candidate-link-icon" aria-hidden="true">✓</span>
              <div>
                <strong>لینک دعوت آماده است</strong>
                <p>این لینک اختصاصی را برای داوطلب ارسال کنید. با درخواست مجدد، همین لینک فعال نمایش داده می‌شود.</p>
              </div>
            </div>
            <div className="candidate-link-actions">
              <input readOnly value={link} dir="ltr" aria-label="لینک دعوت داوطلب" onFocus={(e) => e.currentTarget.select()} />
              <button type="button" className="btn secondary" onClick={() => void copyLink()}>
                {copied ? "کپی شد ✓" : "کپی لینک"}
              </button>
            </div>
          </div>
        )}
      </section>

      <section className="card candidate-list-card">
        <div className="candidate-list-heading">
          <div>
            <span className="eyebrow">فهرست افراد</span>
            <h2>داوطلبان آزمون</h2>
            <p className="muted">برای هر داوطلب می‌توانید لینک دعوت اختصاصی را مشاهده یا دوباره کپی کنید.</p>
          </div>
          <div className="candidate-list-tools">
            <span className="candidate-count">{candidates.length.toLocaleString("fa-IR")} داوطلب</span>
            <button className="btn secondary candidate-refresh-button" onClick={() => void load()} disabled={loading}>
              {loading ? "در حال دریافت..." : "به‌روزرسانی"}
            </button>
          </div>
        </div>

        {candidates.length > 0 && (
          <div className="candidate-search-wrap">
            <span aria-hidden="true">⌕</span>
            <input
              type="search"
              placeholder="جست‌وجو بر اساس نام، ایمیل یا شماره تماس"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="جست‌وجوی داوطلبان"
            />
          </div>
        )}

        {loading ? (
          <div className="candidate-empty-state"><span className="hr-loading-dot" /><p>در حال دریافت فهرست داوطلبان...</p></div>
        ) : candidates.length === 0 ? (
          <div className="candidate-empty-state">
            <span className="candidate-empty-icon" aria-hidden="true">♙</span>
            <strong>هنوز داوطلبی ثبت نشده است</strong>
            <p>با استفاده از فرم بالا، اولین داوطلب این آزمون را اضافه کنید.</p>
          </div>
        ) : filteredCandidates.length === 0 ? (
          <div className="candidate-empty-state">
            <strong>نتیجه‌ای پیدا نشد</strong>
            <p>عبارت جست‌وجو را تغییر دهید یا پاک کنید.</p>
            <button className="btn secondary" onClick={() => setSearch("")}>پاک کردن جست‌وجو</button>
          </div>
        ) : (
          <div className="candidate-list">
            {filteredCandidates.map((candidate, index) => {
              const name = `${candidate.first_name} ${candidate.last_name}`.trim();
              const isGenerating = linkCandidateId === candidate.id;
              return (
                <article key={candidate.id} className="candidate-row">
                  <div className="candidate-avatar" aria-label={`شماره ردیف ${index + 1}`}>{(index + 1).toLocaleString("fa-IR")}</div>
                  <div className="candidate-identity">
                    <strong>{name}</strong>
                    <div className="candidate-contact">
                      {candidate.email && <span><span aria-hidden="true">✉</span>{candidate.email}</span>}
                      {candidate.phone && <span><span aria-hidden="true">☎</span>{candidate.phone}</span>}
                    </div>
                  </div>
                  <button
                    className="btn secondary candidate-invite-button"
                    disabled={!!linkCandidateId || submitting}
                    onClick={() => void createLink(candidate.id)}
                  >
                    {isGenerating ? "در حال آماده‌سازی..." : "مشاهده / کپی لینک دعوت"}
                    {!isGenerating && <span aria-hidden="true">↗</span>}
                  </button>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
