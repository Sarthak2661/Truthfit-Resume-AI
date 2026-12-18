type Pack = {
  role:string; industry:string; region:string; mode:string; regional:string;
  responsibilities:string[]; mandatory:string[]; preferred:string[]; keywords:string[]; sections:string[]; layout:string[];
  sources:{area:string; url:string; topics:string[]; retrieved:string}[];
};

export function RolePack({pack}:{pack?:Pack}) {
  if (!pack) return null;
  return <section className="section card">
    <span className="section-label">Role research · {pack.mode}</span>
    <h2>{pack.role}</h2>
    <p>{pack.region} · {pack.industry}</p>
    <p className="muted">Job context only. Search excerpts are leads to review, not proof of your experience. The original posting takes priority.</p>
    <div className="grid two">
      <div><h3>Priority requirements</h3><p>{pack.mandatory.join(" · ") || "None explicitly identified"}</p>
      <strong>Responsibilities</strong><p>{pack.responsibilities.join(" / ") || "See original posting"}</p>
      <strong>Preferred</strong><p>{pack.preferred.join(" · ") || "None explicitly identified"}</p>
      <strong>JD keywords</strong><p>{pack.keywords.join(", ") || "None identified"}</p></div>
      <div><h3>Suggested resume structure</h3><p>{pack.sections.join(" → ")}</p>
      <p>{pack.regional}</p><ul>{pack.layout.map(rule=><li key={rule}>{rule}</li>)}</ul></div>
    </div>
    <details><summary>Sources and dates ({pack.sources.length})</summary>
      {pack.sources.map((s,i)=><p key={i}>
        {s.url ? <a href={s.url} target="_blank" rel="noopener noreferrer">{s.area} · {s.url.split("/")[2]}</a> : s.area}
        {" · "}{s.retrieved.slice(0,10)} UTC {s.topics.join(", ")}
      </p>)}
    </details>
  </section>;
}
