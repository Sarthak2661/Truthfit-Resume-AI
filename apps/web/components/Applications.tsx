"use client";

import { Analytics, Preparation } from "./Career";
import { ApplicationAssistant } from "./ApplicationAssistant";
import { VersionHistory } from "./VersionHistory";
import { RewriteEditor } from "./RewriteEditor";
import Link from "next/link";
import { useEffect, useState } from "react";
import { authenticatedFetch } from "../lib/authenticated-fetch";

type Row = { revision:string; id:string; company:string; role:string; status:string; score:number|null; supported:string[];
  gaps:string[]; mandatory:string[]; preferred:string[]; state:string; version:number };

export function Applications() {
  const [data,setData] = useState<{rows:Row[]; recurring:Record<string,number>}>();
  const [error,setError] = useState("");
  const [chosen,setChosen] = useState<string[]>([]);
  const [prep,prepare]=useState("");
  const [history,setHistory]=useState("");
  const [assistant,setAssistant] = useState("");
  const [active,setActive] = useState("");
  const [epoch,bump]=useState(0);
  function changed(){bump(n=>n+1);void load();}
  async function load() {
    try {
      const response = await authenticatedFetch("/applications",{cache:"no-store"});
      if (!response.ok) throw Error();
      setData(await response.json()); setError("");
    } catch { setError("Could not refresh applications."); }
  }
  useEffect(() => {
    setHistory(new URLSearchParams(window.location.search).get("history")??"");
    void load();
  }, []);
  return <section className="section card">
    <div className="page-heading-row"><h2>Compare applications</h2>
      <button className="button secondary" onClick={changed}>Refresh</button></div>
    <Analytics epoch={epoch}/>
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
        <td><Link href={"/analysis/"+r.id}>{r.company || "Company unspecified"} · {r.role || "View posting"}</Link>{r.revision&&<small> · {r.revision}</small>}</td>
        <td>{r.score===null?"Pending":r.score+"%"}</td><td>{r.supported.length}</td><td>{r.gaps.length}</td>
        <td>{r.status}</td><td><button className="button secondary" disabled={r.score===null}
          onClick={()=>setActive(active===r.id?"":r.id)}>{r.state}{r.version?" v"+r.version:""} · Rewrite / edit</button>
          <button className="button secondary" disabled={r.score===null} aria-expanded={assistant===r.id}
            onClick={()=>setAssistant(assistant===r.id?"":r.id)}>Application assistant</button>
          <button className="button secondary" disabled={r.score===null} aria-expanded={history===r.id}
            onClick={()=>setHistory(history===r.id?"":r.id)}>Version history</button>
          <button className="button secondary" disabled={r.score===null} aria-expanded={prep===r.id}
            onClick={()=>prepare(prep===r.id?"":r.id)}>Interview and outreach</button></td>
      </tr>)}</tbody></table></div>
      <div style={{display:"flex",gap:16,overflowX:"auto"}}>{data.rows.filter(r=>chosen.includes(r.id)).map(r=>
        <article className="card" key={r.id} style={{minWidth:260,flex:1}}><h3>{r.company} · {r.role}</h3>
          {(["mandatory","preferred","supported","gaps"] as const).map(k=><div key={k}><strong style={{textTransform:"capitalize"}}>{k}</strong>
            <p>{r[k].join(" · ") || "None detected"}</p></div>)}</article>)}</div>
      {prep&&<Preparation key={prep} id={prep} epoch={epoch}/>}
      {data.rows.filter(r=>r.id===history).map(r=>
        <VersionHistory epoch={epoch} key={r.id} id={r.id} label={r.company+" · "+r.role} refresh={changed}/>)}
      {data.rows.filter(r=>r.id===assistant).map(r=>
        <ApplicationAssistant changed={changed} latest={r.version} key={r.id} id={r.id} company={r.company} role={r.role} close={()=>setAssistant("")}/>)}
      {data.rows.filter(r=>r.id===active).map(r=><RewriteEditor key={r.id} id={r.id} label={r.company+" · "+r.role} refresh={changed}/>)}
    </>}
  </section>;
}
