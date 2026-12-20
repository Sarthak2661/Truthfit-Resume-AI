"use client";

import {protect,restore} from "../../lib/local-backup";
import {useState} from "react";
import {Preparation} from "../../components/Preparation";
import {PostingChecks} from "../../components/PostingChecks";

type Fact={text:string;source:string};

export default function LocalWorkspace(){
  const [facts,setFacts]=useState<Record<string,Fact>>({});
  const [input,setInput]=useState("");
  const [jd,setJd]=useState("");
  const [label,setLabel]=useState("");
  const [error,setError]=useState("");
  const [session,setSession]=useState(0);
  function add(lines:string[],source:string){
    const updated={...facts};
    const known=new Set(Object.values(updated).map(f=>f.text));
    for(const line of lines){
      const text=line.trim();
      if(!text||known.has(text))continue;
      if(text.length>5000||known.size>=200){setError("Use up to 200 facts of 5,000 characters each.");return;}
      known.add(text);updated[crypto.randomUUID()]={text,source};
    }
    setFacts(updated);setInput("");setError("");setSession(v=>v+1);
  }
  const [password,setPassword]=useState("");
  const [busy,setBusy]=useState(false);
  async function read(file:File){
    try{
      setBusy(true);setError("");
      const backup=file.name.toLowerCase().endsWith(".json");
      if(file.size>(backup?9000000:1000000))throw Error();
      const raw=await file.text();
      if(backup){
        add(await restore(raw,password),"imported");
        setPassword("");
      }else setInput(raw);
    }catch{setError("Check your passphrase and encrypted backup, or use a TXT file under 1 MB.");}
    finally{setBusy(false);}
  }
  async function download(){
    setBusy(true);setError("");
    try{
      const payload=await protect(Object.values(facts).map(f=>f.text),password);
      const file=new Blob([payload],{type:"application/json"});
      const link=document.createElement("a");
      link.href=URL.createObjectURL(file);link.download="local-evidence.json";link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),10000);
      setPassword("");
    }catch{setError("Backup failed. Use a secure browser connection and try again.");}
    finally{setBusy(false);}
  }
  const bank=Object.fromEntries(Object.values(facts).map((f,i)=>["E"+String(i+1).padStart(3,"0"),f]));
  return <section className="section card form builder">
    <span className="section-label">Local-first mode</span><h1>Private preparation</h1>
    <p>Evidence and job text stay in browser memory. Reloading clears this workspace. Use a passphrase of at least 12 characters to save or open an encrypted backup of your facts. Lost passphrases cannot be recovered. This mode has no cloud sync, provider rewrite or verified export.</p>
    <fieldset className="form" disabled={busy}>
    <label>Backup passphrase<input className="input" type="password" autoComplete="new-password" value={password} onChange={e=>setPassword(e.target.value)}/></label>
    <label>Open TXT resume or saved evidence<input className="input" type="file" accept=".txt,.json" onChange={e=>{
      const file=e.target.files?.[0];e.target.value="";if(file)void read(file);
    }}/></label>
    <label>Evidence, one fact per line<textarea className="textarea" spellCheck={false} value={input} onChange={e=>setInput(e.target.value)}/></label>
    <button className="button" disabled={!input.trim()} onClick={()=>add(input.split(/\r?\n/),"confirmed")}>Confirm local facts</button>
    {error&&<p role="alert">{error}</p>}
    <details><summary>{Object.keys(facts).length} local facts</summary>
      {Object.entries(facts).map(([id,f])=><p key={id}>{f.text} <button className="button secondary" onClick={()=>{
        const copy={...facts};delete copy[id];setFacts(copy);setSession(v=>v+1);
      }}>Remove</button></p>)}
    </details>
    <div className="button-row">
      <button className="button secondary" disabled={password.length<12||!Object.keys(facts).length} onClick={download}>Save encrypted backup</button>
      <button className="button secondary" onClick={()=>{setFacts({});setPassword("");setJd("");setLabel("");setInput("");setError("");setSession(v=>v+1);}}>Clear workspace</button>
    </div>
    </fieldset>
    <label>Role and employer<input className="input" value={label} onChange={e=>setLabel(e.target.value)}/></label>
    <label>Job description<textarea className="textarea" spellCheck={false} value={jd} onChange={e=>setJd(e.target.value)}/></label>
    {jd&&<PostingChecks jd={jd}/>}
    {!!Object.keys(facts).length&&<Preparation key={session} facts={bank} label={label}/>}
  </section>;
}
