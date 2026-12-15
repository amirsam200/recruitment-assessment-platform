"use client";

import { ChangeEvent, FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError, getImageUrl } from "@/lib/api-client";
import KnowledgeBaseSection from "@/components/hr/KnowledgeBaseSection";
import QuestionAuthorPanel from "@/components/hr/QuestionAuthorPanel";
import type { Exam, ExamDetail, Question } from "@/types/hr";
import type {
  QuestionBankDifficulty,
  QuestionBankItem,
  QuestionBankItemCreate,
  QuestionBankUsage,
  QuestionCategory,
} from "@/types/question-bank";

const difficultyLabels: Record<QuestionBankDifficulty, string> = {
  EASY: "آسان",
  MEDIUM: "متوسط",
  HARD: "دشوار",
};

const emptyOptions = ["", "", "", ""];

function getCategoryPath(categoryId: string, categories: QuestionCategory[]): string {
  const categoriesById = new Map(categories.map(category => [category.id, category]));
  const path: string[] = [];
  const visited = new Set<string>();
  let current = categoriesById.get(categoryId);

  while (current && !visited.has(current.id)) {
    visited.add(current.id);
    path.unshift(current.name);
    current = current.parent_id ? categoriesById.get(current.parent_id) : undefined;
  }

  return path.join(" ← ");
}

export default function QuestionBankPage() {
  const router = useRouter();
  const [items, setItems] = useState<QuestionBankItem[]>([]);
  const [categories, setCategories] = useState<QuestionCategory[]>([]);
  const [exams, setExams] = useState<Exam[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // Spec 11 (extra beyond the MVP): hidden when the backend flag is off.
  const [questionAgentEnabled, setQuestionAgentEnabled] = useState(false);
  const [authorPanelOpen, setAuthorPanelOpen] = useState(false);

  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [difficultyFilter, setDifficultyFilter] = useState<QuestionBankDifficulty | "">("");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [hasMoreItems, setHasMoreItems] = useState(false);
  const [listLoading, setListLoading] = useState(false);
  const listRequestSequence = useRef(0);
  const pageSize = 50;

  const [editingItemId, setEditingItemId] = useState<string | null>(null);
  const [questionText, setQuestionText] = useState("");
  const [questionImageUrl, setQuestionImageUrl] = useState("");
  const [questionImageFile, setQuestionImageFile] = useState<File | null>(null);
  const [score, setScore] = useState("1");
  const [difficulty, setDifficulty] = useState<QuestionBankDifficulty>("MEDIUM");
  const [skill, setSkill] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [options, setOptions] = useState<string[]>(emptyOptions);
  const [optionImageUrls, setOptionImageUrls] = useState<string[]>(() => emptyOptions.map(() => ""));
  const [optionImageFiles, setOptionImageFiles] = useState<(File | null)[]>(() => emptyOptions.map(() => null));
  const [correctIndex, setCorrectIndex] = useState(0);

  const [categoryName, setCategoryName] = useState("");
  const [categorySlug, setCategorySlug] = useState("");
  const [parentCategoryId, setParentCategoryId] = useState("");

  const [targetExamId, setTargetExamId] = useState("");
  const [sourceExamId, setSourceExamId] = useState("");
  const [sourceExam, setSourceExam] = useState<ExamDetail | null>(null);
  const [sourceExamLoading, setSourceExamLoading] = useState(false);
  const sourceExamRequestSequence = useRef(0);
  const [selectedQuestionIds, setSelectedQuestionIds] = useState<string[]>([]);
  const [backupCategoryId, setBackupCategoryId] = useState("");
  const [backupDifficulty, setBackupDifficulty] = useState<QuestionBankDifficulty>("MEDIUM");
  const [usageByItem, setUsageByItem] = useState<Record<string, QuestionBankUsage[]>>({});
  const usageRequestSequence = useRef<Record<string, number>>({});
  const [usageExpandedIds, setUsageExpandedIds] = useState<Set<string>>(() => new Set());
  const [usageLoadingIds, setUsageLoadingIds] = useState<Set<string>>(() => new Set());

  const categoryLabels = useMemo(
    () => new Map(categories.map(category => [category.id, getCategoryPath(category.id, categories)])),
    [categories]
  );
  const categoryOptions = useMemo(
    () => [...categories].sort((a, b) =>
      (categoryLabels.get(a.id) ?? a.name).localeCompare(categoryLabels.get(b.id) ?? b.name, "fa")
    ),
    [categories, categoryLabels]
  );
  const targetExam = exams.find(exam => exam.id === targetExamId) ?? null;

  const loadBank = useCallback(async (offset = 0, append = false) => {
    const requestId = ++listRequestSequence.current;
    setListLoading(true);
    try {
    const rows = await api.getQuestionBank({
      search: search.trim() || undefined,
      categoryId: categoryFilter || undefined,
      difficulty: difficultyFilter || undefined,
      includeArchived,
      limit: pageSize,
      offset,
    });
    if (requestId !== listRequestSequence.current) return;
    setItems(current => append ? [...current, ...rows] : rows);
    setHasMoreItems(rows.length === pageSize);
    } finally {
      if (requestId === listRequestSequence.current) setListLoading(false);
    }
  }, [search, categoryFilter, difficultyFilter, includeArchived, listRequestSequence]);

  const loadInitial = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [categoryRows, examRows] = await Promise.all([
        api.getQuestionCategories(),
        api.getExams(),
      ]);
      setCategories(categoryRows);
      setExams(examRows);
      setTargetExamId(examRows.find(exam => exam.status === "CREATED")?.id ?? "");

    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "دریافت بانک سؤالات ناموفق بود.");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  useEffect(() => {
    let active = true;
    api.getHRFeatures()
      .then(features => { if (active) setQuestionAgentEnabled(features.question_agent === true); })
      .catch(() => { if (active) setQuestionAgentEnabled(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadBank().catch(err => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof Error ? err.message : "دریافت بانک سؤالات ناموفق بود.");
      });
    }, search.trim() ? 300 : 0);
    return () => window.clearTimeout(timer);
  }, [loadBank, router]);

  async function refreshBank() {
    setError("");
    try {
      await loadBank();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "به‌روزرسانی بانک سؤالات ناموفق بود.");
    }
  }

  function resetQuestionForm() {
    setEditingItemId(null);
    setQuestionText("");
    setQuestionImageUrl("");
    setQuestionImageFile(null);
    setScore("1");
    setDifficulty("MEDIUM");
    setSkill("");
    setCategoryId("");
    setOptions(emptyOptions);
    setOptionImageUrls(emptyOptions.map(() => ""));
    setOptionImageFiles(emptyOptions.map(() => null));
    setCorrectIndex(0);
  }

  function editItem(item: QuestionBankItem) {
    setEditingItemId(item.id);
    setQuestionText(item.text);
    setQuestionImageUrl(item.image_url ?? "");
    setQuestionImageFile(null);
    setScore(String(item.score));
    setDifficulty(item.difficulty);
    setSkill(item.skill ?? "");
    setCategoryId(item.category_id ?? "");
    setOptions(item.options.map(option => option.text));
    setOptionImageUrls(item.options.map(option => option.image_url ?? ""));
    setOptionImageFiles(item.options.map(() => null));
    setCorrectIndex(Math.max(0, item.options.findIndex(option => option.is_correct)));
    setError("");
    setNotice("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function updateOption(index: number, value: string) {
    setOptions(current => current.map((option, optionIndex) => optionIndex === index ? value : option));
  }

  function addOption() {
    if (options.length < 6) {
      setOptions(current => [...current, ""]);
      setOptionImageUrls(current => [...current, ""]);
      setOptionImageFiles(current => [...current, null]);
    }
  }

  function updateOptionImage(index: number, file: File | null) {
    setOptionImageFiles(current => current.map((item, itemIndex) => itemIndex === index ? file : item));
  }

  function removeOptionImage(index: number) {
    setOptionImageUrls(current => current.map((url, itemIndex) => itemIndex === index ? "" : url));
    setOptionImageFiles(current => current.map((file, itemIndex) => itemIndex === index ? null : file));
  }

  function removeOption(index: number) {
    if (options.length <= 2) return;
    setOptions(current => current.filter((_, optionIndex) => optionIndex !== index));
    setOptionImageUrls(current => current.filter((_, optionIndex) => optionIndex !== index));
    setOptionImageFiles(current => current.filter((_, optionIndex) => optionIndex !== index));
    setCorrectIndex(current => current === index ? 0 : current > index ? current - 1 : current);
  }

  async function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const scoreValue = Number(score);
    if (!Number.isInteger(scoreValue) || scoreValue <= 0) {
      setError("بارم سؤال باید عدد صحیح مثبت باشد.");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      let imageUrl: string | null = questionImageUrl.trim() || null;
      if (questionImageFile) {
        const uploaded = await api.uploadImage(questionImageFile);
        imageUrl = uploaded.image_url;
      }
      const optionImageUrlsForSave = await Promise.all(optionImageFiles.map(async (file, index) => {
        if (!file) return optionImageUrls[index] || null;
        const uploaded = await api.uploadImage(file);
        return uploaded.image_url;
      }));
      const payload: QuestionBankItemCreate = {
        text: questionText.trim(),
        image_url: imageUrl,
        score: scoreValue,
        options: options.map((text, index) => ({
          text: text.trim(),
          image_url: optionImageUrlsForSave[index],
          display_order: index + 1,
        })),
        correct_option_index: correctIndex,
        category_id: categoryId || null,
        difficulty,
        question_type: "SINGLE_CHOICE",
        skill: skill.trim() || null,
      };
      if (editingItemId) {
        await api.updateQuestionBankItem(editingItemId, payload);
        setNotice("سؤال بانک با موفقیت ویرایش شد. نسخه‌های استفاده‌شده در آزمون‌ها بدون تغییر باقی مانده‌اند.");
      } else {
        await api.createQuestionBankItem(payload);
        setNotice("سؤال جدید به بانک اضافه شد.");
      }
      resetQuestionForm();
      await loadBank();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "ذخیره سؤال ناموفق بود.");
    } finally {
      setSaving(false);
    }
  }

  async function createCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const created = await api.createQuestionCategory({
        name: categoryName.trim(),
        slug: categorySlug.trim().toLowerCase(),
        parent_id: parentCategoryId || null,
      });
      setCategories(current => [...current, created].sort((a, b) => a.name.localeCompare(b.name)));
      setCategoryId(created.id);
      setCategoryName("");
      setCategorySlug("");
      setParentCategoryId("");
      setNotice("دسته‌بندی جدید ایجاد شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ایجاد دسته‌بندی ناموفق بود.");
    } finally {
      setSaving(false);
    }
  }

  async function archiveItem(item: QuestionBankItem) {
    if (!window.confirm("این سؤال از فهرست فعال بانک خارج می‌شود؛ نسخه‌های استفاده‌شده در آزمون‌ها حفظ خواهند شد. ادامه می‌دهید؟")) return;
    setError("");
    setNotice("");
    try {
      await api.archiveQuestionBankItem(item.id);
      setNotice("سؤال بایگانی شد؛ نسخه‌های آزمون‌ها تغییری نکردند.");
      await loadBank();
    } catch (err) {
      setError(err instanceof Error ? err.message : "بایگانی سؤال ناموفق بود.");
    }
  }

  async function addItemToExam(item: QuestionBankItem) {
    if (!targetExamId || targetExam?.status !== "CREATED") return;
    setError("");
    setNotice("");
    try {
      await api.addBankQuestionToExam(targetExamId, item.id);
      usageRequestSequence.current[item.id] = (usageRequestSequence.current[item.id] ?? 0) + 1;
      setUsageByItem(current => {
        const next = { ...current };
        delete next[item.id];
        return next;
      });
      setUsageExpandedIds(current => {
        const next = new Set(current);
        next.delete(item.id);
        return next;
      });
      setNotice("نسخه مستقل سؤال به آزمون انتخاب‌شده اضافه شد. تاریخچه استفاده برای دریافت اطلاعات تازه‌سازی شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "افزودن سؤال به آزمون ناموفق بود.");
    }
  }

  async function toggleQuestionUsage(itemId: string) {
    const isExpanded = usageExpandedIds.has(itemId);
    if (isExpanded) {
      setUsageExpandedIds(current => {
        const next = new Set(current);
        next.delete(itemId);
        return next;
      });
      return;
    }

    setUsageExpandedIds(current => new Set(current).add(itemId));
    if (Object.prototype.hasOwnProperty.call(usageByItem, itemId) || usageLoadingIds.has(itemId)) return;

    setUsageLoadingIds(current => new Set(current).add(itemId));
    const requestId = (usageRequestSequence.current[itemId] ?? 0) + 1;
    usageRequestSequence.current[itemId] = requestId;
    setError("");
    try {
      const usage = await api.getQuestionBankUsage(itemId);
      if (usageRequestSequence.current[itemId] === requestId) {
        setUsageByItem(current => ({ ...current, [itemId]: usage }));
      }
    } catch (err) {
      setUsageExpandedIds(current => {
        const next = new Set(current);
        next.delete(itemId);
        return next;
      });
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(err instanceof Error ? err.message : "دریافت تاریخچه استفاده از سؤال ناموفق بود.");
    } finally {
      setUsageLoadingIds(current => {
        const next = new Set(current);
        next.delete(itemId);
        return next;
      });
    }
  }

  function formatUsageDate(value: string) {
    return new Intl.DateTimeFormat("fa-IR", {
      dateStyle: "short",
      timeStyle: "short",
      timeZone: "Asia/Tehran",
    }).format(new Date(value));
  }

  const examStatusLabels: Record<QuestionBankUsage["exam_status"], string> = {
    CREATED: "پیش‌نویس",
    PUBLISHED: "منتشرشده",
    CANCELLED: "لغوشده",
  };

  async function loadSourceExam(examId: string) {
    const requestId = ++sourceExamRequestSequence.current;
    setSourceExamId(examId);
    setSourceExam(null);
    setSelectedQuestionIds([]);
    setSourceExamLoading(Boolean(examId));
    if (!examId) return;
    setError("");
    try {
      const exam = await api.getExam(examId);
      if (requestId === sourceExamRequestSequence.current) setSourceExam(exam);
    } catch (err) {
      if (requestId !== sourceExamRequestSequence.current) return;
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "دریافت سؤال‌های آزمون ناموفق بود.");
    } finally {
      if (requestId === sourceExamRequestSequence.current) setSourceExamLoading(false);
    }
  }

  function toggleQuestionSelection(questionId: string) {
    setSelectedQuestionIds(current =>
      current.includes(questionId)
        ? current.filter(id => id !== questionId)
        : current.length < 100 ? [...current, questionId] : current
    );
  }

  async function backupSelectedQuestions() {
    if (!sourceExamId || sourceExam?.id !== sourceExamId || sourceExamLoading || selectedQuestionIds.length === 0) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await api.saveExamQuestionsToBank(sourceExamId, selectedQuestionIds, {
        categoryId: backupCategoryId || undefined,
        difficulty: backupDifficulty,
      });
      setNotice(result.saved_count + " سؤال در بانک ذخیره شد. سؤال‌هایی که قبلاً به بانک متصل بودند دوباره تکثیر نشدند.");
      setSelectedQuestionIds([]);
      await loadBank();
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره گروهی سؤال‌ها ناموفق بود.");
    } finally {
      setSaving(false);
    }
  }

  const activeItems = items.filter(item => item.is_active);

  return (
    <main className="page">
      <div className="container stack" style={{ maxWidth: 1180 }}>
        <header className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
          <div>
            <p className="muted" style={{ margin: 0 }}>دارایی دانشی سازمان</p>
            <h1 className="title" style={{ margin: "6px 0" }}>بانک سؤالات</h1>
            <p className="subtitle" style={{ margin: 0 }}>سؤال‌ها را یک‌بار بسازید، دسته‌بندی کنید و در آزمون‌های مختلف استفاده کنید.</p>
          </div>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            <div className="badge success">{activeItems.length} سؤال فعال در نتایج بارگذاری‌شده</div>
            {questionAgentEnabled && (
              <button className="btn primary" type="button" aria-expanded={authorPanelOpen} aria-controls="question-author"
                onClick={() => setAuthorPanelOpen(open => !open)}>
                {authorPanelOpen ? "بستن پیشنهاد سؤال" : "پیشنهاد سؤال با هوش مصنوعی"}
              </button>
            )}
          </div>
        </header>

        {questionAgentEnabled && authorPanelOpen && (
          <QuestionAuthorPanel
            categories={categoryOptions}
            categoryLabels={categoryLabels}
            onAccepted={() => { void refreshBank(); }}
          />
        )}

        {error && <div className="error" role="alert">{error}</div>}
        {notice && <div className="card" role="status">{notice}</div>}

        <section id="bank-create" className="card stack">
          <div className="section-heading">
            <div>
              <h2 className="title">{editingItemId ? "ویرایش سؤال بانک" : "افزودن سؤال مستقل به بانک"}</h2>
              <p className="subtitle">در حال حاضر قالب Single Choice با ۲ تا ۶ گزینه پشتیبانی می‌شود.</p>
            </div>
            {editingItemId && <button className="btn secondary" type="button" onClick={resetQuestionForm}>لغو ویرایش</button>}
          </div>
          <form onSubmit={submitQuestion} className="stack">
            <div className="field">
              <label htmlFor="bank-question-text">متن سؤال</label>
              <textarea id="bank-question-text" rows={3} value={questionText} onChange={e => setQuestionText(e.target.value)} required minLength={1} maxLength={20000} />
            </div>
            <div className="grid question-bank-fields-grid" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 12 }}>
              <div className="field">
                <label htmlFor="bank-score">بارم پیشنهادی</label>
                <input id="bank-score" type="number" min="1" step="1" value={score} onChange={e => setScore(e.target.value)} required />
              </div>
              <div className="field">
                <label htmlFor="bank-difficulty">سطح دشواری</label>
                <select id="bank-difficulty" value={difficulty} onChange={e => setDifficulty(e.target.value as QuestionBankDifficulty)}>
                  <option value="EASY">آسان</option><option value="MEDIUM">متوسط</option><option value="HARD">دشوار</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="bank-category">دسته‌بندی</label>
                <select id="bank-category" value={categoryId} onChange={e => setCategoryId(e.target.value)}>
                  <option value="">بدون دسته‌بندی</option>
                  {categoryOptions.map(category => <option key={category.id} value={category.id}>{categoryLabels.get(category.id) ?? category.name}</option>)}
                </select>
              </div>
            </div>
            <div className="field">
              <label htmlFor="bank-skill">مهارت یا شایستگی مورد سنجش</label>
              <input id="bank-skill" value={skill} onChange={e => setSkill(e.target.value)} maxLength={120} placeholder="مثلاً تحلیل مسئله، تفکر عددی، مذاکره" />
            </div>
            <div className="field">
              <label htmlFor="bank-image-url">آدرس تصویر سؤال (اختیاری)</label>
              <input id="bank-image-url" value={questionImageUrl} onChange={e => { setQuestionImageUrl(e.target.value); setQuestionImageFile(null); }} placeholder="/uploads/..." />
              <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e: ChangeEvent<HTMLInputElement>) => setQuestionImageFile(e.target.files?.[0] ?? null)} />
              {questionImageFile && <small className="muted">تصویر انتخاب‌شده: {questionImageFile.name}</small>}
            </div>
            <div className="stack">
              <div className="section-heading">
                <h3 className="title" style={{ fontSize: 16 }}>گزینه‌ها و پاسخ صحیح</h3>
                <button className="btn secondary" type="button" onClick={addOption} disabled={options.length >= 6}>افزودن گزینه</button>
              </div>
              {options.map((option, index) => (
                <div key={index} className="grid question-bank-option-row" style={{ gridTemplateColumns: "auto 1fr auto", alignItems: "center", gap: 10 }}>
                  <input type="radio" name="bank-correct-option" aria-label={"پاسخ صحیح گزینه " + (index + 1)} checked={correctIndex === index} onChange={() => setCorrectIndex(index)} />
                  <div className="field" style={{ margin: 0 }}>
                    <label htmlFor={"bank-option-" + index}>گزینه {index + 1}{correctIndex === index ? " · پاسخ صحیح" : ""}</label>
                    <input id={"bank-option-" + index} value={option} onChange={e => updateOption(index, e.target.value)} required />
                    {optionImageUrls[index] && !optionImageFiles[index] && (
                      <div className="stack" style={{ gap: 6, marginTop: 8 }}>
                        <img src={getImageUrl(optionImageUrls[index]) ?? undefined} alt={"تصویر فعلی گزینه " + (index + 1)} style={{ maxWidth: 180, maxHeight: 120, objectFit: "contain", borderRadius: 8 }} />
                        <small className="muted">تصویر فعلی گزینه حفظ می‌شود، مگر اینکه آن را حذف یا جایگزین کنید.</small>
                      </div>
                    )}
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      aria-label={"تصویر گزینه " + (index + 1)}
                      onChange={e => updateOptionImage(index, e.target.files?.[0] ?? null)}
                    />
                    {optionImageFiles[index] && <small className="muted">تصویر جایگزین: {optionImageFiles[index]?.name}</small>}
                    {(optionImageUrls[index] || optionImageFiles[index]) && (
                      <button className="btn secondary" type="button" onClick={() => removeOptionImage(index)} style={{ marginTop: 6 }}>حذف تصویر گزینه</button>
                    )}
                  </div>
                  <button className="btn secondary" type="button" onClick={() => removeOption(index)} disabled={options.length <= 2}>حذف</button>
                </div>
              ))}
            </div>
            <div style={{ display: "flex", justifyContent: "flex-start", gap: 10 }}>
              <button className="btn primary" type="submit" disabled={saving}>{saving ? "در حال ذخیره..." : editingItemId ? "ذخیره تغییرات" : "افزودن به بانک"}</button>
            </div>
          </form>
        </section>

        <section className="grid question-bank-layout-grid" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(320px, .8fr)", gap: 16 }}>
          <div id="bank-categories" className="card stack">
            <h2 className="title">دسته‌بندی‌ها</h2>
            <form onSubmit={createCategory} className="stack">
              <div className="field"><label htmlFor="category-name">نام دسته‌بندی</label><input id="category-name" value={categoryName} onChange={e => setCategoryName(e.target.value)} minLength={2} required /></div>
              <div className="field"><label htmlFor="category-slug">شناسه لاتین</label><input id="category-slug" value={categorySlug} onChange={e => setCategorySlug(e.target.value)} pattern="[a-z0-9][a-z0-9-]*" minLength={2} required placeholder="logical-reasoning" /></div>
              <div className="field">
                <label htmlFor="category-parent">زیرمجموعه دسته‌بندی</label>
                <select id="category-parent" value={parentCategoryId} onChange={e => setParentCategoryId(e.target.value)}>
                  <option value="">دسته‌بندی اصلی</option>
                  {categoryOptions.map(category => <option key={category.id} value={category.id}>{categoryLabels.get(category.id) ?? category.name}</option>)}
                </select>
              </div>
              <button className="btn secondary" disabled={saving}>ایجاد دسته‌بندی</button>
            </form>
            <div className="stack" style={{ gap: 6 }}>
              {categoryOptions.map(category => (
                <div key={category.id} className="badge" style={{ justifyContent: "space-between", gap: 12 }}>
                  <span>{categoryLabels.get(category.id) ?? category.name}</span><small className="muted">{category.slug}</small>
                </div>
              ))}
              {categories.length === 0 && <p className="muted">هنوز دسته‌بندی‌ای ساخته نشده است.</p>}
            </div>
          </div>

          <div className="card stack">
            <h2 className="title">بازیابی سؤال از آزمون</h2>
            <p className="subtitle">یک آزمون را انتخاب و سؤال‌های موردنظر را برای ذخیره در بانک علامت بزنید.</p>
            <div className="field">
              <label htmlFor="source-exam">آزمون مبدأ</label>
              <select id="source-exam" value={sourceExamId} onChange={e => void loadSourceExam(e.target.value)}>
                <option value="">انتخاب آزمون</option>
                {exams.map(exam => <option key={exam.id} value={exam.id}>{exam.title}</option>)}
              </select>
            </div>
            {sourceExamLoading && <p className="muted" role="status">در حال دریافت سؤال‌های آزمون مبدأ...</p>}
            {sourceExam && sourceExam.id === sourceExamId && (
              <>
                <div className="field">
                  <label htmlFor="backup-category">دسته‌بندی برای سؤال‌های ذخیره‌شده</label>
                  <select id="backup-category" value={backupCategoryId} onChange={e => setBackupCategoryId(e.target.value)}>
                    <option value="">بدون دسته‌بندی</option>
                    {categoryOptions.map(category => <option key={category.id} value={category.id}>{categoryLabels.get(category.id) ?? category.name}</option>)}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="backup-difficulty">سطح دشواری پیش‌فرض</label>
                  <select id="backup-difficulty" value={backupDifficulty} onChange={e => setBackupDifficulty(e.target.value as QuestionBankDifficulty)}>
                    <option value="EASY">آسان</option><option value="MEDIUM">متوسط</option><option value="HARD">دشوار</option>
                  </select>
                </div>
                <div className="stack" style={{ maxHeight: 260, overflowY: "auto" }}>
                  {sourceExam.questions.map((question: Question) => (
                    <label key={question.id} className="card" style={{ display: "flex", gap: 10, alignItems: "flex-start", padding: 10 }}>
                      <input type="checkbox" checked={selectedQuestionIds.includes(question.id)} onChange={() => toggleQuestionSelection(question.id)} />
                      <span style={{ fontSize: 12, lineHeight: 1.8 }}>{question.text}</span>
                    </label>
                  ))}
                  {sourceExam.questions.length === 0 && <p className="muted">این آزمون سؤالی ندارد.</p>}
                </div>
                <button className="btn primary" onClick={backupSelectedQuestions} disabled={saving || sourceExamLoading || sourceExam.id !== sourceExamId || selectedQuestionIds.length === 0}>
                  ذخیره {selectedQuestionIds.length} سؤال انتخاب‌شده در بانک
                </button>
                <small className="muted">حداکثر ۱۰۰ سؤال در هر نوبت. سؤال‌های متصل به بانک دوباره تکثیر نمی‌شوند.</small>
              </>
            )}
          </div>
        </section>

        <section id="bank-list" className="card stack">
          <div className="section-heading">
            <div><h2 className="title">فهرست بانک سؤالات</h2><p className="subtitle">سؤال‌های این فهرست فقط در فضای کاری سازمان شما دیده می‌شوند.</p></div>
            <button className="btn secondary" onClick={() => void refreshBank()}>به‌روزرسانی</button>
          </div>
          <div className="grid question-bank-filter-grid" style={{ gridTemplateColumns: "2fr 1fr 1fr auto", gap: 10, alignItems: "end" }}>
            <div className="field"><label htmlFor="bank-search">جست‌وجو</label><input id="bank-search" value={search} onChange={e => setSearch(e.target.value)} placeholder="متن سؤال یا مهارت" onKeyDown={e => { if (e.key === "Enter") void refreshBank(); }} /></div>
            <div className="field"><label htmlFor="bank-filter-category">دسته‌بندی</label><select id="bank-filter-category" value={categoryFilter} onChange={e => setCategoryFilter(e.target.value)}><option value="">همه</option>{categoryOptions.map(category => <option key={category.id} value={category.id}>{categoryLabels.get(category.id) ?? category.name}</option>)}</select></div>
            <div className="field"><label htmlFor="bank-filter-difficulty">دشواری</label><select id="bank-filter-difficulty" value={difficultyFilter} onChange={e => setDifficultyFilter(e.target.value as QuestionBankDifficulty | "")}><option value="">همه</option><option value="EASY">آسان</option><option value="MEDIUM">متوسط</option><option value="HARD">دشوار</option></select></div>
            <label style={{ display: "flex", alignItems: "center", gap: 7, paddingBottom: 10 }}><input type="checkbox" checked={includeArchived} onChange={e => setIncludeArchived(e.target.checked)} />نمایش بایگانی</label>
          </div>
          <div className="stack">
            {(loading || listLoading) && items.length === 0 ? <p className="muted">در حال دریافت بانک سؤالات...</p> : items.map(item => (
              <article key={item.id} className="card stack" style={{ gap: 10 }}>
                <div className="section-heading">
                  <div style={{ minWidth: 0 }}>
                    <strong style={{ lineHeight: 1.9 }}>{item.text}</strong>
                    <div className="muted" style={{ display: "flex", flexWrap: "wrap", gap: 8, fontSize: 11, marginTop: 5 }}>
                      <span>{categoryLabels.get(item.category_id ?? "") ?? "بدون دسته‌بندی"}</span>
                      <span>دشواری: {difficultyLabels[item.difficulty]}</span>
                      <span>بارم: {item.score}</span>
                      {item.skill && <span>مهارت: {item.skill}</span>}
                      {!item.is_active && <span className="badge warning">بایگانی‌شده</span>}
                    </div>
                  </div>
                  {item.image_url && <img src={getImageUrl(item.image_url) ?? ""} alt="" style={{ width: 76, height: 58, objectFit: "contain", borderRadius: 8 }} />}
                </div>
                <div className="grid question-bank-options-grid" style={{ gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 8 }}>
                  {item.options.map(option => (
                    <div key={option.id} className="badge" style={{ justifyContent: "flex-start", background: option.is_correct ? "var(--success-soft)" : "var(--surface)", borderColor: option.is_correct ? "var(--success)" : "var(--border)", color: "var(--text)" }}>
                      {option.is_correct ? "✓ " : ""}{option.text}
                    </div>
                  ))}
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button className="btn secondary" onClick={() => editItem(item)} disabled={!item.is_active}>ویرایش</button>
                  <button className="btn secondary" onClick={() => void archiveItem(item)} disabled={!item.is_active}>بایگانی</button>
                  <button className="btn primary bank-add-to-exam" onClick={() => void addItemToExam(item)} disabled={!item.is_active || !targetExamId || targetExam?.status !== "CREATED"}>افزودن به آزمون انتخاب‌شده</button>
                </div>
                {item.is_active && (!targetExamId || targetExam?.status !== "CREATED") && (
                  <small className="muted bank-add-to-exam-hint">برای افزودن، پایین صفحه یک آزمون پیش‌نویس (منتشرنشده) را به‌عنوان آزمون مقصد انتخاب کنید.</small>
                )}
                <div>
                  <button
                    className="btn secondary"
                    type="button"
                    aria-expanded={usageExpandedIds.has(item.id)}
                    onClick={() => void toggleQuestionUsage(item.id)}
                  >
                    {usageLoadingIds.has(item.id) ? "در حال دریافت تاریخچه..." : usageExpandedIds.has(item.id) ? "بستن تاریخچه استفاده" : "مشاهده تاریخچه استفاده"}
                  </button>
                  {usageExpandedIds.has(item.id) && !usageLoadingIds.has(item.id) && (
                    <div className="stack" style={{ marginTop: 10, gap: 8 }}>
                      {(usageByItem[item.id] ?? []).length === 0 ? (
                        <p className="muted" style={{ margin: 0 }}>این سؤال هنوز در هیچ آزمونی استفاده نشده است.</p>
                      ) : (usageByItem[item.id] ?? []).map(usage => (
                        <div key={usage.exam_id} className="badge" style={{ justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                          <span>{usage.exam_title}</span>
                          <small className="muted">
                            {examStatusLabels[usage.exam_status]} · نخستین افزودن: {formatUsageDate(usage.first_added_at)}
                            {usage.question_count > 1 ? ` · ${usage.question_count} نسخه در این آزمون` : ""}
                          </small>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </article>
            ))}
            {!loading && !listLoading && items.length === 0 && <p className="muted">سؤالی با این فیلترها پیدا نشد.</p>}
            {listLoading && items.length > 0 && <p className="muted">در حال به‌روزرسانی فهرست...</p>}
            {!listLoading && hasMoreItems && <button className="btn secondary" type="button" onClick={() => void loadBank(items.length, true)}>نمایش ۵۰ سؤال بعدی</button>}
          </div>
          <div className="field" style={{ maxWidth: 320 }}>
            <label htmlFor="target-exam">آزمون مقصد برای افزودن سؤال از بانک</label>
            <select id="target-exam" value={targetExamId} onChange={e => setTargetExamId(e.target.value)}>
              <option value="">انتخاب آزمون پیش‌نویس</option>
              {exams.filter(exam => exam.status === "CREATED").map(exam => <option key={exam.id} value={exam.id}>{exam.title}</option>)}
            </select>
          </div>
        </section>
        {questionAgentEnabled && <KnowledgeBaseSection />}
      </div>
    </main>
  );
}
