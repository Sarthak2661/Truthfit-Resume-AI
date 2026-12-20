"use client";

import {useState} from "react";
import {protect,restore} from "../lib/local-backup";
import {saveText} from "../lib/portal-session";

const labels=["Preferred location","Work arrangement","Notice period","Compensation preference","Work authorization"];
const tag="truthfit.portal.preferences.v1";

export function PortalPreferences(){
  const [values,set]=useState(()=>labels.map(()=>""));
  const [pass,password]=useState("");
  const [busy,working]=useState(false);
  const [message,notify]=useState("");
  async function transfer(file?:File){
    working(true);notify("");
    try{
      if(file){
        if(file.size>64000)throw Error();
        const [type,...entries]=await restore(await file.text(),pass);
        if(type!==tag||entries.length!==labels.length||entries.some(v=>v.length>500))throw Error();
        set(entries);notify("Preferences opened on this device.");
      }else{
        saveText(await protect([tag,...values],pass),"truthfit-preferences.json");
        notify("Encrypted file saved. Keep the passphrase safe.");
      }
      password("");
    }catch{notify("Check your passphrase and preferences file.");}
    finally{working(false);}
  }
  return <details><summary>Private preferences (optional)</summary>
    <p>Keep a reference on this device. Nothing is filled automatically. Use a separate passphrase of at least 12 characters. Lost passphrases cannot be recovered.</p>
    <fieldset disabled={busy} className="form">
      {labels.map((label,i)=><label key={label}>{label}<input className="input" maxLength={500}
        spellCheck={false} autoComplete="off" value={values[i]} onChange={e=>set(values.map((v,j)=>j===i?e.target.value:v))}/></label>)}
      <label>Preferences passphrase<input type="password" autoComplete="new-password" className="input" value={pass} onChange={e=>password(e.target.value)}/></label>
      <button className="button secondary" disabled={pass.length<12||!values.some(v=>v.trim())} onClick={()=>transfer()}>Save encrypted preferences</button>
      <label>Open encrypted preferences<input className="input" type="file" accept=".json" disabled={pass.length<12} onChange={e=>{
        const file=e.target.files?.[0];e.target.value="";
        if(file&&(!values.some(Boolean)||window.confirm("Replace these preferences with the file contents?")))void transfer(file);
      }}/></label>
      <button className="button secondary" onClick={()=>{password("");set(labels.map(()=>""));notify("");}}>Clear preferences from memory</button>
    </fieldset><small role="status">{message}</small>
  </details>;
}
