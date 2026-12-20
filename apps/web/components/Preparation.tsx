"use client";

import {useState} from "react";

const stages=["Situation","Task","Action","Result"];

export function Preparation({facts,label}:{facts:Record<string,{text:string;source:string}>;label:string}){
  const [chosen,setChosen]=useState<string[]>([]);
  const [star,setStar]=useState<Record<string,string>>({});
  const [message,setMessage]=useState("");
  const entries=Object.entries(facts);
  const supporting=chosen.filter(id=>facts[id]);
  const text=(id:string)=>facts[id].text.trim().replace(/^[-*•]\s*/,"");
  const [recipient,setRecipient]=useState("");
  const [focus,setFocus]=useState("");
  function suggest(){
    const patterns:Record<string,RegExp>={
      Situation:/\b(challenge|project|problem|needed|faced|during|when)\b/i,
      Task:/\b(responsible|assigned|asked|tasked|owned|goal|objective)\b/i,
      Action:/\b(built|created|developed|implemented|tested|designed|automated|led|wrote)\b/i,
      Result:/\b(reduced|saved|cut|increased|improved|resulted|achieved|decreased)\b/i
    };
    const next={...star};
    for(const stage of ["Result","Task","Action","Situation"]){
      if(next[stage])continue;
      const match=entries.find(([id,f])=>!Object.values(next).includes(id)&&patterns[stage].test(f.text));
      if(match)next[stage]=match[0];
    }
    setStar(next);
  }
  const letter=["Dear "+(recipient.trim()||"Hiring Team")+",",label?"I am applying for "+label+".":"I am writing to apply for this position.",
    focus?"I am particularly interested in "+focus.trim()+".":"",
    supporting.map(id=>"- "+text(id)).join("\n"),
    "I would welcome the opportunity to discuss this work with you.","Thank you for your consideration."].filter(Boolean).join("\n\n");
  const story=stages.map(stage=>stage+": "+(facts[star[stage]]?text(star[stage]):"[Evidence needed]")).join("\n\n");
  async function copy(value:string){
    try{await navigator.clipboard.writeText(value);setMessage("Copied.");}
    catch{setMessage("Select the text and copy it manually.");}
  }
  return <section className="card form builder" aria-label="Application preparation">
    <h3>Application preparation</h3>
    <small>Choose facts from the same project. Only the selected wording is used. Check the context before sharing.</small>
    <details><summary>Grounded cover letter</summary>
      <label>Recipient (optional)<input className="input" value={recipient} onChange={e=>setRecipient(e.target.value)}/></label>
      <label>Area of interest (optional)<input className="input" value={focus} onChange={e=>setFocus(e.target.value)}/></label>
      <div className="form">{entries.map(([id,f])=><label key={id}>
        <input type="checkbox" checked={chosen.includes(id)} onChange={e=>setChosen(e.target.checked?[...chosen,id]:chosen.filter(k=>k!==id))}/>
        <strong> {id}</strong> · {f.text}</label>)}</div>
      {supporting.length>0&&<><pre>{letter}</pre><small>Sources: {supporting.join(", ")}</small>
        <button type="button" className="button secondary" onClick={()=>copy(letter)}>Copy cover letter</button></>}
    </details>
    <details><summary>STAR interview practice</summary>
      <p>Tell me about a challenge you faced, what you owned, what you did and what changed.</p>
      <button type="button" className="button secondary" onClick={suggest}>Suggest STAR matches</button>
      <small>Review each suggestion for the same project and timeline. Leave unsupported steps blank.</small>
      {stages.map(stage=><label className="field" key={stage}>{stage}
        <select className="select" value={star[stage]||""} onChange={e=>setStar({...star,[stage]:e.target.value})}>
          <option value="">Choose supporting evidence</option>
          {entries.map(([id,f])=><option disabled={star[stage]!==id&&Object.values(star).includes(id)} key={id} value={id}>{id} · {f.text}</option>)}
        </select></label>)}
      <pre>{story}</pre>
      <small>{stages.map(stage=>stage+": "+(star[stage]||"needs evidence")).join(" / ")}</small>
      <button type="button" className="button secondary" disabled={!stages.every(stage=>facts[star[stage]])}
        onClick={()=>copy(story)}>Copy STAR story</button>
    </details><small role="status">{message}</small>
  </section>;
}
