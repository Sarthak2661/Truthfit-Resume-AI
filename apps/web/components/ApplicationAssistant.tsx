"use client";

import {useEffect,useRef,useState} from "react";
import {authenticatedFetch} from "../lib/authenticated-fetch";
import {type Bank,dedupe,fields,kind,starters} from "../lib/application-answers";
import {blank,emptySession,review,saveText,type PortalSession} from "../lib/portal-session";
import {readForm} from "../lib/form-ocr";
import {useMaster} from "./MasterSession";
import {PortalPreferences} from "./PortalPreferences";
import {PortalAnswer} from "./PortalAnswer";

type Props={changed:()=>void;latest:number;id:string;company:string;role:string;close:()=>void};

export function ApplicationAssistant({id,company,role,close,latest,changed}:Props){
  const [version,setVersion]=useState(0);
  const {portals}=useMaster();
  const [session,setSession]=useState(()=>portals.get(id)??emptySession());
  const {form,questions,profile,answers}=session;
  const [bank,setBank]=useState<Bank>();
  const [busy,setBusy]=useState(false);
  const [columns,setColumns]=useState(false);
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(true);
  const [refresh,reload]=useState(0);
  const [includeManual,include]=useState(false);
  const [notice,notify]=useState("");
  const panel=useRef<HTMLElement>(null);
  const path="/applications/"+id+"/answer-sources";
  useEffect(()=>{panel.current?.scrollIntoView({block:"start"});},[]);
  useEffect(()=>{portals.set(id,session);},[id,session,portals]);
  function change(patch:Partial<PortalSession>){
    setSession(old=>({...old,...patch}));notify("");
  }
  useEffect(()=>{
    const controller=new AbortController();
    authenticatedFetch(path+"?include_profile="+profile,{cache:"no-store",signal:controller.signal}).then(async r=>{
      if(!r.ok)throw Error();
      const data=dedupe(await r.json());
      if(!controller.signal.aborted){
        setBank(data);
        setSession(old=>({...old,answers:Object.fromEntries(
          Object.entries(old.answers).map(([q,a])=>[q,{...a,reviewed:false}])
        )}));
      }
    }).catch(()=>{
      if(!controller.signal.aborted)setError(profile?"No matching saved resume. Turn off saved profile to use the application alone.":"Could not load evidence. Reopen the assistant.");
    }).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
    return ()=>controller.abort();
  },[path,profile,refresh]);

  async function confirmFact(text:string){
    const res=await authenticatedFetch(path,{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({confirmed:true,text})});
    if(!res.ok)throw Error();
    setError("");setLoading(true);change({profile:true});reload(x=>x+1);
    notify("Evidence saved. Check the refreshed sources before regenerating.");
  }
  function append(text:string){
    if(form.length+text.length+1>12000){setError("Use at most 12,000 characters.");return;}
    change({form:[form.trim(),text].filter(Boolean).join("\n")});
  }
  async function scan(file:File){
    setBusy(true);setError("");
    try{
      const text=await readForm(file,columns);
      if(!text)throw Error();
      append(text);
    }catch{setError("Could not read the image. Use a cropped English PNG, JPEG or WebP up to 8 MB, or paste the fields.");}
    finally{setBusy(false);}
  }
  const ready=bank?questions.filter(q=>review(q,answers[q],bank).ready):[];
  const output=ready.filter(q=>includeManual||!(kind(q)==="manual"||answers[q].personal));
  const sheet=output.map(q=>q+"\n"+answers[q].text).join("\n\n");
  const hasDrafts=Object.values(answers).some(a=>a.text||a.reason);
  return <section ref={panel} className="card form builder portal-panel" aria-label="Application assistant">
    <div className="page-heading-row"><div><span className="section-label">Application assistant</span>
      <h3>{company||"Company unspecified"} · {role||"Role unspecified"}</h3></div>
      <div className="button-row">
        <button className="button secondary" onClick={close}>Keep drafts and close</button>
        <button className="button secondary" onClick={()=>{portals.delete(id);close();}}>Close and clear</button>
      </div></div>
    <small>Unsaved drafts stay in memory for this application until reload, sign-out or clearing. Review claims and project ownership before sharing.</small>
    <PortalPreferences/>
    <fieldset className="form" disabled={busy}>
      <label><input type="checkbox" checked={profile} disabled={loading} onChange={e=>{
        change({profile:e.target.checked});setBank(undefined);setLoading(true);setError("");
      }}/> Include confirmed details from my matching saved profile</label>
      <div className="builder-controls">
        <label>Common questions<select className="select" value="" onChange={e=>append(e.target.value)}>
          <option value="">Add a question</option>{starters.map(q=><option key={q}>{q}</option>)}
        </select></label>
        <label>Read screenshot<input className="input" type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>{
          const file=e.target.files?.[0];e.target.value="";if(file)void scan(file);
        }}/></label>
      </div>
      <label><input type="checkbox" checked={columns} onChange={e=>setColumns(e.target.checked)}/> Read two equal columns, left first</label>
      <label>Paste a question or form<textarea className="textarea" value={form} maxLength={12000} spellCheck={false}
        placeholder="Describe your experience building data pipelines." onChange={e=>change({form:e.target.value})}/></label>
      <small>Use one field per line. Check OCR, join wrapped lines and remove instructions or filled answers before mapping. Up to 25 fields.</small>
      <div className="button-row">
        <button className="button" disabled={!bank||!form.trim()} onClick={()=>{
          const parsed=fields(form);
          if(!parsed.length||parsed.length>25||form.length>12000){setError("Use 1 to 25 fields and at most 12,000 characters.");return;}
          const next={...Object.fromEntries(parsed.map(q=>[q,blank(q)])),...answers};
          change({questions:parsed,answers:next});include(false);setError("");
        }}>Map questions</button>
        <button className="button secondary" onClick={()=>{
          if(hasDrafts&&!window.confirm("Clear this application's form and all drafts?"))return;
          change({...emptySession(),profile});include(false);setError("");
        }}>Clear form</button>
      </div>
    </fieldset>
    {(loading||busy)&&<p role="status">{busy?"Reading screenshot on this device...":"Loading evidence..."}</p>}
    {error&&<p role="alert">{error}</p>}
    {!!questions.length&&bank&&<>
      <h3>{questions.length} mapped {questions.length===1?"field":"fields"} · {ready.length} ready</h3>
      <progress aria-label="Answer completion" max={questions.length} value={ready.length}/>
      <label><input type="checkbox" checked={includeManual} onChange={e=>include(e.target.checked)}/> Include manual answers and personal declarations in bulk output</label>
      <small>Exports include {output.length} ready answers with questions. Clipboard and text files are unencrypted.</small>
      <div className="button-row">
        <button className="button secondary" disabled={!sheet} onClick={async()=>{
          try{await navigator.clipboard.writeText(sheet);notify("Answer sheet copied.");}catch{notify("Clipboard unavailable. Download the sheet instead.");}
        }}>Copy all answers</button>
        <button className="button secondary" disabled={!sheet} onClick={()=>saveText(sheet,"application-answers.txt")}>Download answer sheet</button>
        <button className="button secondary" onClick={()=>{
          const next={...answers};
          for(const q of ready)next[q]={...next[q],collapsed:true};
          change({answers:next});
        }}>Collapse completed</button>
      </div>
      <details><summary>Save answers for this application</summary>
        <p>Save the ready questions and answers listed for bulk output to your encrypted application history. This sends that content to the server.</p>
        <label>Associate answers with<select className="select" value={version} onChange={e=>setVersion(Number(e.target.value))}>
          {Array.from({length:latest+1},(_,n)=><option key={n} value={n}>{n?"v"+n:"Original"}</option>)}
        </select></label>
        <button className="button secondary" disabled={!sheet} onClick={async()=>{
          try{
            if(sheet.length>40000){notify("Reduce the sheet to 40,000 characters.");return;}
            const r=await authenticatedFetch("/applications/"+id+"/versions/"+version+"/journal",{
              method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({kind:"answers",text:sheet})});
            if(!r.ok)throw Error();
            changed();notify("Answers saved. Open version history to view them.");
          }catch{notify("Could not save answers. Check encrypted storage availability.");}
        }}>Save encrypted answers</button>
      </details>
      <small role="status">{notice}</small>
      {questions.map(q=><PortalAnswer key={q+":"+refresh} question={q} bank={bank} state={answers[q]}
        update={patch=>change({answers:{...answers,[q]:{...answers[q],...patch}}})} confirmFact={confirmFact}/>)}
    </>}
  </section>;
}
