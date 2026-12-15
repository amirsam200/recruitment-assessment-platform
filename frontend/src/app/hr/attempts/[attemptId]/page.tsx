"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api, ApiError, getApiBase, getImageUrl } from "@/lib/api-client";
import type { AttemptDetailOut, AttemptStatus, EventType, HRDecisionValue, RecordingType } from "@/types/api";
import { EVENT_LABELS_FA } from "@/lib/event-labels";
import type { ExamDetail } from "@/types/hr";

function RecordingVideoPlayer({ src }: { src: string }) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [playbackRate, setPlaybackRate] = useState("1");

  function changePlaybackRate(value: string) {
    setPlaybackRate(value);
    if (videoRef.current) videoRef.current.playbackRate = Number(value);
  }

  return (
    <div className="attempt-recording-player">
      <video ref={videoRef} controls preload="metadata" crossOrigin="use-credentials" className="attempt-recording-video" src={src}>
        مرورگر شما از پخش ویدئو پشتیبانی نمی‌کند.
      </video>
      <div className="attempt-recording-speed">
        <label htmlFor={`recording-speed-${src.split("/").pop()}`}>سرعت پخش</label>
        <select id={`recording-speed-${src.split("/").pop()}`} aria-label="سرعت پخش ویدیو" value={playbackRate} onChange={(event) => changePlaybackRate(event.target.value)}>
          <option value="1">۱×</option><option value="1.5">۱٫۵×</option><option value="2">۲×</option>
        </select>
      </div>
    </div>
  );
}

const statuses: Record<AttemptStatus,string> = { NOT_STARTED:"شروع‌نشده", IN_PROGRESS:"در حال انجام", SUBMITTED:"تحویل‌شده", TIMED_OUT:"اتمام زمان", INTERRUPTED:"قطع‌شده", CANCELLED:"لغوشده" };
const events = EVENT_LABELS_FA;
const decisions: Record<HRDecisionValue,string> = { ACCEPT:"تأیید داوطلب", REJECT:"رد داوطلب", NEEDS_REVIEW:"نیازمند بررسی بیشتر" };
const recordingTypes: Record<RecordingType,string> = { CAMERA:"دوربین", SCREEN:"صفحه‌نمایش" };
const recordingStatuses: Record<string,string> = { RECORDING:"در حال ضبط", COMPLETE:"کامل", INCOMPLETE:"ناقص", INTERRUPTED:"قطع‌شده" };
const date = (v:string|null|undefined) => v ? new Intl.DateTimeFormat("fa-IR",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Tehran"}).format(new Date(v)) : "ثبت نشده";
const formatSummaryDates = (value:string) => value.replace(/\b(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):\d{2}\b/g, (_match, year:string, month:string, day:string, hour:string, minute:string) => {
  // The backend timestamp is already Tehran wall time; treat its calendar date as UTC
  // so the browser locale/time zone cannot shift the day before Persian formatting.
  const calendarDate = new Date(Date.UTC(Number(year), Number(month)-1, Number(day)));
  const persianDate = new Intl.DateTimeFormat("fa-IR-u-ca-persian", { dateStyle:"medium", timeZone:"UTC" }).format(calendarDate);
  const persianTime = `${hour}:${minute}`.replace(/[0-9]/g, digit => "۰۱۲۳۴۵۶۷۸۹"[Number(digit)]);
  return `${persianDate}، ساعت ${persianTime}`;
});
const score = (v:string|number|null) => v == null ? "محاسبه نشده" : new Intl.NumberFormat("fa-IR",{maximumFractionDigits:2}).format(Number(v));
const canDecide = (s:AttemptStatus) => ["SUBMITTED","TIMED_OUT","INTERRUPTED"].includes(s);
const statusTone = (s:AttemptStatus) => s==="SUBMITTED" ? "good" : s==="TIMED_OUT"||s==="INTERRUPTED" ? "warn" : s==="IN_PROGRESS" ? "live" : "neutral";

export default function HRAttemptDetailPage() {
  const { attemptId } = useParams<{attemptId:string}>();
  const router = useRouter();
  const currentAttemptId = useRef(attemptId);
  currentAttemptId.current = attemptId;
  const loadSequence = useRef(0);
  const summarySequence = useRef(0);
  const decisionSequence = useRef(0);
  const [detail,setDetail] = useState<AttemptDetailOut|null>(null);
  const [exam,setExam] = useState<ExamDetail|null>(null);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const [saving,setSaving] = useState(false);
  const [decisionError,setDecisionError] = useState("");
  const [aiSummaryLoading,setAiSummaryLoading] = useState(false);
  const [aiSummary,setAiSummary] = useState<string | null>(null);
  const [aiSummaryMessage,setAiSummaryMessage] = useState("");
  const [aiSummaryUnavailable,setAiSummaryUnavailable] = useState(false);

  const load = useCallback(async()=>{
    const requestId = ++loadSequence.current;
    const requestedAttemptId = attemptId;
    setLoading(true);
    setError("");
    setDecisionError("");
    decisionSequence.current += 1;
    setSaving(false);
    setAiSummaryLoading(false);
    setDetail(null);
    setExam(null);
    setAiSummary(null);
    setAiSummaryMessage("");
    setAiSummaryUnavailable(false);
    summarySequence.current += 1;
    try {
      const result = await api.getHRAttemptDetail(requestedAttemptId);
      if (requestId !== loadSequence.current || currentAttemptId.current !== requestedAttemptId) return;
      setDetail(result);
      try {
        const examResult = await api.getExam(result.attempt.exam_id);
        if (requestId === loadSequence.current && currentAttemptId.current === requestedAttemptId) {
          setExam(examResult);
        }
      } catch (examError) {
        if (requestId === loadSequence.current && currentAttemptId.current === requestedAttemptId) {
          if (examError instanceof ApiError && examError.status === 401) {
            router.replace("/login");
            return;
          }
          setExam(null);
        }
      }
    } catch(e) {
      if (requestId !== loadSequence.current || currentAttemptId.current !== requestedAttemptId) return;
      if(e instanceof ApiError && e.status===401){router.replace("/login");return;}
      setError(e instanceof Error ? e.message : "دریافت اطلاعات تلاش ناموفق بود.");
    } finally {
      if (requestId === loadSequence.current && currentAttemptId.current === requestedAttemptId) setLoading(false);
    }
  },[attemptId,router]);
  useEffect(()=>{void load();},[load]);

  async function generateAISummary() {
    const requestId = ++summarySequence.current;
    const requestedAttemptId = attemptId;
    setAiSummaryLoading(true);
    setAiSummary(null);
    setAiSummaryMessage("");
    setAiSummaryUnavailable(false);
    try {
      const result = await api.getAttemptAISummary(requestedAttemptId);
      if (requestId !== summarySequence.current || currentAttemptId.current !== requestedAttemptId) return;
      if (result.available && result.summary) {
        setAiSummary(result.summary);
      } else {
        setAiSummaryUnavailable(true);
        setAiSummaryMessage(result.reason || "تهیه خلاصه انجام نشد؛ فهرست خام رخدادها را بررسی کنید.");
      }
    } catch (e) {
      if (requestId !== summarySequence.current || currentAttemptId.current !== requestedAttemptId) return;
      if (e instanceof ApiError && e.status === 401) {
        router.replace("/login");
        return;
      }
      setAiSummaryUnavailable(true);
      setAiSummaryMessage(e instanceof Error ? e.message : "تولید خلاصه تحلیلی رخدادها ناموفق بود.");
    } finally {
      if (requestId === summarySequence.current && currentAttemptId.current === requestedAttemptId) {
        setAiSummaryLoading(false);
      }
    }
  }

  async function decide(value:HRDecisionValue) {
    if(!detail || !canDecide(detail.attempt.status)) return;
    if(!window.confirm(`آیا از ثبت تصمیم «${decisions[value]}» اطمینان دارید؟`)) return;
    const requestedAttemptId = attemptId;
    const requestId = ++decisionSequence.current;
    setSaving(true); setDecisionError("");
    try {
      await api.setHRDecision(requestedAttemptId,{decision:value});
      if (currentAttemptId.current === requestedAttemptId && decisionSequence.current === requestId) await load();
    }
    catch(e){
      if (currentAttemptId.current !== requestedAttemptId || decisionSequence.current !== requestId) return;
      if(e instanceof ApiError && e.status===401){router.replace("/login");return;}
      setDecisionError(e instanceof Error?e.message:"ثبت تصمیم ناموفق بود.");
    }
    finally{
      if (currentAttemptId.current === requestedAttemptId && decisionSequence.current === requestId) setSaving(false);
    }
  }

  if(loading) return <div className="attempt-loading"><span className="hr-loading-dot"/><p>در حال دریافت اطلاعات تلاش داوطلب...</p></div>;
  if(error || !detail) return <div className="attempt-error card stack"><p className="error">{error || "اطلاعات تلاش پیدا نشد."}</p><div className="row"><button className="btn secondary" onClick={()=>router.back()}>بازگشت</button><button className="btn primary" onClick={()=>void load()}>تلاش مجدد</button></div></div>;

  const a=detail.attempt, c=detail.candidate, apiBase=getApiBase();
  const answeredCount=detail.answers.length;
  const completeRecordings=detail.recordings.filter(r=>r.is_complete).length;
  const decision=detail.decision?.decision;
  return <div className="attempt-review-page stack">
    <div className="attempt-page-toolbar">
      <button className="btn secondary" onClick={()=>router.push(`/hr/exams/${a.exam_id}`)}><span aria-hidden="true">→</span> بازگشت به آزمون</button>
      <button className="btn secondary" onClick={()=>void load()} disabled={loading}><span aria-hidden="true">↻</span> به‌روزرسانی اطلاعات</button>
    </div>

    <section className="card attempt-hero-card">
      <div className="attempt-hero-main">
        <div className="attempt-person">
          <div className="attempt-person-avatar" aria-hidden="true">{c.first_name.slice(0,1)||"؟"}</div>
          <div className="attempt-person-copy">
            <span className="eyebrow">پرونده ارزیابی داوطلب</span>
            <h1>{c.first_name} {c.last_name}</h1>
            <p>{exam?.title || "آزمون"}</p>
          </div>
        </div>
        <span className={`attempt-status-badge ${statusTone(a.status)}`}><i/> {statuses[a.status]}</span>
      </div>
      <div className="attempt-contact-grid">
        <div className="attempt-contact-item"><span>ایمیل</span><strong dir="ltr">{c.email || "ثبت نشده"}</strong></div>
        <div className="attempt-contact-item"><span>شماره تماس</span><strong dir="ltr">{c.phone || "ثبت نشده"}</strong></div>
        <div className="attempt-contact-item"><span>زمان شروع</span><strong>{date(a.started_at)}</strong></div>
        <div className="attempt-contact-item"><span>زمان پایان</span><strong>{date(a.finished_at)}</strong></div>
        <div className="attempt-contact-item"><span>مهلت آزمون</span><strong>{date(a.deadline_at)}</strong></div>
      </div>
    </section>

    <section className="attempt-metric-grid">
      <article className="attempt-metric-card score-metric">
        <span className="attempt-metric-icon">◎</span>
        <div><span>نمره کسب‌شده</span><strong>{score(a.score)} <small>/ {score(a.max_score)}</small></strong></div>
      </article>
      <article className="attempt-metric-card">
        <span className="attempt-metric-icon">☷</span>
        <div><span>پاسخ‌های ثبت‌شده</span><strong>{score(answeredCount)} <small>/ {score(exam?.questions.length ?? 0)}</small></strong></div>
      </article>
      <article className="attempt-metric-card">
        <span className="attempt-metric-icon">◉</span>
        <div><span>رویدادهای نظارتی</span><strong>{score(detail.events.length)}</strong></div>
      </article>
      <article className="attempt-metric-card">
        <span className="attempt-metric-icon">▣</span>
        <div><span>فایل‌های ضبط کامل</span><strong>{score(completeRecordings)} <small>/ {score(detail.recordings.length)}</small></strong></div>
      </article>
    </section>

    <section className="card attempt-section-card">
      <div className="attempt-section-heading">
        <div><span className="eyebrow">ارزیابی پاسخ‌ها</span><h2>پاسخ‌های داوطلب</h2><p>مقایسه پاسخ انتخاب‌شده با گزینه صحیح هر سؤال</p></div>
        <span className="attempt-section-count">{score(exam?.questions.length ?? 0)} سؤال</span>
      </div>
      {!exam ? <p className="muted">اطلاعات سؤالات آزمون دریافت نشده است.</p> : exam.questions.length===0 ? <p className="muted">این آزمون سؤالی ندارد.</p> : <div className="attempt-question-list">{exam.questions.map((q,i)=>{
        const answer=detail.answers.find(x=>x.question_id===q.id);
        const selected=answer ? q.options.find(o=>o.id===answer.option_id) : null;
        const isCorrect=!!answer && answer.option_id===q.correct_option_id;
        return <article key={q.id} className="attempt-question-card">
          <div className="attempt-question-heading">
            <div className="attempt-question-number"><span>سؤال</span><strong>{(i+1).toLocaleString("fa-IR")}</strong></div>
            <span className="attempt-question-score">بارم سؤال: {score(q.score)}</span>
            <span className={`attempt-answer-state ${!answer?"unanswered":isCorrect?"correct":"incorrect"}`}>{!answer?"بدون پاسخ":isCorrect?"پاسخ صحیح":"پاسخ نادرست"}</span>
          </div>
          <p className="attempt-question-text">{q.text}</p>
          {q.image_url && <img src={getImageUrl(q.image_url)||""} alt={`تصویر سؤال ${i+1}`} className="attempt-question-image"/>}
          <div className="attempt-option-list">{q.options.slice().sort((x,y)=>x.display_order-y.display_order).map((o)=>{
            const chosen=answer?.option_id===o.id, right=q.correct_option_id===o.id;
            return <div key={o.id} className={`attempt-option ${right?"right":chosen?"chosen":""}`}>
              <div className="attempt-option-copy"><span className="attempt-option-marker">{right?"✓":chosen?"●":"○"}</span><span>{o.text}</span><div className="attempt-option-labels">{chosen&&<b className="chosen-label">انتخاب داوطلب</b>}{right&&<b className="right-label">گزینه صحیح</b>}</div></div>
              {o.image_url&&<img src={getImageUrl(o.image_url)||""} alt="تصویر گزینه" className="attempt-option-image"/>}
            </div>;
          })}</div>
          <div className="attempt-selected-answer"><span>پاسخ ثبت‌شده داوطلب</span><strong>{selected?.text || "بدون پاسخ"}</strong></div>
          {!q.correct_option_id&&<p className="muted">گزینه صحیح برای این سؤال در اطلاعات آزمون موجود نیست.</p>}
        </article>;
      })}</div>}
    </section>

    <section className="card attempt-section-card">
      <div className="attempt-section-heading">
        <div><span className="eyebrow">گزارش نظارتی</span><h2>رویدادهای ثبت‌شده</h2><p>فعالیت‌ها و تغییر وضعیت‌های ثبت‌شده در طول آزمون</p></div>
        <span className="attempt-section-count">{score(detail.events.length)} رویداد</span>
      </div>
      <div className="ai-summary-panel">
        <div className="ai-summary-toolbar">
          <p className="muted">خلاصه به‌صورت خودکار و بر اساس نوع، زمان و مدت رخدادها تهیه می‌شود. رخدادها به‌تنهایی اثبات تخلف نیستند.</p>
          <button className="btn secondary" onClick={() => void generateAISummary()} disabled={aiSummaryLoading || detail.events.length === 0}>
            {aiSummaryLoading ? "در حال تحلیل رخدادها..." : aiSummary ? "تهیه دوباره خلاصه" : "تهیه خلاصه تحلیلی"}
          </button>
        </div>
        {aiSummary && <div className="ai-summary-result" role="status"><strong>خلاصه تحلیلی رخدادها</strong><p>{formatSummaryDates(aiSummary)}</p><small>این خلاصه ابزار کمکی برای بازبینی است و جایگزین ارزیابی انسانی نیست.</small></div>}
        {aiSummaryUnavailable && <div className="warning" role="status"><strong>تهیه خلاصه انجام نشد</strong><p>{aiSummaryMessage}</p><small>می‌توانید فهرست رخدادهای ثبت‌شده در ادامه را بررسی کنید.</small></div>}
      </div>
      {detail.events.length===0?<div className="attempt-empty"><span>✓</span><strong>رویدادی ثبت نشده است</strong><p>برای این تلاش، رویداد نظارتی‌ای دریافت نشده است.</p></div>:<div className="attempt-event-list">{detail.events.map(e=><article key={e.id} className="attempt-event-row">
        <span className="attempt-event-marker"/>
        <div className="attempt-event-content">
          <div className="attempt-event-top"><strong>{e.type === "PERSON_NOT_DETECTED" && e.metadata?.condition === "IMAGE_QUALITY_WARNING" ? "هشدار کیفیت تصویر" : events[e.type]||e.type}</strong><time>{date(e.started_at)}</time></div>
          {e.type === "PERSON_NOT_DETECTED" && e.metadata?.condition === "DARK_OR_OBSCURED" && <span className="attempt-event-duration">احتمال پوشیدگی یا تاریکی تصویر</span>}
          {e.duration_ms!==null&&<span className="attempt-event-duration">مدت رویداد: {score(e.duration_ms/1000)} ثانیه</span>}
          {e.metadata&&Object.keys(e.metadata).length>0&&<details className="attempt-event-details"><summary>مشاهده جزئیات فنی</summary><pre>{JSON.stringify(e.metadata,null,2)}</pre></details>}
        </div>
      </article>)}</div>}
    </section>

    <section className="card attempt-section-card">
      <div className="attempt-section-heading">
        <div><span className="eyebrow">مستندات تصویری</span><h2>فایل‌های ضبط‌شده</h2><p>بازبینی تصویر دوربین و اشتراک صفحه در بخش‌های مختلف آزمون</p></div>
        <span className="attempt-section-count">{score(detail.recordings.length)} فایل</span>
      </div>
      {detail.recordings.length===0?<div className="attempt-empty"><span>▣</span><strong>فایلی برای این تلاش ثبت نشده است</strong><p>ضبطی برای این داوطلب در دسترس نیست.</p></div>:<div className="attempt-recording-grid">{detail.recordings.map(r=><article key={r.id} className="attempt-recording-card">
        <div className="attempt-recording-heading">
          <div><span className="attempt-recording-type">{r.type==="CAMERA"?"◉":"▣"}</span><strong>{recordingTypes[r.type]}</strong><span className="attempt-recording-segment">بخش {r.segment_no.toLocaleString("fa-IR")}</span></div>
          <span className={`attempt-recording-status ${r.is_complete?"complete":"incomplete"}`}>{recordingStatuses[r.status]||r.status}</span>
        </div>
        {r.is_complete ? <RecordingVideoPlayer src={`${apiBase}/hr/recordings/${encodeURIComponent(r.id)}/file`} /> : <div className="attempt-recording-unavailable"><span>!</span><strong>این بخش ضبط کامل و قابل پخش نیست</strong></div>}
        <div className="attempt-recording-dates"><div><span>شروع ضبط</span><strong>{date(r.started_at)}</strong></div><div><span>پایان ضبط</span><strong>{date(r.ended_at)}</strong></div></div>
      </article>)}</div>}
    </section>

    <section className="card attempt-decision-card">
      <div className="attempt-section-heading">
        <div><span className="eyebrow">جمع‌بندی منابع انسانی</span><h2>تصمیم نهایی HR</h2><p>نتیجه بررسی پرونده داوطلب را ثبت کنید</p></div>
        {decision&&<span className={`attempt-decision-current ${decision.toLowerCase()}`}>{decisions[decision]}</span>}
      </div>
      {detail.decision?<div className="attempt-decision-history"><span className="attempt-decision-check">✓</span><div><strong>{decisions[detail.decision.decision]}</strong><p>آخرین تغییر تصمیم: {date(detail.decision.decided_at)}</p></div></div>:<div className="attempt-no-decision"><span>◎</span><div><strong>هنوز تصمیمی ثبت نشده است</strong><p>پس از بررسی پاسخ‌ها و شواهد، یکی از تصمیم‌های زیر را انتخاب کنید.</p></div></div>}
      {!canDecide(a.status)&&<p className="attempt-decision-note">ثبت تصمیم فقط پس از تحویل آزمون، اتمام زمان یا قطع‌شدن تلاش امکان‌پذیر است.</p>}
      {decisionError&&<p className="error">{decisionError}</p>}
      {canDecide(a.status)&&<div className="attempt-decision-actions">
        <button className="attempt-decision-button accept" disabled={saving} onClick={()=>void decide("ACCEPT")}>{saving?"در حال ثبت...":"تأیید داوطلب"}</button>
        <button className="attempt-decision-button review" disabled={saving} onClick={()=>void decide("NEEDS_REVIEW")}>{saving?"در حال ثبت...":"نیازمند بررسی بیشتر"}</button>
        <button className="attempt-decision-button reject" disabled={saving} onClick={()=>void decide("REJECT")}>{saving?"در حال ثبت...":"رد داوطلب"}</button>
      </div>}
    </section>
  </div>;
}
