"use client";

import Link from "next/link";
import {use, useEffect, useState} from "react";
import {ResumeBuilder, type Settings} from "../../../../components/ResumeBuilder";
import {authenticatedFetch} from "../../../../lib/authenticated-fetch";

type Entry={state:string;facts:Record<string,{text:string;source:string}>;layout?:Settings};
type Data={label:string;base:string;versions:Entry[]};

export default function BuilderPage({params}:{params:Promise<{id:string;version:string}>}){
  const {id,version}=use(params);
  const [data,setData]=useState<Data>();
  const [error,setError]=useState(false);
  const path="/applications/"+encodeURIComponent(id);
  useEffect(()=>{
    const ctrl=new AbortController();
    setData(undefined);setError(false);
    authenticatedFetch(path,{cache:"no-store",signal:ctrl.signal}).then(async r=>{
      if(!r.ok)throw Error();
      const h=await r.json();
      if(!ctrl.signal.aborted)setData(h);
    }).catch(()=>{if(!ctrl.signal.aborted)setError(true);});
    return ()=>ctrl.abort();
  },[path]);
  const entry=data?.versions[Number(version)-1];
  return <section className="section form">
    <Link href="/dashboard">Back to applications</Link>
    {data&&entry?.state==="Approved"?<ResumeBuilder key={id+version} label={data.label} master={data.base}
      version={Number(version)} endpoint={path+"/versions/"+Number(version)+"/build/"} settings={entry.layout} facts={entry.facts}/>:
      <p role="status">{error||data?"Approved version unavailable.":"Loading resume..."}</p>}
  </section>;
}
