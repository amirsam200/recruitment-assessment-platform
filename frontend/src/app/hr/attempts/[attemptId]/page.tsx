"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api, ApiError, getApiBase, getImageUrl } from "@/lib/api-client";
import type { AttemptDetailOut, AttemptStatus, EventType, HRDecisionValue, RecordingType } from "@/types/api";
import type { ExamDetail } from "@/types/hr";

const statuses: Record<AttemptStatus,string> = { NOT_STARTED:"شروع‌نشده", IN_PROGRESS:"در حال انجام", SUBMITTED:"تحویل‌شده", TIMED_OUT:"اتمام زمان", INTERRUPTED:"قطع‌شده", CANCELLED:"لغوشده" };
const events: Record<EventType,string> = { TAB_HIDDEN:"خروج از تب آزمون",TAB_VISIBLE:"بازگشت به تب آزمون",COPY:"کپی متن",PASTE:"چسباندن متن",CUT:"برش متن",IDLE_STARTED:"شروع عدم فعالیت",IDLE_ENDED:"پایان عدم فعالیت",FULLSCREEN_EXIT:"خروج از تمام‌صفحه",CAMERA_INTERRUPTED:"قطع دوربین",SCREEN_INTERRUPTED:"قطع اشتراک صفحه",RECORDING_RESUMED:"ازسرگیری ضبط",NETWORK_OFFLINE:"قطع شبکه",NETWORK_ONLINE:"اتصال مجدد شبکه" };
const decisions: Record<HRDecisionValue,string> = { ACCEPT:"تأیید داوطلب", REJECT:"رد داوطلب", NEEDS_REVIEW:"نیازمند بررسی بیشتر" };
const recordingTypes: Record<RecordingType,string> = { CAMERA:"دوربین", SCREEN:"صفحه‌نمایش" };
const recordingStatuses: Record<string,string> = { RECORDING:"در حال ضبط", COMPLETE:"کامل", INCOMPLETE:"ناقص", INTERRUPTED:"قطع‌شده" };
const date = (v:string|null|undefined) => v ? new Intl.DateTimeFormat("fa-IR",{dateStyle:"medium",timeStyle:"short"}).format(new Date(v)) : "ثبت نشده";
const score = (v:string|number|null) => v == null ? "محاسبه نشده" : new Intl.NumberFormat("fa-IR",{maximumFractionDigits:2}).format(Number(v));
const canDecide = (s:AttemptStatus) => ["SUBMITTED","TIMED_OUT","INTERRUPTED"].includes(s);

export default function HRAttemptDetailPage() {
  const { attemptId } = useParams<{attemptId:string}>();
  const router = useRouter();
  const [detail,setDetail] = useState<AttemptDetailOut|null>(null);
  const [exam,setExam] = useState<ExamDetail|null>(null);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const [saving,setSaving] = useState(false);
  const [decisionError,setDecisionError] = useState("");

  const load = useCallback(async()=>{
    setLoading(true); setError("");
    try {
      const result = await api.getHRAttemptDetail(attemptId);
      setDetail(result);
      setExam(await api.getExam(result.attempt.exam_id));
    } catch(e) {
      if(e instanceof ApiError && e.status===401){router.replace("/login");return;}
      setError(e instanceof Error ? e.message : "دریافت اطلاعات تلاش ناموفق بود.");
    } finally {setLoading(false);}
  },[attemptId,router]);
  useEffect(()=>{void load();},[load]);

  async function decide(value:HRDecisionValue) {
    if(!detail || !canDecide(detail.attempt.status)) return;
    if(!window.confirm(`آیا از ثبت تصمیم «${decisions[value]}» اطمینان دارید؟`)) return;
    setSaving(true); setDecisionError("");
    try { await api.setHRDecision(attemptId,{decision:value}); await load(); }
    catch(e){if(e instanceof ApiError && e.status===401){router.replace("/login");return;} setDecisionError(e instanceof Error?e.message:"ثبت تصمیم ناموفق بود.");}
    finally{setSaving(false);}
  }

  if(loading) return <main className="container"><p>در حال دریافت اطلاعات تلاش داوطلب...</p></main>;
  if(error || !detail) return <main className="container"><div className="card stack"><p className="error">{error || "اطلاعات تلاش پیدا نشد."}</p><div className="row"><button className="button" onClick={()=>router.back()}>بازگشت</button><button className="button" onClick={()=>void load()}>تلاش مجدد</button></div></div></main>;

  const a=detail.attempt, c=detail.candidate, apiBase=getApiBase();
  return <main className="container stack">
    <div className="row" style={{justifyContent:"space-between",flexWrap:"wrap"}}><button className="button" onClick={()=>router.push(`/hr/exams/${a.exam_id}`)}>بازگشت به آزمون</button><button className="button" onClick={()=>void load()} disabled={loading}>به‌روزرسانی اطلاعات</button></div>
    <section className="card stack">
      <div><h1>جزئیات تلاش داوطلب</h1><p className="muted">{exam?.title || "آزمون"}</p></div>
      <div className="row" style={{flexWrap:"wrap"}}><div><strong>نام داوطلب: </strong>{c.first_name} {c.last_name}</div><div><strong>وضعیت: </strong>{statuses[a.status]}</div></div>
      <div className="row" style={{flexWrap:"wrap"}}><div><strong>ایمیل: </strong>{c.email || "ثبت نشده"}</div><div><strong>موبایل: </strong>{c.phone || "ثبت نشده"}</div></div>
      <div className="row" style={{flexWrap:"wrap"}}><div><strong>شروع: </strong>{date(a.started_at)}</div><div><strong>پایان: </strong>{date(a.finished_at)}</div><div><strong>مهلت: </strong>{date(a.deadline_at)}</div></div>
    </section>
    <section className="card stack"><h2>نتیجه آزمون</h2><div className="row" style={{flexWrap:"wrap"}}><div><strong>نمره کسب‌شده: </strong>{score(a.score)}</div><div><strong>حداکثر نمره: </strong>{score(a.max_score)}</div></div></section>
    <section className="card stack"><h2>پاسخ‌های داوطلب</h2>
      {!exam ? <p className="muted">اطلاعات سؤالات آزمون دریافت نشده است.</p> : exam.questions.length===0 ? <p className="muted">این آزمون سؤالی ندارد.</p> : exam.questions.map((q,i)=>{
        const answer=detail.answers.find(x=>x.question_id===q.id);
        const selected=answer ? q.options.find(o=>o.id===answer.option_id) : null;
        const correct=q.options.find(o=>o.id===q.correct_option_id);
        const isCorrect=!!answer && answer.option_id===q.correct_option_id;
        return <article key={q.id} className="stack" style={{borderTop:"1px solid var(--border)",paddingTop:16}}>
          <div className="row" style={{justifyContent:"space-between"}}><strong>سؤال {i+1}</strong><span className="muted">نمره: {score(q.score)}</span></div>
          <p>{q.text}</p>
          {q.image_url && <img src={getImageUrl(q.image_url)||""} alt={`تصویر سؤال ${i+1}`} style={{maxWidth:"100%",maxHeight:320,objectFit:"contain",borderRadius:8}}/>}
          <div className="stack">{q.options.slice().sort((x,y)=>x.display_order-y.display_order).map(o=>{
            const chosen=answer?.option_id===o.id, right=q.correct_option_id===o.id;
            return <div key={o.id} style={{padding:12,borderRadius:8,border:"1px solid var(--border)",background:right?"#f0fdf4":chosen?"#fef2f2":"transparent"}}>
              <div className="row" style={{flexWrap:"wrap"}}><span>{o.text}</span>{chosen&&<strong>پاسخ داوطلب</strong>}{right&&<strong style={{color:"#15803d"}}>پاسخ صحیح</strong>}</div>
              {o.image_url&&<img src={getImageUrl(o.image_url)||""} alt="تصویر گزینه" style={{display:"block",maxWidth:"100%",maxHeight:180,objectFit:"contain",marginTop:8,borderRadius:6}}/>}
            </div>;
          })}</div>
          <div><strong>پاسخ ثبت‌شده: </strong>{selected?.text || "بدون پاسخ"}</div>
          {answer ? <strong style={{color:isCorrect?"#15803d":"#b91c1c"}}>{isCorrect?"پاسخ صحیح":"پاسخ نادرست"}</strong> : <strong className="muted">پاسخی ثبت نشده است</strong>}
          {!correct&&<p className="muted">گزینه صحیح برای این سؤال در اطلاعات آزمون موجود نیست.</p>}
        </article>;
      })}
    </section>
    <section className="card stack"><h2>رویدادهای ثبت‌شده</h2>
      {detail.events.length===0?<p className="muted">هیچ رویدادی ثبت نشده است.</p>:detail.events.map(e=><article key={e.id} style={{borderTop:"1px solid var(--border)",paddingTop:12}}>
        <div className="row" style={{flexWrap:"wrap"}}><strong>{events[e.type]||e.type}</strong><span className="muted">{date(e.started_at)}</span>{e.duration_ms!==null&&<span className="muted">مدت: {score(e.duration_ms/1000)} ثانیه</span>}</div>
        {e.metadata&&Object.keys(e.metadata).length>0&&<details><summary>جزئیات رویداد</summary><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(e.metadata,null,2)}</pre></details>}
      </article>)}
    </section>
    <section className="card stack"><h2>فایل‌های ضبط‌شده</h2>
      {detail.recordings.length===0?<p className="muted">فایلی برای این تلاش ثبت نشده است.</p>:detail.recordings.map(r=><article key={r.id} className="stack" style={{borderTop:"1px solid var(--border)",paddingTop:16}}>
        <div className="row" style={{flexWrap:"wrap"}}><strong>{recordingTypes[r.type]}</strong><span>بخش {r.segment_no}</span><span>{recordingStatuses[r.status]||r.status}</span><span className="muted">{r.is_complete?"ضبط کامل":"ضبط ناقص"}</span></div>
        <div className="row" style={{flexWrap:"wrap"}}><span>شروع: {date(r.started_at)}</span><span>پایان: {date(r.ended_at)}</span></div>
        {r.is_complete && <video controls preload="metadata" crossOrigin="use-credentials" style={{width:"100%",maxHeight:420,background:"#111",borderRadius:8}} src={`${apiBase}/hr/recordings/${encodeURIComponent(r.id)}/file`}>مرورگر شما از پخش ویدئو پشتیبانی نمی‌کند.</video>}
        {!r.is_complete && <p className="muted">این بخش ضبط کامل و قابل پخش نیست.</p>}
      </article>)}
    </section>
    <section className="card stack"><h2>تصمیم نهایی HR</h2>
      {detail.decision?<div className="stack"><strong>{decisions[detail.decision.decision]}</strong><span className="muted">آخرین تغییر تصمیم: {date(detail.decision.decided_at)}</span></div>:<p className="muted">هنوز تصمیمی برای این داوطلب ثبت نشده است.</p>}
      {!canDecide(a.status)&&<p className="muted">ثبت تصمیم فقط پس از تحویل آزمون، اتمام زمان یا قطع‌شدن تلاش امکان‌پذیر است.</p>}
      {decisionError&&<p className="error">{decisionError}</p>}
      {canDecide(a.status)&&<div className="row" style={{flexWrap:"wrap"}}>{(["ACCEPT","REJECT","NEEDS_REVIEW"] as HRDecisionValue[]).map(d=><button key={d} className="button" disabled={saving} onClick={()=>void decide(d)}>{saving?"در حال ثبت...":decisions[d]}</button>)}</div>}
    </section>
  </main>;
}
