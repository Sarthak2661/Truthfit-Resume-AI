"use client";

import {useState} from "react";
import {type Bank,count,draft,fits,kind,matches,missing,steps} from "../lib/application-answers";
import {type AnswerState,review} from "../lib/portal-session";

type Props={question:string;bank:Bank;state:AnswerState;update:(patch:Partial<AnswerState>)=>void;
  confirmFact:(text:string)=>Promise<void>};

export function PortalAnswer({question,bank,state:a,update,confirmFact}:Props){
  const category=kind(question);
  const manual=category==="manual";
  const direct=manual||a.personal;
  const star=category==="star";
  const motivation=category==="motivation";
  const ranked=matches(question,bank);
  const [selected,select]=useState(()=>ranked.slice(0,3));
  const [story,setStory]=useState(["","","",""]);
  const [message,notify]=useState("");
  const [follow,ask]=useState(false);
  const [note,write]=useState("");
  const [saving,save]=useState(false);
  const [variant,vary]=useState(0);
  const ids=star?story:selected;
  const chosen=ids.filter(id=>bank.facts[id]);
  const gaps=missing(question,chosen.map(id=>bank.facts[id].text).join(" "));
  const result=review(question,a,bank);
  const length=count(a.text);
  const within=fits(a.text,a.words,a.chars);
  function settings(patch:Partial<AnswerState>={}){
    update({...patch,reviewed:false});
    notify(a.text?"Your answer is unchanged. Regenerate to apply the new settings.":"");
  }
  function generate(short=false){
    const next=draft(chosen,bank,short?"Concise":a.tone,short?Math.min(length-1,a.words):a.words,
      a.chars,motivation?a.reason:"",short?0:variant,star);
    if(!next.text||(!next.claims.length&&(!motivation||chosen.length))||!fits(next.text,a.words,a.chars)){
      notify("No complete answer fits with its qualifications. Adjust the limits or edit manually.");return;
    }
    if(next.text===a.text){notify("No other wording available. Change the tone or select different evidence.");return;}
    if(a.edited&&a.text&&!window.confirm("Replace your edited answer with the new draft?"))return;
    update({text:next.text,original:next,edited:false,reviewed:false});
    vary(variant+1);notify("");
  }
  async function copy(){
    try{await navigator.clipboard.writeText(a.text);notify("Copied to clipboard.");}
    catch{notify("Clipboard unavailable. Select the answer and copy manually.");}
  }
  async function saveNote(){
    save(true);
    try{await confirmFact(note.trim());write("");ask(false);notify("Saved. Review the suggestions and regenerate when ready.");}
    catch{notify("Could not save. Check that you have a matching encrypted master and try again.");}
    finally{save(false);}
  }
  return <article className="card form answer-card">
    <div className="page-heading-row"><h4>{question}</h4>
      <button className="button secondary" onClick={()=>update({collapsed:!a.collapsed})}>{a.collapsed?"Expand":"Collapse"}</button></div>
    {a.collapsed?<small>{result.ready?"Ready":a.text?"Needs review":"Unanswered"}</small>:<>
      <div className="builder-controls">
        <label>Maximum words<input className="input" type="number" min="1" value={a.words||""}
          onChange={e=>update({words:Math.max(0,Math.floor(Number(e.target.value)))})}/></label>
        <label>Maximum characters<input className="input" type="number" min="1" placeholder="No limit" value={a.chars||""}
          onChange={e=>update({chars:Math.max(0,Math.floor(Number(e.target.value)))})}/></label>
        {!direct&&!star&&<label>Tone<select className="select" value={a.tone} onChange={e=>settings({tone:e.target.value})}>
          {["Professional","Conversational","Concise","Technical","Bullet points"].map(t=><option key={t}>{t}</option>)}</select></label>}
      </div>
      {!manual&&<label><input type="checkbox" checked={a.personal} onChange={e=>settings({personal:e.target.checked,edited:!!a.text})}/> Write my own answer</label>}
      {direct?<small>Provide your own wording or skip this field. Personal declarations stay manual.</small>:<>
        {motivation&&<label>Your reason for applying<textarea className="textarea" spellCheck={false} value={a.reason}
          placeholder="What specifically interests you about this company?" onChange={e=>settings({reason:e.target.value})}/></label>}
        {star?<><small>Choose four facts from one event. Review the timeline before copying.</small>
          {steps.map((step,i)=><label key={step}>{step}<select className="select" value={story[i]} onChange={e=>{
            settings();setStory(story.map((s,j)=>i===j?e.target.value:s));
          }}><option value="">Select evidence</option>
            {[...new Set([...ranked,...Object.keys(bank.facts)])].map(id=>
              <option key={id} value={id} disabled={story.includes(id)&&story[i]!==id}>{id} · {bank.facts[id].text}</option>)}
          </select></label>)}</>:<>
          {!ranked.length&&<small>No close evidence found. Choose a relevant source or add a confirmed fact.</small>}
          <details open={!!ranked.length}><summary>Suggested evidence ({ranked.length})</summary>
            {[...new Set([...ranked,...selected])].map(id=><label className="answer-source" key={id}>
              <input type="checkbox" checked={selected.includes(id)} onChange={e=>{
                settings();select(e.target.checked?[...selected,id]:selected.filter(x=>x!==id));
              }}/> <strong>{id}</strong> · {bank.facts[id].text} <small>({bank.facts[id].source})</small></label>)}
          </details>
          <label>Add a different fact<select className="select" value="" onChange={e=>{
            if(e.target.value){settings();select([...selected,e.target.value]);}
          }}><option value="">Choose a source</option>
            {Object.entries(bank.facts).filter(([id])=>!selected.includes(id)&&!ranked.includes(id)).map(([id,f])=>
              <option key={id} value={id}>{id} · {f.text}</option>)}
          </select></label>
        </>}
        {!!gaps.length&&<strong>Missing from selected evidence · {gaps.join(", ")}</strong>}
        <button className="button secondary" onClick={()=>ask(!follow)}>{follow?"Skip follow-up":"Ask follow-up"}</button>
        {follow&&<fieldset disabled={saving} className="form">
          <label>What did you personally do {gaps.length?"with "+gaps.join(", "):"on this project"}? How did you verify it?
            <textarea className="textarea" maxLength={3000} value={note} spellCheck={false} onChange={e=>write(e.target.value)}/></label>
          <small>Confirm only professional facts. This saves the new note to your matching encrypted master and loads its confirmed evidence. Your question and draft are excluded.</small>
          <button className="button secondary" disabled={!note.trim()} onClick={saveNote}>Confirm and save evidence</button>
        </fieldset>}
        <button className="button" disabled={!a.words||(star?chosen.length!==4:motivation?!a.reason.trim():!chosen.length)}
          onClick={()=>generate()}>{a.text?"Regenerate":"Generate answer"}</button>
      </>}
      {(direct||a.text||a.edited)&&<>
        {direct||a.edited?<label>Your answer<textarea className="textarea" value={a.text} spellCheck={false}
          onChange={e=>{update({text:e.target.value,edited:true,reviewed:false});notify("");}}/></label>:
          <><strong>Recommended response</strong><pre>{a.text}</pre></>}
        {!!result.parts.length&&<details><summary>Evidence used · {result.parts.flatMap(p=>p.ids).join(", ")}</summary>
          {result.parts.map((part,i)=><p key={i}>{part.text} · {part.ids.join(", ")}</p>)}</details>}
        {!direct&&motivation&&<small>Your personal motivation is self-reported.</small>}
        {!direct&&a.text&&!bank.approved&&<small>No approved resume available for comparison.</small>}
        {result.warnings.map(w=><strong key={w}>{w}</strong>)}
        {!!a.text&&!!result.gaps.length&&<strong>Not covered in this answer · {result.gaps.join(", ")}</strong>}
        {result.required&&<label><input type="checkbox" checked={a.reviewed} onChange={e=>update({reviewed:e.target.checked})}/> I reviewed these gaps and checked my wording.</label>}
        <small>{length} / {a.words} words · {a.text.length}{a.chars?" / "+a.chars:""} characters{within?"":" · Shorten before copying."}</small>
        <div className="button-row">
          <button className="button" disabled={!result.ready} onClick={copy}>Copy answer</button>
          {!direct&&!a.edited&&<>
            <button className="button secondary" onClick={()=>{update({edited:true});notify("");}}>Edit</button>
            {!star&&<button className="button secondary" onClick={()=>generate(true)}>Shorten</button>}
          </>}
        </div>
      </>}
      <small role="status">{message}</small>
    </>}
  </article>;
}
