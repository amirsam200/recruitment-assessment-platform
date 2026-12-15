"use client";

import { ChangeEvent, FormEvent, useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { KnowledgeDocument } from "@/types/question-bank";

const MAX_BYTES = 200 * 1024;

// Spec 11: organization knowledge used by the question author agent (extra beyond the MVP).
export default function KnowledgeBaseSection() {
  const router = useRouter();
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const handle = useCallback((err: unknown, fallback: string) => {
    if (err instanceof ApiError && err.status === 401) router.replace("/login");
    else setError(err instanceof Error ? err.message : fallback);
  }, [router]);

  const load = useCallback(async () => {
    try {
      setDocuments(await api.getKnowledgeDocuments());
    } catch (err) {
      handle(err, "دریافت اسناد دانش ناموفق بود.");
    }
  }, [handle]);

  useEffect(() => {
    void load();
  }, [load]);

  function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0] ?? null;
    setError("");
    if (selected && !/\.(txt|md)$/i.test(selected.name)) {
      setError("فقط فایل‌های ‎.txt و ‎.md پذیرفته می‌شوند.");
      event.target.value = "";
      return;
    }
    if (selected && selected.size > MAX_BYTES) {
      setError("حجم سند باید حداکثر ۲۰۰ کیلوبایت باشد.");
      event.target.value = "";
      return;
    }
    setFile(selected);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (!file && (!title.trim() || !text.trim())) {
      setError("عنوان و متن سند را وارد کنید یا یک فایل ‎.txt/.md انتخاب کنید.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const created = file
        ? await api.uploadKnowledgeDocument(file, title.trim() || undefined)
        : await api.createKnowledgeDocument(title.trim(), text);
      setNotice(`سند «${created.title}» در ${created.chunk_count.toLocaleString("fa-IR")} بخش ذخیره شد.`);
      setTitle("");
      setText("");
      setFile(null);
      (event.target as HTMLFormElement).reset();
      await load();
    } catch (err) {
      handle(err, "ذخیره‌ی سند ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  async function deactivate(document: KnowledgeDocument) {
    if (!window.confirm(`سند «${document.title}» غیرفعال شود؟ بخش‌های آن دیگر در پیشنهاد سؤال استفاده نمی‌شوند.`)) return;
    setBusy(true);
    setError("");
    try {
      await api.deactivateKnowledgeDocument(document.id);
      setNotice(`سند «${document.title}» غیرفعال شد.`);
      await load();
    } catch (err) {
      handle(err, "غیرفعال‌کردن سند ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="knowledge-base" className="card stack knowledge-base-section" aria-labelledby="knowledge-title">
      <div className="section-heading">
        <div>
          <h2 id="knowledge-title" className="title">دانش سازمان</h2>
          <p className="subtitle">اسناد داخلی (متن یا Markdown) که ایجنت طراح سؤال از آن‌ها منبع می‌آورد. متن اسناد فقط داده است و دستور به مدل حساب نمی‌شود.</p>
        </div>
        <span className="badge warning">قابلیت فراتر از MVP (DD-21)</span>
      </div>

      {error && <div className="error" role="alert">{error}</div>}
      {notice && <div className="success" role="status">{notice}</div>}

      {documents.length === 0 ? (
        <p className="muted" style={{ margin: 0 }}>هنوز سندی ثبت نشده است؛ بدون سند، پیشنهادها «بدون منبع سازمانی» خواهند بود.</p>
      ) : (
        <ul className="stack" style={{ gap: 8, margin: 0, padding: 0, listStyle: "none" }}>
          {documents.map(document => (
            <li key={document.id} style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
              <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                <strong>{document.title}</strong>
                {document.is_sample && <span className="badge warning">داده‌ی نمونه</span>}
                <span className="muted">{document.char_count.toLocaleString("fa-IR")} نویسه · {document.chunk_count.toLocaleString("fa-IR")} بخش</span>
              </div>
              <button className="btn secondary" type="button" onClick={() => void deactivate(document)} disabled={busy}>غیرفعال‌سازی</button>
            </li>
          ))}
        </ul>
      )}

      <form className="stack" style={{ gap: 12 }} onSubmit={submit}>
        <div className="field">
          <label htmlFor="knowledge-title-input">عنوان سند</label>
          <input id="knowledge-title-input" maxLength={200} value={title} onChange={e => setTitle(e.target.value)} disabled={busy} />
        </div>
        <div className="field">
          <label htmlFor="knowledge-text">متن سند (چسباندن)</label>
          <textarea id="knowledge-text" rows={5} value={text} onChange={e => setText(e.target.value)} disabled={busy || Boolean(file)} />
        </div>
        <div className="field">
          <label htmlFor="knowledge-file">یا بارگذاری فایل ‎.txt / .md (حداکثر ۲۰۰ کیلوبایت، UTF-8)</label>
          <input id="knowledge-file" type="file" accept=".txt,.md,text/plain,text/markdown" onChange={chooseFile} disabled={busy} />
        </div>
        <div>
          <button className="btn primary" type="submit" disabled={busy}>{busy ? "در حال ذخیره..." : "افزودن سند"}</button>
        </div>
      </form>
    </section>
  );
}
