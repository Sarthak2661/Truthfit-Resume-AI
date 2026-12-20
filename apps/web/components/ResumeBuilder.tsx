"use client";

import {useEffect, useState} from "react";
import {authenticatedFetch} from "../lib/authenticated-fetch";
import {contactLines,personalize} from "../lib/private-contact";
import {Preparation} from "./Preparation";

const templates=["Professional","Data engineer","Software developer","Data analyst","Fresher or graduate","Experienced professional"];
const fonts=["Arial","Times New Roman","Courier New"];
const initial={template:templates[0],font:fonts[0],size:10.5,spacing:"Standard",pages:1,order:[] as number[]};
export type Settings=typeof initial;
type Preview={
  sections:{id:number;title:string}[];
  pages?:{text:string;heading:boolean;bold:boolean;size:number;y:number}[][];
  text:string;diff:string[];accent:string;warning?:string;
};
const modes=["Original","Rewritten","Compare changes"];

export function ResumeBuilder({endpoint,version,master,label,facts,settings,changed}:{
  changed?:()=>void;
  settings?:Settings;
  endpoint:string;version:number;master:string;label:string;facts:Record<string,{text:string;source:string}>;
}){
  const [layout,setLayout]=useState(settings??initial);
  const [privateHeader,setPrivateHeader]=useState(false);
  const [contact,setContact]=useState({name:"",email:"",phone:"",city:"",url:""});
  const header=contactLines(contact);
  const request=JSON.stringify({...layout,contact_space:privateHeader});
  const incomplete=privateHeader&&(!contact.name.trim()||(!contact.email.trim()&&!contact.phone.trim()));
  const [view,setView]=useState(modes[1]);
  const [preview,setPreview]=useState<Preview>();
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [busy,setBusy]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();
    const timer=setTimeout(async()=>{
      try {
        const res=await authenticatedFetch(endpoint+"preview",{method:"POST",headers:{"Content-Type":"application/json"},
          body:request,signal:controller.signal});
        if(!res.ok) throw Error();
        const data=await res.json();
        if(!controller.signal.aborted) setPreview(data);
      } catch {
        if(!controller.signal.aborted)setError("Preview unavailable. Reopen this version and try again.");
      }
    },150);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[endpoint,request]);
  function update(part:Partial<typeof initial>){
    if(JSON.stringify(layout)===JSON.stringify({...layout,...part}))return;
    setLayout({...layout,...part});setError("");setNotice("");setPreview(undefined);
  }
  function move(i:number,d:number){
    if(!preview)return;
    const order=preview.sections.map(s=>s.id);
    [order[i],order[i+d]]=[order[i+d],order[i]];
    update({order});
  }
  async function saveLayout(){
    setBusy(true);setError("");setNotice("");
    try{
      const res=await authenticatedFetch(endpoint.replace(/build\/$/,"layout"),{
        method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(layout)});
      if(!res.ok)throw Error();
      setNotice("Layout saved for this version. Contact details stay in this tab.");
    }catch{setError("Could not save the layout. Try reopening the version.");}finally{setBusy(false);}
  }
  async function download(fmt:string){
    setError("");setNotice("");setBusy(true);
    try{
      if(fmt==="copy"){
        await navigator.clipboard.writeText((privateHeader?header.filter(Boolean).join("\n")+"\n\n":"")+preview!.text);setNotice("Approved text copied.");return;
      }
      const r=await authenticatedFetch(endpoint+fmt,{method:"POST",headers:{"Content-Type":"application/json"},body:request});
      if(!r.ok){
        const data=await r.json().catch(()=>({}));
        throw Error(typeof data.detail==="string"?data.detail:"Could not verify the file. Check your layout.");
      }
      const link=document.createElement("a");
      const file=await r.blob();
      const finished=privateHeader?await personalize(file,fmt,contact):file;
      link.href=URL.createObjectURL(finished);link.download="resume-v"+version+"."+fmt;link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),10000);
      const exportId=r.headers.get("X-Export-Id");
      try{
        if(!exportId)throw Error();
        const bytes=await crypto.subtle.digest("SHA-256",await finished.arrayBuffer());
        const digest=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
        const receipt=await authenticatedFetch(endpoint.replace(/build\/$/,"downloads/")+exportId,{
          method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({digest})});
        if(!receipt.ok)throw Error();
        changed?.();
      }catch{setNotice("Download started. Could not record its fingerprint. Select the finished file in version history.");return;}
      setNotice(fmt.toUpperCase()+" body text check passed."+(privateHeader?" Contact details were added locally after verification.":""));
    }catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  return <section className="card form builder" aria-label="Resume builder">
    <div><span className="section-label">Resume builder · Approved v{version}</span><h3>{label}</h3></div>
    <label><input type="checkbox" checked={privateHeader} disabled={busy} onChange={e=>{
      setPrivateHeader(e.target.checked);setPreview(undefined);setError("");setNotice("");
      if(!e.target.checked)setContact({name:"",email:"",phone:"",city:"",url:""});
    }}/> Add private contact header on this device</label>
    {privateHeader?<fieldset disabled={busy} className="builder-controls">
      {(["name","email","phone","city","url"] as const).map((k,i)=><label key={k}>
        {["Full name","Email address","Phone number","City","Portfolio URL"][i]}
        <input className="input" autoComplete="off" spellCheck={false} maxLength={i===4?90:i===0?46:45}
          value={contact[k]} onChange={e=>setContact({...contact,[k]:e.target.value})}/></label>)}
    </fieldset>:<small>This application uses a redacted snapshot. Add your contact header before applying.</small>}
    {privateHeader&&<small>Include your name and either phone or email. These fields are added locally after the body check and cleared when you close the builder.</small>}
    <fieldset className="builder-controls" disabled={busy}>
      <label>Template<select className="select" value={layout.template} onChange={e=>{
        const template=e.target.value;
        const preset=[
          ["Arial",10.5,"Standard"],["Arial",10,"Compact"],["Courier New",9.5,"Compact"],
          ["Arial",11,"Standard"],["Times New Roman",11.5,"Relaxed"],["Times New Roman",11,"Standard"]
        ][templates.indexOf(template)];
        update({template,font:String(preset[0]),size:Number(preset[1]),spacing:String(preset[2]),order:[]});
      }}>
        {templates.map(x=><option key={x}>{x}</option>)}</select></label>
      <label>Page limit<select className="select" value={layout.pages} onChange={e=>update({pages:Number(e.target.value)})}>
        <option value="1">One page</option><option value="2">Two pages</option></select></label>
      <label>Font<select className="select" value={layout.font} onChange={e=>update({font:e.target.value})}>
        {fonts.map(x=><option key={x}>{x}</option>)}</select></label>
      <label>Font size<select className="select" value={layout.size} onChange={e=>update({size:Number(e.target.value)})}>
        {Array.from({length:9},(_,i)=>9+i/2).map(x=><option key={x} value={x}>{x} pt</option>)}</select></label>
      <label>Spacing<select className="select" value={layout.spacing} onChange={e=>update({spacing:e.target.value})}>
        {["Compact","Standard","Relaxed"].map(x=><option key={x}>{x}</option>)}</select></label>
    </fieldset>
    <button className="button secondary" disabled={busy||!preview||!!preview.warning} onClick={saveLayout}>Save layout</button>
    <details><summary>Section order</summary>
      {preview?.sections.map((s,i)=><div className="section-move" key={s.id}>
        <strong>{s.title}</strong>
        <button className="button secondary" disabled={busy||!i} aria-label={"Move "+s.title+" up"} onClick={()=>move(i,-1)}>↑</button>
        <button className="button secondary" disabled={busy||i===preview.sections.length-1} aria-label={"Move "+s.title+" down"} onClick={()=>move(i,1)}>↓</button>
      </div>)}
      <button className="button secondary" disabled={busy} onClick={()=>update({order:[]})}>Reset template order</button>
    </details>
    <div className="button-row">{modes.map(x=><button key={x} className={"button "+(view===x?"":"secondary")}
      aria-pressed={view===x} onClick={()=>setView(x)}>{x}</button>)}</div>
    {error && <p role="alert">{error}</p>}
    {!preview&&!error&&<p role="status">Updating layout…</p>}
    {preview?.warning&&<p role="alert">{preview.warning}</p>}
    {view==="Original"?<pre>{master}</pre>:view==="Compare changes"?<pre aria-label="Changes against master">
      {preview?.diff.length?preview.diff.map((line,i)=><span key={i} className={line.startsWith("+")?"added":line.startsWith("-")?"removed":""}>{line}{"\n"}</span>):"No changes"}
    </pre>:preview?.pages?.map((page,i)=><svg key={i} className="resume-paper" viewBox="0 0 595.28 841.89"
      role="img" aria-label={"Resume preview page "+(i+1)} style={{fontFamily:layout.font}}>
      {privateHeader&&!i&&header.map((line,j)=><text key={"contact"+j} x="42" y={[60,77,92][j]}
        fontFamily="Arial" fontWeight={j?400:700} fontSize={j?10:17} fill="#182334">{line}</text>)}
      {page.map((line,j)=><text key={j} x="42" y={line.y} fontWeight={line.bold?700:400} fontSize={line.size}
        fill={line.heading?"#"+preview.accent:"#182334"}>{line.text}</text>)}
    </svg>)}
    <small>Downloads use the approved rewrite. Word may reflow the layout. The text check tests extraction, not an employer's ATS.</small>
    <div className="button-row">{["docx","pdf","txt","md","json","copy"].map(fmt=>
      <button className={"button "+(fmt==="docx"||fmt==="pdf"?"":"secondary")} key={fmt}
        disabled={busy||incomplete||!preview||!!(preview.warning&&["pdf","docx"].includes(fmt))} onClick={()=>download(fmt)}>
        {fmt==="copy"?"Copy text":fmt==="txt"?"Download approved TXT":"Download "+(fmt==="md"?"Markdown":fmt.toUpperCase())}
      </button>)}</div>
    <small role="status">{notice}</small>
    <Preparation facts={facts} label={label}/>
  </section>;
}
