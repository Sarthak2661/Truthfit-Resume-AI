"use client";

import { useEffect, useState } from "react";
import { authenticatedFetch } from "../lib/authenticated-fetch";

type Question = { requirement:string; priority:string; category:string; prompt:string; suggestions:Answer[] };
type Answer = { id?:string; text:string; indexes?:number[] };

function followUp(answer:string) {
  if (/schedul|workflow|github actions|airflow|deploy|cloud|pipeline|automat/i.test(answer))
    return "Where did you test or run it? Separate local tests, configuration and verified production use. Mention anything still pending.";
  if (/\d|improv|reduc|faster/i.test(answer))
    return "What baseline, time period or test supports that result? Leave out any estimate you cannot substantiate.";
  if (/\bwe\b|team|together/i.test(answer))
    return "Which part was your own work, and which part did others deliver?";
  return "How did you verify the work? Include any limits on what you can claim.";
}

export function EvidenceInterview({resume, jd, saved, changed, origin, refresh, onLength, onBusy}:{
  origin:{company:string;job_title:string;job_link:string}; refresh:()=>void;
  onLength:(n:number)=>void; onBusy:(busy:boolean)=>void;
  resume:string; jd:string; saved:boolean; changed:()=>void;
}) {
  const [questions,setQuestions]=useState<Question[]>([]);
  const [index,setIndex]=useState(0);
  const [step,setStep]=useState<"answer"|"follow"|"review">("answer");
  const [answer,setAnswer]=useState("");
  const [detail,setDetail]=useState("");
  const [answers,setAnswers]=useState<Answer[]>([]);
  const [fresh,setFresh]=useState(false);
  const [skipped,setSkipped]=useState<number[]>([]);
  useEffect(()=>{
    onLength(Array.from(answers.map(a=>a.text).join("\n")).length);
    return ()=>onLength(0);
  },[answers,onLength]);
  useEffect(()=>()=>onBusy(false),[onBusy]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [loaded,setLoaded]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();
    authenticatedFetch("/interview/questions",{method:"POST",signal:controller.signal,
      headers:{"Content-Type":"application/json"},body:JSON.stringify({resume_text:resume,job_description:jd,use_profile:saved})})
      .then(async r=>{if(!r.ok) throw Error();const data=await r.json();setQuestions(data.questions);setLoaded(true);})
      .catch(()=>{if(!controller.signal.aborted)setError("Questions unavailable. You can still run your review.");});
    return ()=>controller.abort();
  },[resume,jd,saved]);
  const question=questions[index];
  const reuse = question?.suggestions.length>0 && !fresh;
  const combined=[answer.trim(),detail.trim()].filter(Boolean).join("\n");
  function next() {
    setFresh(false);setIndex(i=>i+1);setAnswer("");setDetail("");setStep("answer");setError("");
  }
  function include(item:Answer) {
    setAnswers(old=>{
      const previous=old.find(a=>a.text===item.text);
      return [...old.filter(a=>a!==previous),{...item,indexes:[...(previous?.indexes??[]),index]}];
    });
    changed();
    next();
  }
  const unresolved=questions.filter((_,i)=>!answers.some(a=>a.indexes?.includes(i)));
  async function confirm() {
    if(!combined || busy) return;
    setBusy(true);onBusy(true);setError("");
    try {
      let id:string|undefined;
      if(saved){
        const result=await authenticatedFetch("/profile/interview",{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({resume_text:resume,text:combined,category:question.category,...origin,job_description:jd,requirement:question.requirement,prompt:question.prompt})});
        if(!result.ok) throw Error();
        id=(await result.json()).id;
        refresh();
      }
      include({id,text:combined});
    } catch {setError("Could not confirm this answer. Check your saved master or retry. Your draft is still here.");}
    finally {setBusy(false);onBusy(false);}
  }
  return <section className="card form" aria-label="Evidence interview">
    <h3>Fill in missing details</h3>
    <p className="muted">Optional questions based on your resume and this job. Skip anything that does not apply.
      {saved ? " Confirmed answers are saved with your encrypted profile." : " Confirmed answers apply to this review only. Save your master first to keep them across jobs."}</p>
    <input type="hidden" name="interview_ids" value={JSON.stringify(answers.filter(a=>a.id).map(a=>a.id))}/>
    <input type="hidden" name="interview_text" value={JSON.stringify(answers.filter(a=>!a.id).map(a=>a.text))}/>
    {error && <p role="alert">{error}</p>}
    {questions.length>0 && <progress aria-label="Interview progress" style={{width:"100%",accentColor:"var(--accent)"}} value={index} max={questions.length}/>}
    {question ? <fieldset className="form" disabled={busy}>
      <legend>{index+1} of {questions.length} · {question.priority}</legend>
      <blockquote>{question.requirement}</blockquote>
      <div style={{background:"var(--panel-soft)",padding:16,borderRadius:"16px 16px 16px 2px",maxWidth:"92%"}}>
        <small className="muted">TruthFit</small><br/><strong aria-live="polite">{reuse ? "You have related evidence. Does it cover this requirement?" : question.prompt}</strong>
      </div>
      {reuse ? <>
        <small>{question.prompt}</small>
        {question.suggestions.map(item=><div className="card" key={item.id}>
          <small>Previously confirmed · Check that this addresses the question</small>
          <p style={{whiteSpace:"pre-wrap"}}>{item.text}</p>
          <button type="button" className="button secondary" onClick={()=>include(item)}>Reuse this answer</button>
        </div>)}
        <button type="button" className="button secondary" onClick={()=>setFresh(true)}>Answer afresh</button>
      </> : step==="answer" ? <>
        <label>Your answer<textarea className="textarea" maxLength={2000} value={answer} onChange={e=>setAnswer(e.target.value)}/></label>
        <button type="button" className="button" disabled={!answer.trim()} onClick={()=>setStep("follow")}>Continue</button>
      </> : step==="follow" ? <>
        <p style={{background:"var(--accent-soft)",marginLeft:"auto",padding:16,maxWidth:"92%",borderRadius:"16px 16px 2px 16px",overflowWrap:"anywhere"}}>{answer}</p><label>{followUp(answer)}<textarea aria-label="Follow-up answer" className="textarea" maxLength={999} value={detail} onChange={e=>setDetail(e.target.value)}/></label>
        <button type="button" className="button" onClick={()=>setStep("review")}>Review answer</button>
        <button type="button" className="button secondary" onClick={()=>{setDetail("");setStep("review");}}>Skip follow-up</button>
      </> : <>
        <p>Only the wording below will be included. Keep any qualifications or limits.</p>
        <blockquote style={{whiteSpace:"pre-wrap"}}>{combined}</blockquote>
        <button className="button" type="button" onClick={confirm}>{busy?"Saving…":"Confirm evidence"}</button>
        <button className="button secondary" type="button" onClick={()=>setStep("answer")}>Edit</button>
      </>}
      <div className="button-row">
        <button type="button" className="button secondary" onClick={()=>{setSkipped(old=>[...old,index]);next();}}>Skip question</button>
        <button type="button" className="button secondary" onClick={()=>{setSkipped(old=>[...old,...questions.slice(index).map((_,i)=>index+i)]);next();setIndex(questions.length);}}>Skip remaining</button>
      </div>
    </fieldset> : loaded && <p role="status">{questions.length?"Interview complete.":"No additional questions identified."}</p>}
    {loaded && !question && questions.length>0 && <div aria-live="polite">
      <strong>Confirmed answers: {answers.length} · Skipped questions: {skipped.length} · Unresolved questions: {unresolved.length}</strong>
      <p>These counts track your responses. They do not verify qualifications.</p>
      {unresolved.length>0 && <details><summary>Unresolved requirements</summary>
        <ul>{unresolved.map((q,i)=><li key={i}>{q.priority} · {q.requirement} — {q.prompt}</li>)}</ul>
      </details>}
    </div>}
    {answers.map((a,i)=><div key={i}><p style={{whiteSpace:"pre-wrap"}}>{a.text}</p>
      <button type="button" className="button secondary" onClick={()=>{setAnswers(old=>old.filter(x=>x!==a));changed();}}>Exclude from review</button></div>)}
  </section>;
}
