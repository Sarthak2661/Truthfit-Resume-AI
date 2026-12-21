"use client";

import {useEffect,useState} from "react";
import {authenticatedFetch} from "../lib/authenticated-fetch";

type Metrics={
  analyses:number;hits:number;savings:number;unpriced:number;missingInterview:number;held:number;over:number;
  groups:Record<string,Record<string,number[]|number>>;
  providers:Record<string,number[]>;gaps:[string,number][];
  delay:number|null;samples:number;spend:number[];limits:number[];
};
type Prep={version:number;submitted:boolean;role:string;company:string;terms:string[];
  lines:{text:string;section:string;ids:string[]}[]};

function useCareer<T>(path:string,epoch:number){
  const [state,set]=useState<{data?:T;error?:string}>({});
  useEffect(()=>{
    let active=true;
    authenticatedFetch("/career"+path,{cache:"no-store"}).then(async r=>{
      const body=await r.json();
      if(active)set(r.ok?{data:body}:{error:body.detail||"Unavailable"});
    }).catch(()=>{if(active)set({error:"Unable to load this view."});});
    return ()=>{active=false;};
  },[path,epoch]);
  return state;
}
const usd=(n:number)=>"$"+(n/1000000).toFixed(6);
const rate=(n:number,total:number)=>total?Math.round(100*n/total)+"%":"—";
export function Analytics({epoch}:{epoch:number}){
  const [start,from]=useState("");
  const [end,to]=useState("");
  const [filter,apply]=useState("");
  const {data:d,error}=useCareer<Metrics>(filter,epoch);
  function recent(days:number){
    const today=new Date();
    const last=today.toISOString().slice(0,10);
    today.setUTCDate(today.getUTCDate()-days+1);
    const first=today.toISOString().slice(0,10);
    from(first);to(last);apply("?start="+first+"&end="+last);
  }
  if(!d)return <p>{error||"Loading outcomes…"}</p>;
  return <details className="card form"><summary>Career analytics and AI spending</summary>
    <h3>Application outcomes</h3>
    <p>Filter by application date, or latest analysis date when undated. Each posting counts once. Skill gaps use its latest analysis.</p>
    <div className="button-row">
      {[7,30].map(n=><button key={n} className="button secondary" onClick={()=>recent(n)}>Last {n} days</button>)}
      <label>From<input className="input" type="date" value={start} onChange={e=>from(e.target.value)}/></label>
      <label>Through<input className="input" type="date" value={end} onChange={e=>to(e.target.value)}/></label>
      <button className="button" disabled={!!(start&&end&&start>end)} onClick={()=>apply("?"+[start&&"start="+start,end&&"end="+end].filter(Boolean).join("&"))}>Apply dates</button>
      <button className="button secondary" onClick={()=>{from("");to("");apply("");}}>All dates</button>
    </div>
    <p>{d.analyses} analyses · {d.hits} reused · {usd(d.savings)} estimated avoided cost · {d.unpriced} unpriced reuses</p>
    {Object.values(d.groups.Overall??{}).map(n=>Array.isArray(n)&&<div key="pipeline" className="career-bars">
      {["Unique postings","Submitted","Recorded interviews","Offers"].map((t,i)=>
        <label key={t}>{t} · {n[i]}<meter max={n[0]} value={n[i]}/></label>)}
    </div>)}
    {!d.analyses&&<p>No postings in this period.</p>}
    <p>{d.missingInterview} offers without a recorded interview. The interview may have been skipped or unreported. Rates use submissions. Revision numbers are local to each application and do not explain outcomes.</p>
    {Object.entries(d.groups).map(([group,rows])=><section key={group}><h3>{group}</h3>
      {group.endsWith("applications")?Object.entries(rows).sort().reverse().map(([date,n])=>
        <p key={date}>{date} · {n} <meter min={0} max={Math.max(...Object.values(rows).map(Number))} value={Number(n)}/></p>):
      <div style={{overflowX:"auto"}}><table className="table"><thead><tr>{["Group","Postings","Submitted","Interviews","Offers"].map(t=><th key={t}>{t}</th>)}</tr></thead>
        <tbody>{Object.entries(rows).map(([label,n])=>Array.isArray(n)&&<tr key={label}><td>{label}</td><td>{n[0]}</td><td>{n[1]}</td>
          <td>{n[2]} · {rate(n[2],n[1])}</td><td>{n[3]} · {rate(n[3],n[1])}</td></tr>)}</tbody></table></div>}
    </section>)}
    <p>Median days to first recorded interview, rejection or offer · {d.delay??"—"} ({d.samples} dated outcomes). Dates reflect tracker updates.</p>
    <h3>Most frequent skill gaps</h3>
    {d.gaps.map(([name,n])=><div key={name}>{name} · {n} <meter min={0} max={d.gaps[0][1]} value={n}/></div>)}
    <h3>AI spending · USD</h3>
    {["Today","Month"].map((t,i)=><p key={t}>{t} (UTC) · {usd(d.spend[i])} including holds / {d.limits[i]?usd(d.limits[i]):"no limit"}</p>)}
    <small>Estimated costs use configured rates. Usage is independent of date filters. Per-model estimates override the {usd(d.limits[2])} default. Outstanding or unpriced holds · {usd(d.held)}. Estimated charges above reservations · {usd(d.over)}. Actual provider charges may differ.</small>
    {!Object.keys(d.providers).length&&<p>No metered calls yet.</p>}
    {Object.entries(d.providers).map(([name,n])=><p key={name}>{name} · {n[0]} attempts · {n[1]} known tokens · {usd(n[2])} priced usage · {n[3]} unpriced · {n[4]} missing token counts</p>)}
  </details>;
}

export function Preparation({id,epoch}:{id:string;epoch:number}){
  const {data:d,error}=useCareer<Prep>("/"+id+"/prepare",epoch);
  const [choice,choose]=useState(0);
  const [notice,notify]=useState("");
  if(!d)return <p role="status">{error||"Loading preparation…"}</p>;
  const line=d.lines[choice]??d.lines[0];
  const role=d.role+" at "+d.company;
  const fact=line?.text??"";
  const intro="I’m interested in the "+d.role+" position at "+d.company+".";
  const clean=fact.replace(/^[-•*\s]+/,"").trim();
  const sentence=/^(?:developed|built|created|designed|implemented|managed|led|tested|validated|automated|maintained|reduced|improved|delivered|analyzed|supported|used)\b/i.test(clean)
    ?"I "+clean[0].toLowerCase()+clean.slice(1)+(/[.!?]$/.test(clean)?"":".")
    :"One detail from my resume that may be relevant is “"+clean+"”";
  const candidates=d.lines.slice().sort((a,b)=>Number(b===line)-Number(a===line));
  function quote(pattern:RegExp){
    const item=candidates.find(l=>pattern.test(l.section+" "+l.text));
    return item?item.text+" ("+item.ids.join(", ")+")":"No matching approved detail. Supply a specific example before answering.";
  }
  const tips:Record<string,string>={
    Technical:"Describe the inputs, implementation and validation. "+quote(/python|sql|pipeline|code|test|database|report|deploy|engineering|software|technical/i),
    Project:"Explain your own decision and one alternative. "+quote(/project|developed|built|created|designed|implemented/i),
    Behavioral:"Describe the disagreement, your response and what changed. "+quote(/team|collaborat|stakeholder|mentored|partnered|coordinated|conflict/i),
    STAR:"Situation · Set the context. Task · Identify your responsibility. Action · "+quote(/built|developed|designed|implemented|managed|led|delivered|created/i)+" Result · "+quote(/%|reduced|improved|saved|increased|decreased/i)
  };
  const questions=[
    ["Technical","How would you validate a solution involving "+(d.terms.slice(0,2).join(" and ")||d.role)+"?"],
    ["Project","Which design decision would you revisit"+(fact?" for “"+fact.slice(0,120)+"”?":" in a project related to "+d.role+"?")],
    ["Behavioral","For "+d.role+", how would you explain a trade-off you discussed with others and your own decision?"],
    ["STAR","Describe the situation, task, your action and the measured result. Leave unsupported details open."]];
  const drafts=[
    ["Cover letter","Dear "+d.company+" hiring team,\n\n"+intro+"\n\n"+sentence+"\n\nI would welcome a conversation about your team’s priorities.\n\nBest regards,\n[Name]"],
    ["LinkedIn","Hello [Name], "+intro+" "+sentence+" Would you be open to connecting?"],
    ["Recruiter email","Subject: "+role+"\n\nHello [Name],\n\n"+intro+"\n\n"+sentence+"\n\nCould we discuss how this experience fits the team’s needs?"],
    ["Application follow-up","Hello [Name], could you share an update on the "+role+" application? "+sentence+" I’d be happy to provide further details."],
    ["Interview follow-up","Hello [Name], thank you for discussing the "+role+" role. "+sentence+" Please let me know if you need any additional information."]];
  return <section className="card form"><h3>Interview preparation · {role}</h3>
    <p>{d.submitted?"Recorded submission":"Latest approved draft"} · {d.version?"v"+d.version:"Original"}. Check any external file edits separately.</p>
    {line?<><label>Approved answer excerpt<select className="select" value={choice} onChange={e=>{choose(+e.target.value);notify("");}}>
      {d.lines.map((l,i)=><option key={i} value={i}>{l.section} · {l.ids.join(", ")} · {l.text.slice(0,75)}</option>)}</select></label>
      <blockquote>{fact}</blockquote></>:<p>Only practice prompts are available. No approved claim is linked to this version.</p>}
    {questions.map(([kind,q])=><details key={kind}><summary>{kind} · {q}</summary>
      <p>{tips[kind]}</p><small>Use only the relevant part. Confirm any additional context, actions or results before answering.</small></details>)}
    {line&&<><h3>Communication drafts</h3><p>Review the recipient, stage and excerpt before sending. Nothing is sent automatically.</p>
      {drafts.map(([kind,body])=><EditableDraft key={kind+body} kind={kind} body={body} notify={notify}/>)}
      <span role="status">{notice}</span></>}
  </section>;
}

function EditableDraft({kind,body,notify}:{kind:string;body:string;notify:(s:string)=>void}){
  const [text,edit]=useState(body);
  const [review,approve]=useState(false);
  return <details><summary>{kind}</summary>
    <label>{kind} draft<textarea className="textarea" value={text} onChange={e=>{edit(e.target.value);approve(false);notify("");}}/></label>
    {body!==text&&<label><input type="checkbox" checked={review} onChange={e=>approve(e.target.checked)}/> I reviewed my edits. New wording is unverified.</label>}
    <div className="button-row">
      <button className="button secondary" disabled={!text.trim()||(text!==body&&!review)} onClick={async()=>{try{await navigator.clipboard.writeText(text);notify(kind+" copied.");}catch{notify("Select and copy the text manually.");}}}>Copy draft</button>
      <button className="button secondary" onClick={()=>{edit(body);approve(false);notify("");}}>Reset draft</button>
    </div>
  </details>;
}
