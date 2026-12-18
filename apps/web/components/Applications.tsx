"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { authenticatedFetch } from "../lib/authenticated-fetch";

type Row = { id:string; company:string; role:string; status:string; score:number|null; supported:string[];
  gaps:string[]; mandatory:string[]; preferred:string[]; state:string; version:number };
type History = { base:string; versions:{text:string; state:string; saved:string}[] };

export function Applications() {
  const [data,setData] = useState<{rows:Row[]; recurring:Record<string,number>}>();
  const [error,setError] = useState("");
  const [chosen,setChosen] = useState<string[]>([]);
  const [active,setActive] = useState("");
  async function load() {
    try {
      const response = await authenticatedFetch("/applications",{cache:"no-store"});
      if (!response.ok) throw Error();
      setData(await response.json()); setError("");
    } catch { setError("Could not refresh applications."); }
  }
  useEffect(() => { void load(); }, []);
  return <section className="section card">
    <div className="page-heading-row"><h2>Compare applications</h2>
      <button className="button secondary" onClick={load}>Refresh</button></div>
    <p className="muted">New applications ranked by supported skills divided by supported plus missing skills. Ties use the match estimate. These internal estimates do not predict employer ATS scores or hiring outcomes.</p>
    {error && <p role="alert">{error}</p>}
    {data && !data.rows.length && <Link href="/jobs">Analyze your first posting</Link>}
    {!!data?.rows.length && <>
      <p>Recurring gaps across applications: {Object.entries(data.recurring).map(([s,n])=>s+" ("+n+")").join(", ") || "None yet"}</p>
      <div style={{overflowX:"auto"}}><table className="table"><thead><tr>
        {["Compare","Company / role","Match","Supported","Missing","Status","Resume"].map(h=><th key={h}>{h}</th>)}
      </tr></thead><tbody>{data.rows.map(r=><tr key={r.id}>
        <td><input aria-label={"Compare "+r.company+" "+r.role} type="checkbox" checked={chosen.includes(r.id)}
          onChange={e=>setChosen(e.target.checked?[...chosen,r.id]:chosen.filter(id=>id!==r.id))}/></td>
        <td><Link href={"/analysis/"+r.id}>{r.company || "Company unspecified"} · {r.role || "View posting"}</Link></td>
        <td>{r.score===null?"Pending":r.score+"%"}</td><td>{r.supported.length}</td><td>{r.gaps.length}</td>
        <td>{r.status}</td><td><button className="button secondary" disabled={r.score===null}
          onClick={()=>setActive(active===r.id?"":r.id)}>{r.state}{r.version?" v"+r.version:""} · Edit</button></td>
      </tr>)}</tbody></table></div>
      <div style={{display:"flex",gap:16,overflowX:"auto"}}>{data.rows.filter(r=>chosen.includes(r.id)).map(r=>
        <article className="card" key={r.id} style={{minWidth:260,flex:1}}><h3>{r.company} · {r.role}</h3>
          {(["mandatory","preferred","supported","gaps"] as const).map(k=><div key={k}><strong style={{textTransform:"capitalize"}}>{k}</strong>
            <p>{r[k].join(" · ") || "None detected"}</p></div>)}</article>)}</div>
      {data.rows.filter(r=>r.id===active).map(r=><Editor key={r.id} row={r} saved={()=>{setActive("");void load();}}/>)}
    </>}
  </section>;
}

function Editor({row,saved}:{row:Row;saved:()=>void}) {
  const [history,setHistory]=useState<History>();
  const [text,setText]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const path="/applications/"+row.id;
  useEffect(()=>{
    authenticatedFetch(path,{cache:"no-store"}).then(async res=>{
      if(!res.ok) throw Error();
      const h:History=await res.json();
      setHistory(h);setText(h.versions.at(-1)?.text??h.base);
    }).catch(()=>setError("Could not load versions."));
  },[path]);
  async function save(ready:boolean){
    setBusy(true);
    try {
      const res=await authenticatedFetch(path,{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({text,ready,version:history?.versions.length})});
      if(!res.ok) throw Error(res.status===409?"Newer version saved. Reopen the editor.":"Could not save this version.");
      saved();
    } catch(e){setError((e as Error).message);} finally{setBusy(false);}
  }
  return <div className="form"><h3>Tailor for {row.company} · {row.role}</h3>
    <p>Only this application changes. Start from the redacted original or a previous version. Omit personal details. Saved versions follow analysis retention.</p>
    {error && <p role="alert">{error}</p>}
    {history && <>
      <select className="select" aria-label="Start from version" defaultValue={history.versions.length}
        onChange={e=>setText(history.versions[Number(e.target.value)-1]?.text??history.base)}>
        <option value={0}>Original snapshot</option>{history.versions.map((v,i)=>
          <option key={i} value={i+1}>v{i+1} · {v.state} · {new Date(v.saved).toLocaleString()}</option>)}</select>
      <textarea aria-label="Application resume" className="textarea" style={{minHeight:360}} maxLength={60000} value={text} onChange={e=>setText(e.target.value)}/>
      <button className="button secondary" disabled={busy||!text.trim()} onClick={()=>save(false)}>Save draft</button>
      <button className="button" disabled={busy||!text.trim()} onClick={()=>save(true)}>Save as ready</button>
    </>}
  </div>;
}
