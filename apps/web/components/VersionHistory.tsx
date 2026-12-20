"use client";

import {useEffect,useRef,useState} from "react";
import {authenticatedFetch} from "../lib/authenticated-fetch";

type Version={label?:string;id:string;number:number;saved:string;state:string;restored:number|null;
  proposals:{target:string;original:string;proposed:string}[]};
type EventRow={version_id:string;created_at:string;id:string};
type Timeline={versions:Version[];score:number|null;
  decisions:{version_id:string;target:string;decision:string|null}[];
  exports:(EventRow&{format:string;file_digest:string|null})[];
  submissions:(EventRow&{digest:string|null;export_id:string|null})[];
  journal:(EventRow&{kind:string})[]};
const name=(n:number)=>n?"v"+n:"Original";
const date=(iso:string)=>new Date(iso).toLocaleString();

async function request<T>(path:string,method="GET",body?:unknown):Promise<T>{
  const response=await authenticatedFetch(path,{cache:"no-store",method,
    headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const data=await response.json();
  if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:"Could not complete that request.");
  return data;
}

export function VersionHistory({id,label,refresh,epoch}:{epoch:number;id:string;label:string;refresh:()=>void}){
  const section=useRef<HTMLFieldSetElement>(null);
  useEffect(()=>{section.current?.scrollIntoView({block:"start"});},[]);
  const root="/applications/"+id;
  const [data,setData]=useState<Timeline>();
  const [number,choose]=useState(-1);
  const [message,notify]=useState("");
  const [busy,setBusy]=useState(false);
  const [revision,update]=useState(0);
  useEffect(()=>{
    let active=true;
    request<Timeline>(root+"/history").then(v=>{if(active)setData(v);})
      .catch(()=>{if(active)notify("History unavailable. Try refreshing.");});
    return ()=>{active=false;};
  },[root,revision,epoch]);
  const selected=data?.versions.find(v=>v.number===number)??data?.versions.at(-1);
  async function action(url:string,method:string,body:unknown,success:string){
    setBusy(true);notify("");
    try{
      const result=await request<{version?:number}>(url,method,body);
      if(url.endsWith("/restore"))choose(result.version!);
      update(v=>v+1);refresh();notify(success);return true;
    }catch(e){notify((e as Error).message);return false;}
    finally{setBusy(false);}
  }
  return <fieldset ref={section} disabled={busy} className="card form builder version-log">
    <legend>Version history · {label}</legend>
    <div className="page-heading-row">
      <span>Application match estimate · {data?.score??"—"} / 100</span>
      <button className="button secondary" onClick={()=>{notify("");update(v=>v+1);}}>Refresh history</button>
    </div>
    <small>The estimate belongs to the original analysis. Downloads and later versions are not rescored.</small>
    {data&&selected&&<>
      <div style={{overflowX:"auto"}}><table className="table"><thead><tr>
        {["Version","Created","Review","Downloads","Submitted"].map(x=><th key={x}>{x}</th>)}
      </tr></thead><tbody>{data.versions.map(v=><tr key={v.id}>
        <td><button className={"button "+(selected.id===v.id?"":"secondary")} aria-pressed={selected.id===v.id}
          onClick={()=>{choose(v.number);notify("");}}>{name(v.number)}</button>
          {v.label&&<small> · {v.label}</small>}{v.restored!=null&&<small> from {name(v.restored)}</small>}</td>
        <td>{date(v.saved)}</td><td>{v.state}</td>
        <td>{data.exports.filter(d=>d.version_id===v.id&&d.file_digest).length}</td>
        <td>{data.submissions.filter(d=>d.version_id===v.id).map(d=>date(d.created_at)).join(", ")||"—"}</td>
      </tr>)}</tbody></table></div>
      <VersionDetails key={selected.id} v={selected} data={data} root={root} action={action}/>
    </>}
    <p role="status">{message}</p>
  </fieldset>;
}

function VersionDetails({v,data,root,action}:{v:Version;data:Timeline;root:string;
  action:(url:string,method:string,body:unknown,success:string)=>Promise<boolean>}){
  const path=root+"/versions/"+v.number;
  const [other,compare]=useState(v.number?0:data.versions.length-1);
  const [title,setTitle]=useState(v.label??"");
  const [diff,setDiff]=useState("");
  const [query,search]=useState("");
  const [results,show]=useState("");
  const [note,write]=useState("");
  const [opened,read]=useState("");
  const [file,pick]=useState("");
  const [digest,setDigest]=useState("");
  const [reading,setReading]=useState(false);
  const downloads=data.exports.filter(d=>d.version_id===v.id&&d.file_digest);
  async function identify(file?:File){
    setDigest("");if(!file)return;
    if(file.size>20*1024*1024){setDigest("File exceeds 20 MB");return;}
    try{
      setReading(true);
      const hash=await crypto.subtle.digest("SHA-256",await file.arrayBuffer());
      setDigest(Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,"0")).join(""));
    }catch{setDigest("Cannot identify file");}finally{setReading(false);}
  }
  return <>
    <h3>{name(v.number)} · {v.state}</h3>
    <div className="button-row">
      <label>Version name<input className="input" maxLength={80} placeholder="Final application"
        value={title} onChange={e=>setTitle(e.target.value)}/></label>
      <button className="button secondary" disabled={title.trim()===(v.label??"")}
        onClick={()=>action(path+"/label","PUT",{label:title},"Version name saved.")}>Save name</button>
    </div>
    <div className="button-row">
      <label>Compare with<select className="select" value={other} onChange={e=>{compare(Number(e.target.value));setDiff("");}}>
        {data.versions.map(x=><option key={x.id} value={x.number}>{name(x.number)}</option>)}
      </select></label>
      <button className="button secondary" onClick={async()=>{
        try{const r=await request<{diff:string[]}>(path+"/compare?other="+other);setDiff(r.diff.join("\n")||"No text changes.");}
        catch{setDiff("Unable to compare versions.");}
      }}>Compare versions</button>
      <button className="button secondary" onClick={()=>action(path+"/restore","POST",{latest:data.versions.length-1},
        "Restored as a new version. Reopen the editor to review it.")}>Restore as new version</button>
    </div>
    {diff&&<div aria-label="Version differences" className="history-diff">
      {diff.startsWith("--- ")?["Before","After"].map((heading,i)=>
        <section key={heading}><strong>{heading}</strong>
          {diff.split("\n").slice(2).filter(line=>line.startsWith(i?"+":"-")).map((line,k)=>
            i?<ins key={k}>{line}</ins>:<del key={k}>{line}</del>)}
        </section>):diff}
    </div>}
    {v.proposals.map(p=>{
      const decision=data.decisions.find(x=>x.version_id===v.id&&x.target===p.target)?.decision;
      return <div key={p.target}><strong>{p.target} · {decision||"Unreviewed"}</strong>
        <p><del>{p.original}</del></p><p>{p.proposed}</p>
        {v.state==="Awaiting approval"&&<div className="button-row">
          {["accepted","rejected"].map(d=><button className="button secondary" key={d}
            onClick={()=>action(path+"/decision","PUT",{target:p.target,decision:d},"Decision saved. Rejected suggestions prevent approval.")}>
            {d==="accepted"?"Accept suggestion":"Reject suggestion"}</button>)}
        </div>}</div>;
    })}
    <details><summary>Search supporting evidence</summary>
      <label>Evidence keywords<input className="input" maxLength={100} value={query} onChange={e=>search(e.target.value)}/></label>
      <button className="button secondary" disabled={!query.trim()} onClick={async()=>{
        try{const hits=await request<{code:string;body:string}[]>(path+"/evidence","POST",{q:query});
          show(hits.map(hit=>hit.code+" · "+hit.body).join("\n")||"No matching evidence.");}
        catch{show("Search unavailable.");}
      }}>Search evidence</button><pre>{results}</pre>
    </details>
    {(v.state==="Approved"||v.number===0)&&<details><summary>Record the submitted resume</summary>
      <p>Only record an application you already sent. A saved job will move to Applied. This does not contact the employer.</p>
      <label>Submitted download<select className="select" value={file} onChange={e=>pick(e.target.value)}>
        <option value="">Use a file from this device</option>
        {downloads.map(d=><option key={d.id} value={d.id}>{d.format.toUpperCase()} · {date(d.created_at)} · {d.file_digest?.slice(0,12)}</option>)}
      </select></label>
      <label>Identify submitted file locally<input className="input" type="file" disabled={reading} onChange={e=>identify(e.target.files?.[0])}/></label>
      <small>Only the fingerprint is sent. Select the file again to check a recorded fingerprint.</small>
      {digest&&<p>{digest}</p>}
      <button className="button" disabled={reading||(digest?digest.length!==64:!file)}
        onClick={()=>action(path+"/submit","POST",{export_id:file||null,digest:digest||null},"Submission recorded in the tracker.")}>Record submission</button>
      {data.submissions.filter(x=>x.version_id===v.id).map(x=><p key={x.created_at}>{date(x.created_at)} · {x.digest}
        {digest&&digest===x.digest?" · File matches":""}</p>)}
    </details>}
    <details><summary>Saved answers and interview preparation</summary>
      <label>Interview notes<textarea className="textarea" maxLength={40000} spellCheck={false} value={note} onChange={e=>write(e.target.value)}/></label>
      <button className="button secondary" disabled={!note.trim()} onClick={async()=>{
        if(await action(path+"/journal","POST",{kind:"interview",text:note},"Encrypted note saved."))write("");
      }}>Save interview notes</button>
      {data.journal.filter(x=>x.version_id===v.id).map(x=><div key={x.id} className="button-row">
        <button className="button secondary" onClick={async()=>{
          try{read((await request<{text:string}>(root+"/journal/"+x.id)).text);}catch{read("Entry unavailable.");}
        }}>Open {x.kind} · {date(x.created_at)}</button>
        <button className="button secondary" onClick={()=>{
          if(window.confirm("Delete this saved entry?")){read("");void action(root+"/journal/"+x.id,"DELETE",undefined,"Entry deleted.");}
        }}>Delete entry</button>
      </div>)}
      {opened&&<pre>{opened}</pre>}
    </details>
  </>;
}
