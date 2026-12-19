"use client";

import { useEffect, useState } from "react";
import { authenticatedFetch } from "../lib/authenticated-fetch";

type Contribution = { id: string; text: string; category: string; association: string; origins?: {company:string;role:string;requirement:string;prompt:string}[]; confirmed: boolean };
const categories = ["professional experience", "technical skills", "projects", "certifications", "education",
  "achievements", "performance metrics", "leadership and collaboration", "business outcomes", "tools and technologies"];

export function ProfileDetails({revision=0}:{revision?:number}) {
  const [items, setItems] = useState<Contribution[]>([]);
  const [editing, setEditing] = useState("");
  const [text, setText] = useState("");
  const [category, setCategory] = useState(categories[0]);
  const [association, setAssociation] = useState("");
  const [repo, setRepo] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(()=>{
    if (revision) void refresh();
  },[revision]);

  async function refresh(path = "", options?: RequestInit) {
    setBusy(true);
    setMessage("");
    try {
      if (path) {
        const result = await authenticatedFetch("/profile/" + path, options);
        if (!result.ok) throw new Error();
        setEditing(""); setText(""); setAssociation(""); setRepo("");
      }
      const response = await authenticatedFetch("/profile/contributions", { cache: "no-store" });
      if (!response.ok) throw new Error();
      setItems(await response.json());
    } catch {
      setMessage("Could not update profile details. Check your input and try again.");
    } finally { setBusy(false); }
  }

  return <details onToggle={event => { if (event.currentTarget.open) void refresh(); }}>
    <summary>Additional profile details</summary>
    <p>Saved with your encrypted resume. Confirm only your own work. Deleting the master removes these details.</p>
    <fieldset disabled={busy} className="form">
      <label>Category<select className="select" value={category} onChange={e => setCategory(e.target.value)}>
        {categories.map(c => <option key={c}>{c}</option>)}</select></label>
      <label>Project or employer<input className="input" value={association} onChange={e => setAssociation(e.target.value)} /></label>
      <label>What did you personally do?<textarea className="textarea" maxLength={3000} value={text} onChange={e => setText(e.target.value)} /></label>
      <button type="button" className="button" disabled={!text.trim()} onClick={() => refresh(editing ? "notes/" + editing : "notes", {
        method: editing ? "PATCH" : "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, category, association, source: editing ? "manual" : "chat" }),
      })}>{editing ? "Save changes" : "Save answer"}</button>
      {editing && <button type="button" onClick={() => { setEditing(""); setText(""); setAssociation(""); }}>Cancel edit</button>}
      <label>Public GitHub repository<input className="input" placeholder="owner/repository" value={repo} onChange={e => setRepo(e.target.value)} /></label>
      <button type="button" disabled={!repo.trim()} className="button secondary" onClick={() => refresh("github?repository=" + encodeURIComponent(repo.trim()), { method: "POST" })}>Import description</button>
      <label>Import certificate (PDF, DOCX or TXT)<input type="file" accept=".pdf,.docx,.txt" onChange={e => {
        const file = e.target.files?.[0];
        if (file) { const body = new FormData(); body.set("file", file); void refresh("certificate", {method:"POST", body}); }
        e.target.value = "";
      }} /></label>
      {items.map(item => <div key={item.id}>
        <strong>{item.association || item.category}</strong><p>{item.text}</p>
        {item.origins?.map((origin,i)=><details key={i}>
          <summary>{[origin.company,origin.role].filter(Boolean).join(" · ") || "Original job requirement"}</summary>
          <p>{origin.requirement}</p><small>{origin.prompt}</small>
        </details>)}
        {item.confirmed ? <span>Confirmed </span> : <button type="button" onClick={() => refresh("notes/" + item.id + "/approve", {method:"POST"})}>Confirm</button>}
        <button type="button" onClick={() => { setEditing(item.id); setText(item.text); setAssociation(item.association); setCategory(item.category); }}>Edit</button>
        <button type="button" onClick={() => { if (window.confirm("Remove this detail?")) void refresh("notes/" + item.id, {method:"DELETE"}); }}>Remove</button>
      </div>)}
    </fieldset>
    {message && <p role="alert">{message}</p>}
  </details>;
}
