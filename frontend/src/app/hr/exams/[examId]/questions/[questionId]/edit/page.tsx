
"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useParams, useRouter } from "next/navigation";
import { api, ApiError, getImageUrl } from "@/lib/api-client";
import type { ExamDetail, Question, QuestionUpdate } from "@/types/hr";
import { BrandLogo } from "@/components/brand-logo";

export default function EditQuestionPage() {
  const params = useParams<{
    examId: string;
    questionId: string;
  }>();

  const router = useRouter();
  const examId = params.examId;
  const questionId = params.questionId;

  const [exam, setExam] = useState<ExamDetail | null>(null);
  const [question, setQuestion] = useState<Question | null>(null);

  const [text, setText] = useState("");
  const [imageUrl, setImageUrl] = useState("");
  const [score, setScore] = useState("1");
  const [options, setOptions] = useState<string[]>(["", ""]);
  const [correctIndex, setCorrectIndex] = useState(0);
  const [optionImageUrls, setOptionImageUrls] = useState<
    (string | null)[]
  >([null, null]);

  const [questionImageUploading, setQuestionImageUploading] =
    useState(false);

  const [optionImageUploading, setOptionImageUploading] =
    useState<boolean[]>([false, false]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    async function loadQuestion() {
      try {
        const examData = await api.getExam(examId);

        const selectedQuestion = examData.questions.find(
          (item: Question) => item.id === questionId
        );

        if (!selectedQuestion) {
          setError("سؤال موردنظر در این آزمون پیدا نشد.");
          return;
        }

        setExam(examData);
        setQuestion(selectedQuestion);
        setText(selectedQuestion.text);
        setImageUrl(selectedQuestion.image_url ?? "");
        setScore(String(selectedQuestion.score));
        setOptions(
          selectedQuestion.options.map((option) => option.text)
        );
        setOptionImageUrls(
          selectedQuestion.options.map((option) => option.image_url ?? null)
        );

        setOptionImageUploading(
          selectedQuestion.options.map(() => false)
        );

        const index = selectedQuestion.options.findIndex(
          (option) => option.id === selectedQuestion.correct_option_id
        );

        setCorrectIndex(index >= 0 ? index : 0);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
          return;
        }

        setError(
          err instanceof Error
            ? err.message
            : "خطا در دریافت اطلاعات سؤال."
        );
      } finally {
        setLoading(false);
      }
    }

    loadQuestion();
  }, [examId, questionId, router]);

  async function uploadQuestionImage(file: File) {
    setError("");

    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setError("فرمت تصویر باید JPG، PNG یا WebP باشد.");
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setError("حجم تصویر نباید بیشتر از ۵ مگابایت باشد.");
      return;
    }

    setQuestionImageUploading(true);

    try {
      const result = await api.uploadImage(file);
      setImageUrl(result.image_url);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "بارگذاری تصویر سؤال ناموفق بود."
      );
    } finally {
      setQuestionImageUploading(false);
    }
  }

  async function uploadOptionImage(index: number, file: File) {
    setError("");

    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setError("فرمت تصویر باید JPG، PNG یا WebP باشد.");
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setError("حجم تصویر نباید بیشتر از ۵ مگابایت باشد.");
      return;
    }

    setOptionImageUploading((current) =>
      current.map((value, i) => (i === index ? true : value))
    );

    try {
      const result = await api.uploadImage(file);

      setOptionImageUrls((current) =>
        current.map((url, i) => (i === index ? result.image_url : url))
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "بارگذاری تصویر گزینه ناموفق بود."
      );
    } finally {
      setOptionImageUploading((current) =>
        current.map((value, i) => (i === index ? false : value))
      );
    }
  }

  function removeQuestionImage() {
    setImageUrl("");
  }

  function removeOptionImage(index: number) {
    setOptionImageUrls((current) =>
      current.map((url, i) => (i === index ? null : url))
    );
  }

  function updateOption(index: number, value: string) {
    setOptions((current) =>
      current.map((option, i) => (i === index ? value : option))
    );
  }

  function addOption() {
    if (options.length >= 6) return;

    setOptions((current) => [...current, ""]);

    setOptionImageUrls((current) => [...current, null]);

    setOptionImageUploading((current) => [...current, false]);
  }

  function removeOption(index: number) {
    if (options.length <= 2) return;

    setOptions((current) => current.filter((_, i) => i !== index));

    setOptionImageUrls((current) =>
      current.filter((_, i) => i !== index)
    );

    setOptionImageUploading((current) =>
      current.filter((_, i) => i !== index)
    );

    setCorrectIndex((current) => {
      if (current === index) return 0;
      if (current > index) return current - 1;
      return current;
    });
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");

    if (
      questionImageUploading ||
      optionImageUploading.some((uploading) => uploading)
    ) {
      setError("لطفاً تا پایان بارگذاری تصاویر صبر کنید.");
      return;
    }

    const normalizedText = text.trim();
    const normalizedOptions = options.map((option) => option.trim());
    const scoreValue = Number(score);

    if (!normalizedText) {
      setError("متن سؤال الزامی است.");
      return;
    }

    if (!Number.isFinite(scoreValue) || scoreValue <= 0) {
      setError("امتیاز سؤال باید عددی بزرگ‌تر از صفر باشد.");
      return;
    }

    if (
      normalizedOptions.some((option) => !option) ||
      new Set(normalizedOptions).size !== normalizedOptions.length
    ) {
      setError("همه گزینه‌ها باید تکمیل و غیرتکراری باشند.");
      return;
    }

    if (correctIndex < 0 || correctIndex >= normalizedOptions.length) {
      setError("لطفاً پاسخ صحیح را مشخص کنید.");
      return;
    }

    const payload: QuestionUpdate = {
      text: normalizedText,
      image_url: imageUrl.trim() || null,
      score: scoreValue,
      options: normalizedOptions.map((option, index) => ({
        text: option,
        image_url: optionImageUrls[index],
        display_order: index + 1,
      })),
      correct_option_index: correctIndex,
    };

    setSaving(true);

    try {
      await api.updateQuestion(questionId, payload);
      router.replace(`/hr/exams/${examId}`);
      router.refresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }

      setError(
        err instanceof ApiError
          ? err.message
          : "ذخیره تغییرات سؤال با مشکل مواجه شد."
      );
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="page">
        <div className="container">
          <div className="card">
            <p className="muted">در حال دریافت اطلاعات سؤال...</p>
          </div>
        </div>
      </div>
    );
  }

  if (error && !question) {
    return (
      <div className="page">
        <div className="container">
          <div className="card stack">
            <div className="error" role="alert">
              {error}
            </div>

            <div className="actions">
              <button
                type="button"
                className="btn secondary"
                onClick={() => router.push(`/hr/exams/${examId}`)}
              >
                بازگشت به آزمون
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (!question || !exam) return null;

  if (exam.status !== "CREATED") {
    return (
      <div className="page">
        <div className="container">
          <div className="card stack">
            <h1 className="title">ویرایش سؤال امکان‌پذیر نیست</h1>

            <p className="muted">
              فقط سؤال‌های آزمون‌های پیش‌نویس قابل ویرایش هستند.
            </p>

            <div className="actions">
              <button
                type="button"
                className="btn secondary"
                onClick={() => router.push(`/hr/exams/${examId}`)}
              >
                بازگشت به آزمون
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <main className="page admin-form-page">
      <div className="container admin-form-container">
        <div className="card stack admin-form-card">
          <div className="admin-form-topbar"><BrandLogo /><button type="button" className="btn secondary" onClick={() => router.push(`/hr/exams/${examId}`)}>بازگشت به آزمون</button></div><section className="admin-form-hero"><div className="admin-form-hero-mark">✎</div><div><span className="eyebrow">طراحی محتوای آزمون</span><h1>ویرایش سؤال</h1><p>آزمون: {exam.title}</p><p>متن، بارم، گزینه‌ها و پاسخ صحیح را در این بخش تنظیم کنید.</p></div><span className="admin-form-step">ویرایش محتوا</span></section>

          <form onSubmit={handleSubmit} className="stack admin-form">
            <div className="field admin-form-field">
              <label htmlFor="questionText">متن سؤال</label>
              <textarea
                id="questionText"
                value={text}
                onChange={(event) => setText(event.target.value)}
                rows={4}
                placeholder="متن سؤال را وارد کنید..."
                required
                disabled={saving}
                style={{
                  border: "1px solid var(--border)",
                  borderRadius: 10,
                  padding: 12,
                  font: "inherit",
                  resize: "vertical",
                }}
              />
            </div>

            <div className="field admin-form-field">
              <label htmlFor="questionImage">
                تصویر سؤال (اختیاری)
              </label>

              <input
                id="questionImage"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                disabled={saving || questionImageUploading}
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) void uploadQuestionImage(file);
                  event.target.value = "";
                }}
              />

              <p className="muted" style={{ fontSize: 13 }}>
                فرمت‌های JPG، PNG و WebP، حداکثر ۵ مگابایت
              </p>

              {questionImageUploading && (
                <p className="muted">در حال بارگذاری تصویر...</p>
              )}

              {imageUrl && (
                <div className="notice stack admin-option-card" style={{ gap: 10 }}>
                  <img
                    src={getImageUrl(imageUrl) ?? ""}
                    alt="پیش‌نمایش تصویر سؤال"
                    style={{
                      maxWidth: "100%",
                      maxHeight: 260,
                      objectFit: "contain",
                      borderRadius: 10,
                    }}
                  />

                  <button
                    type="button"
                    className="btn secondary"
                    onClick={removeQuestionImage}
                    disabled={saving || questionImageUploading}
                  >
                    حذف تصویر سؤال
                  </button>
                </div>
              )}
            </div>

            <div className="field admin-form-field">
              <label htmlFor="score">امتیاز سؤال</label>
              <input
                id="score"
                type="number"
                min="0.01"
                step="any"
                value={score}
                onChange={(event) => setScore(event.target.value)}
                required
                disabled={saving}
              />
            </div>

            <div className="stack admin-options-section">
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 12,
                }}
              >
                <div>
                  <h3 style={{ margin: 0 }}>گزینه‌های پاسخ</h3>
                  <p className="muted" style={{ fontSize: 13 }}>
                    حداقل ۲ و حداکثر ۶ گزینه
                  </p>
                </div>

                <button
                  type="button"
                  className="btn secondary"
                  onClick={addOption}
                  disabled={saving || options.length >= 6}
                >
                  افزودن گزینه
                </button>
              </div>

              {options.map((option, index) => (
                <div
                  key={index}
                  className="notice stack admin-option-card"
                  style={{ gap: 10 }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 12,
                    }}
                  >
                    <strong>گزینه {index + 1}</strong>

                    <button
                      type="button"
                      className="btn secondary"
                      onClick={() => removeOption(index)}
                      disabled={saving || options.length <= 2}
                    >
                      حذف گزینه
                    </button>
                  </div>

                  <input
                    type="text"
                    value={option}
                    onChange={(event) =>
                      updateOption(index, event.target.value)
                    }
                    placeholder={`متن گزینه ${index + 1}`}
                    required
                    disabled={saving}
                    style={{
                      width: "100%",
                      border: "1px solid var(--border)",
                      borderRadius: 10,
                      padding: 12,
                    }}
                  />

                  <div className="field admin-form-field">
                    <label htmlFor={`optionImage-${index}`}>
                      تصویر گزینه {index + 1} (اختیاری)
                    </label>

                    <input
                      id={`optionImage-${index}`}
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      disabled={saving || optionImageUploading[index]}
                      onChange={(event) => {
                        const file = event.target.files?.[0];
                        if (file) void uploadOptionImage(index, file);
                        event.target.value = "";
                      }}
                    />

                    <p className="muted" style={{ fontSize: 13 }}>
                      فرمت‌های JPG، PNG و WebP، حداکثر ۵ مگابایت
                    </p>

                    {optionImageUploading[index] && (
                      <p className="muted">در حال بارگذاری تصویر...</p>
                    )}

                    {optionImageUrls[index] && (
                      <div className="stack" style={{ gap: 8 }}>
                        <img
                          src={getImageUrl(optionImageUrls[index]) ?? ""}
                          alt={`پیش‌نمایش تصویر گزینه ${index + 1}`}
                          style={{
                            maxWidth: "100%",
                            maxHeight: 180,
                            objectFit: "contain",
                            borderRadius: 10,
                          }}
                        />

                        <button
                          type="button"
                          className="btn secondary"
                          onClick={() => removeOptionImage(index)}
                          disabled={saving || optionImageUploading[index]}
                        >
                          حذف تصویر گزینه
                        </button>
                      </div>
                    )}
                  </div>

                  <label
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                      cursor: saving ? "not-allowed" : "pointer",
                    }}
                  >
                    <input
                      type="radio"
                      name="correctOption"
                      checked={correctIndex === index}
                      onChange={() => setCorrectIndex(index)}
                      disabled={saving}
                    />
                    پاسخ صحیح
                  </label>
                </div>
              ))}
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
                disabled={
                  saving ||
                  questionImageUploading ||
                  optionImageUploading.some((uploading) => uploading)
                }
              >
                {saving ? "در حال ذخیره تغییرات..." : "ذخیره تغییرات"}
              </button>

              <button
                type="button"
                className="btn secondary"
                onClick={() => router.push(`/hr/exams/${examId}`)}
                disabled={saving}
              >
                انصراف
              </button>
            </div>
          </form>
        </div>
      </div>
    </main>
  );
}
