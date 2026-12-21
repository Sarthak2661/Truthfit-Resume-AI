"use client";

import { useEffect, useState } from "react";
import { ResumeBuilder, type Settings } from "./ResumeBuilder";
import { authenticatedFetch } from "../lib/authenticated-fetch";

type Fact = {text:string; source:string};
type Claim = {target:string; text:string; citations:string[]; issues:string[]; section:string};
type Version = {
  text:string; state:string; saved:string; layout?:Settings; mode?:string; follow_ups?:string[]; handled_prompts?:string[];confirmed_prompts?:Record<string,number>;
  report?:{total:number; source_backed:number; confirmed:number; unsupported:number; numerical:number};
  claims?:Claim[]; facts?:Record<string,Fact>;
};
type History = {keywords:string[];base:string; provider:string; sections:string[]; gaps:string[]; versions:Version[]};
const modes = {
  Conservative:"Polish grammar and clarity while retaining the original order.",
  Targeted:"Lead with relevant work within each project or role.",
  "ATS-focused":"Highlight job terminology already supported by your evidence.",
  "Complete rewrite":"Reorganize sections using role guidance and rewrite supported lines.",
  Custom:"Edit only the sections you select."
};

export function RewriteEditor({id,label,refresh}:{id:string;label:string;refresh:()=>void}) {
  const path="/applications/"+id;
  const [history,setHistory]=useState<History>();
  const [version,setVersion]=useState(0);
  const [mode,setMode]=useState<keyof typeof modes>("Targeted");
  const [sections,setSections]=useState<string[]>([]);
  const [text,setText]=useState("");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [consent,setConsent]=useState(false);
  const [answer,setAnswer]=useState("");
  const [answers,setAnswers]=useState<string[]>([]);
  const [confirmed,confirmPrompt]=useState<Record<string,number>>({});
  const [skipped,setSkipped]=useState<string[]>([]);
  const [review,setReview]=useState(false);
  const [detail,setDetail]=useState("");
  useEffect(()=>{
    authenticatedFetch(path,{cache:"no-store"}).then(async r=>{
      if(!r.ok) throw Error();
      const data:History=await r.json();
      const last=data.versions.slice().reverse().find(v=>v.follow_ups);
      setAnswers(last?.follow_ups??[]);
      const saved=last?.confirmed_prompts??{};
      confirmPrompt(saved);
      setSkipped((last?.handled_prompts??[]).filter(id=>!(id in saved)));
      setHistory(data);setVersion(data.versions.length);setText(data.versions.at(-1)?.text??data.base);
    }).catch(()=>setError("Could not load this application."));
  },[path]);
  if(!history) return <p role="status">{error||"Loading evidence..."}</p>;
  const h=history;
  const current=h.versions[version-1];
  const report=current?.report;
  const unchanged=text===(current?.text??h.base);
  const flagged=current?.claims?.filter(c=>c.issues.length)??[];
  const prompts=[
    ...flagged.map(c=>({id:"claim:"+c.target+":"+c.issues[0],label:c.target+" in "+c.section+" - "+c.issues[0]})),
    ...h.gaps.map(skill=>({id:"skill:"+skill.trim().toLowerCase(),label:skill}))
  ];
  const matches=(body:string)=>{
    const words=" "+body.toLowerCase().replace(/[^\p{L}\p{N}+#.]+/gu," ").replace(/\.(?= |$)/g,"")+" ";
    return h.keywords.filter(k=>words.includes(" "+k.toLowerCase()+" "));
  };
  const coverage=(body:string)=>Math.round(100*matches(body).length/h.keywords.length)+"%";
  const nextPrompt=prompts.find(p=>!skipped.includes(p.id)&&!(p.id in confirmed));
  const gap=nextPrompt?.label;
  function advance(){
    if(nextPrompt) setSkipped(old=>[...old,nextPrompt.id]);
    setAnswer("");setDetail("");setReview(false);
  }
  async function action(kind:"rewrite"|"draft"|"approve"){
    setBusy(true);setError("");
    try{
      const url=kind==="draft"?path:kind==="rewrite"?path+"/rewrite":path+"/versions/"+version+"/"+kind;
      const body=kind==="rewrite"?{mode,sections,version:h.versions.length,answers,consent,handled_prompts:[...skipped,...Object.keys(confirmed)],confirmed_prompts:confirmed}:
        kind==="draft"?{text,version:h.versions.length}:undefined;
      const r=await authenticatedFetch(url,{
        method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
      if(!r.ok){
        const reason=(await r.json().catch(()=>({}))).detail;
        throw Error(typeof reason==="string"?reason:"This request failed. Check your selections and try again.");
      }
      const response=await authenticatedFetch(path,{cache:"no-store"});
      if(!response.ok) throw Error("Saved. Reopen the application to refresh history.");
      const next:History=await response.json();
      const n=kind==="approve"?version:next.versions.length;
      setHistory(next);setVersion(n);setText(next.versions[n-1].text);
      setConsent(false);setReview(false);setAnswer("");setDetail("");refresh();
    }catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  const combined=[answer.trim(),detail.trim()].filter(Boolean).join("\n");
  return <fieldset className="card form rewrite-editor" disabled={busy}>
    <legend>Tailor for {label}</legend>
    <p>Each rewrite starts from this application's redacted resume and confirmed interview answers.
      Manual drafts and job research cannot supply new facts.</p>
    <section className="card form">
      <h3>Evidence checklist · {prompts.length} items</h3>
      {prompts.length===0&&<small>No gaps flagged by this analysis.</small>}
      {prompts.map(p=><div key={p.id}>{p.label} · {p.id in confirmed?"Confirmed":skipped.includes(p.id)?"Skipped":"Unresolved"}</div>)}
      {h.keywords.length>0&&<><strong>JD keyword coverage · {coverage(h.base)} → {coverage(text)}</strong>
        <small>Original → selected text. Literal matches across {h.keywords.length} terms, including any unverified edits. This does not establish experience.</small>
        {matches(text).filter(k=>!matches(h.base).includes(k)).map(k=>{
          const claim=unchanged?current?.claims?.find(c=>matches(c.text).includes(k)):undefined;
          return <small key={k}>Added “{k}” · {claim&&!claim.issues.length?
            "Included in the checked "+claim.section+" line citing "+claim.citations.join(", "):"Unverified wording. Review this term before use."}</small>;
        })}
        <span>Absent terms · {h.keywords.filter(k=>!matches(text).includes(k)).join(", ")||"None"}</span></>}
    </section>
    <label>Rewrite level<select className="select" value={mode} onChange={e=>{
      setMode(e.target.value as keyof typeof modes);setConsent(false);
    }}>{Object.keys(modes).map(m=><option key={m}>{m}</option>)}</select></label>
    <small>{modes[mode]}</small>
    {mode==="Custom" && h.sections.map(s=><label key={s}><input type="checkbox" checked={sections.includes(s)}
      onChange={e=>{setSections(e.target.checked?[...sections,s]:sections.filter(v=>v!==s));setConsent(false);}}/> {s}</label>)}
    {gap && <details key={gap} open={flagged.length>0}>
      <summary>Evidence follow-up · {gap}</summary>
      <p>{gap.includes("number") ? "What figure did you measure? Give the units, time period and baseline." :
        gap.includes("technology") ? "Which tools did you use personally, and in what environment?" :
        gap.includes("timeline") ? "What was your actual job title, employer and employment period?" :
        "What did you personally do? Include only details you can confirm."} Skip if this does not apply.</p>
      <label>Your answer<textarea className="textarea" maxLength={2000} value={answer} onChange={e=>{setAnswer(e.target.value);setReview(false);}}/></label>
      {answer.trim() && <label>How did you verify it? Mention any limits or pending work.
        <textarea className="textarea" maxLength={1000} value={detail} onChange={e=>{setDetail(e.target.value);setReview(false);}}/></label>}
      {review && <blockquote style={{whiteSpace:"pre-wrap"}}>{combined}</blockquote>}
      <button className="button" disabled={!answer.trim()} onClick={()=>{
        if(!review){setReview(true);return;}
        const next=[...new Set([...answers,combined])];
        if(nextPrompt)confirmPrompt({...confirmed,[nextPrompt.id]:next.indexOf(combined)});
        setAnswers(next);setConsent(false);setAnswer("");setDetail("");setReview(false);
      }}>{review?"Confirm for this application":"Review answer"}</button>
      <button className="button secondary" onClick={advance}>Skip</button>
    </details>}
    {skipped.length>0 && <button className="button secondary" onClick={()=>{
      setSkipped([]);setAnswer("");setDetail("");setReview(false);
    }}>Revisit follow-ups</button>}
    {answers.map(a=><div key={a}>{a} <button onClick={()=>{const removed=answers.indexOf(a);
        confirmPrompt(Object.fromEntries(Object.entries(confirmed).filter(([,i])=>i!==removed).map(([key,i])=>[key,i>removed?i-1:i])));
        setAnswers(answers.filter(v=>v!==a));setConsent(false);}}>Remove from next rewrite</button></div>)}
    <small>Follow-up answers are included in the next version after confirmation. They stay with this application.</small>
    <label><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/>
      Send redacted evidence and job context to {h.provider} for rewriting and a separate claim check.
      The version and cited evidence stay in application history.</label>
    <button className="button" disabled={!consent||(mode==="Custom"&&!sections.length)} onClick={()=>action("rewrite")}>
      {busy?"Working...":"Rewrite and verify"}</button>
    {error && <p role="alert">{error}</p>}
    <label>Resume version<select className="select" value={version} onChange={e=>{
      const n=Number(e.target.value);setVersion(n);setText(h.versions[n-1]?.text??h.base);setAnswer("");setDetail("");setReview(false);
    }}><option value={0}>Original snapshot</option>{h.versions.map((v,i)=>
      <option key={i} value={i+1}>v{i+1} · {v.mode||"Manual"} · {v.state}</option>)}</select></label>
    {report && unchanged && <section className="card form" aria-label="Resume Integrity Report">
      <div className="integrity-header">
        <h3>Resume Integrity Report</h3>
        <strong role="status" className="integrity-status" data-state={current.state}>{current.state}</strong>
      </div>
      <div className="integrity-counts">
        {([["Claim lines",report.total],["Source-backed",report.source_backed],["User-confirmed",report.confirmed],
           ["Unsupported",report.unsupported],["Unresolved numbers",report.numerical]] as const).map(([name,count],i)=>
          <div key={name} data-alert={i>=3 && count>0}><strong>{count}</strong>{name}</div>)}
      </div>
      <small>Each line is checked as a unit. Review the citations and wording yourself before approving.</small>
      {current.claims?.map(c=><details key={c.target} open={!!c.issues.length}>
        <summary>{c.citations.join(" + ")} · {c.section} · {c.issues[0]||"Checked"}</summary>
        {c.citations.map((key,i)=><p key={i}><strong>{key} · {current.facts?.[key]?.source}</strong> {current.facts?.[key]?.text||"Missing evidence"}</p>)}
        {current.facts?.[c.target]?.text!==c.text&&<p><strong>Change rationale · </strong>
          {c.issues.length?"Evidence review required":matches(c.text).some(k=>!matches(current.facts?.[c.target]?.text??"").includes(k))?
          "Introduces job terminology found in this posting":c.citations.length>1?"Combines cited details":"Rephrases this line for clarity"} · {current.mode}</p>}
        {c.issues.length?<div className="alert"><strong>Unsupported proposal</strong> <mark>{c.text}</mark><p>{c.issues.join(" · ")}</p></div>:
        <p><strong>Proposed</strong> {c.text}</p>}
      </details>)}
    </section>}
    <div className="resume-comparison">
      <label>Original snapshot<textarea className="textarea" readOnly value={h.base}/></label>
      <label>{unchanged && report?"Rewritten resume":"Editable draft"}<textarea aria-label="Application resume" className="textarea" maxLength={60000} value={text} onChange={e=>setText(e.target.value)}/></label>
    </div>
    {!unchanged && <button className="button secondary" onClick={()=>setText(current?.text??h.base)}>Restore selected version</button>}
    {!unchanged && <p>Manual edits are unverified. Save them as a draft or restore the selected version.</p>}
    <button className="button secondary" disabled={!text.trim()} onClick={()=>action("draft")}>Save manual draft</button>
    {unchanged && current?.state==="Awaiting approval" && <button className="button" onClick={()=>action("approve")}>Approve this exact version</button>}
    {unchanged && current?.state==="Approved" && <a className="button secondary" href={"/builder/"+id+"/"+version}>Open full-page builder</a>}
    {unchanged && current?.state==="Approved" &&
      <ResumeBuilder changed={refresh} settings={current.layout} key={version} endpoint={path+"/versions/"+version+"/build/"} version={version}
        master={h.base} label={label} facts={current.facts??{}}/>}
  </fieldset>;
}
