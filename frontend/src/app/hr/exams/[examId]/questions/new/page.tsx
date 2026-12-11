
"use client";

import { FormEvent, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api, ApiError, getImageUrl } from "@/lib/api-client";
import type { QuestionCreate } from "@/types/hr";
import { BrandLogo } from "@/components/brand-logo";

export default function NewQuestionPage() {
  const params = useParams<{ examId: string }>();
  const examId = params.examId;
  const router = useRouter();

  const [text, setText] = useState("");
  const [imageUrl, setImageUrl] = useState("");
  const [score, setScore] = useState("1");
  const [options, setOptions] = useState(["", ""]);
  const [correctIndex, setCorrectIndex] = useState(0);
  const [optionImageUrls, setOptionImageUrls] = useState<(string | null)[]>([
  null,
  null,
]);

const [questionImageUploading, setQuestionImageUploading] = useState(false);
const [optionImageUploading, setOptionImageUploading] = useState<boolean[]>([
  false,
  false,
]);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  function updateOption(index: number, value: string) {
    setOptions((current) =>
      current.map((option, i) => (i === index ? value : option))
    );
  }

    async function uploadQuestionImage(file: File) {
    if (!file) return;

    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setError("فرمت تصویر باید JPG، PNG یا WebP باشد.");
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setError("حجم تصویر نباید بیشتر از ۵ مگابایت باشد.");
      return;
    }

    setError("");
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
    if (!file) return;

    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setError("فرمت تصویر باید JPG، PNG یا WebP باشد.");
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setError("حجم تصویر نباید بیشتر از ۵ مگابایت باشد.");
      return;
    }

    setError("");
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

  function addOption() {
    if (options.length >= 6) return;

    setOptions((current) => [...current, ""]);
    setOptionImageUrls((current) => [...current, null]);
    setOptionImageUploading((current) => [...current, false]);
  }

  function removeOption(index: number) {
    if (options.length <= 2) return;

    setOptions((current) => current.filter((_, i) => i !== index));
    setOptionImageUrls((current) => current.filter((_, i) => i !== index));
    setOptionImageUploading((current) => current.filter((_, i) => i !== index));

    setCorrectIndex((current) => {
      if (current === index) return 0;
      if (current > index) return current - 1;
      return current;
    });
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (questionImageUploading || optionImageUploading.some(Boolean)) {
      setError("لطفاً تا پایان بارگذاری تصاویر صبر کنید.");
      return;
    }

    const normalizedText = text.trim();
    const normalizedOptions = options.map((option) => option.trim());
    const scoreValue = Number(score);

    if (!normalizedText) {
      setError("متن سؤال را وارد کنید.");
      return;
    }

    if (
      !Number.isFinite(scoreValue) ||
      scoreValue <= 0
    ) {
      setError("امتیاز سؤال باید عددی مثبت باشد.");
      return;
    }

    if (
      normalizedOptions.some((option) => !option)
    ) {
      setError("متن تمام گزینه‌ها را تکمیل کنید.");
      return;
    }

    if (new Set(normalizedOptions).size !== normalizedOptions.length) {
      setError("گزینه‌های تکراری مجاز نیستند.");
      return;
    }

    const payload: QuestionCreate = {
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

    setLoading(true);

    try {
      await api.createQuestion(examId, payload);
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
          : "ثبت سؤال با مشکل مواجه شد. لطفاً دوباره تلاش کنید."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="page admin-form-page">
      <div className="container admin-form-container">
        <div className="card stack admin-form-card">
          <div className="admin-form-topbar"><BrandLogo /><button type="button" className="btn secondary" onClick={() => router.push(`/hr/exams/${examId}`)}>بازگشت به آزمون</button></div><section className="admin-form-hero"><div className="admin-form-hero-mark">✎</div><div><span className="eyebrow">طراحی محتوای آزمون</span><h1>افزودن سؤال جدید</h1><p>متن، بارم، گزینه‌ها و پاسخ صحیح را در این بخش تنظیم کنید.</p></div><span className="admin-form-step">محتوای آزمون</span></section>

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
                disabled={loading}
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
              <label htmlFor="questionImage">تصویر سؤال (اختیاری)</label>

              <input
                id="questionImage"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                disabled={loading || questionImageUploading}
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
                    disabled={loading || questionImageUploading}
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
                disabled={loading}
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
                  disabled={
                    loading ||
                    options.length >= 6 ||
                    optionImageUploading.some(Boolean)
                  }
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
                      disabled={
                        loading ||
                        options.length <= 2 ||
                        optionImageUploading.some(Boolean)
                      }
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
                    disabled={loading}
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
                      disabled={loading || optionImageUploading[index]}
                      onChange={(event) => {
                        const file = event.target.files?.[0];
                        if (file) void uploadOptionImage(index, file);
                        event.target.value = "";
                      }}
                    />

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
                          disabled={loading || optionImageUploading[index]}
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
                      cursor: "pointer",
                    }}
                  >
                    <input
                      type="radio"
                      name="correctOption"
                      checked={correctIndex === index}
                      onChange={() => setCorrectIndex(index)}
                      disabled={loading}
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
                disabled={loading}
              >
                {loading ? "در حال ثبت سؤال..." : "ثبت سؤال"}
              </button>

              <button
                type="button"
                className="btn secondary"
                onClick={() => router.push(`/hr/exams/${examId}`)}
                disabled={loading}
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
