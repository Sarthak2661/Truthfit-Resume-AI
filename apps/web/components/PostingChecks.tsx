"use client";

import {useState} from "react";

export function PostingChecks({jd}:{jd:string}){
  const [visa,setVisa]=useState(false);
  const [remote,setRemote]=useState(false);
  const [location,setLocation]=useState("");
  const [age,setAge]=useState("");
  const flags:{reason:string;quote:string}[]=[];
  function flag(reason:string,pattern:RegExp){
    const match=jd.match(pattern);
    if(match) flags.push({reason,quote:match[0]});
  }
  const junior=/\b(entry[- ]level|junior|graduate|internship|fresher)\b/i.test(jd);
  if(junior){
    for(const clause of jd.split(/[.;,\n]/)){
      if(/\b(preferred|optional|nice to have|not required|up to)\b/i.test(clause))continue;
      const years=clause.match(/\b(\d{1,2})(?:\s*(?:-|\u2013|to)\s*\d+)?\+?\s*(?:years?|yrs?)\b/i);
      if(years&&Number(years[1])>=5){
        flags.push({reason:"The experience threshold may conflict with the junior level. Ask which requirements are firm.",quote:years[0]});
        break;
      }
    }
  }
  flag("Check whether the employer is hiring now or collecting future applications.",/\b(?:talent (?:pool|pipeline|community)|evergreen (?:position|posting|role)|future (?:openings|opportunities)|no current vacancies|not currently hiring)\b/i);
  flag("The listing mentions a repost. Confirm that the position is still open.",/\breposted\b/i);
  if(age && Number(age)>=60)flags.push({reason:"Verify the opening on the employer's careers page.",quote:age+" days since posting"});
  if(visa)flag("You indicated you need sponsorship. Ask the employer about eligibility.",/\b(?:no (?:visa |employment )?sponsorship|(?:cannot|unable to|do not|will not|does not) (?:provide |offer )?(?:visa )?sponsor(?:ship)?|without (?:visa )?sponsorship|sponsorship (?:is )?(?:not available|unavailable|not offered|not provided))\b/i);
  if(remote){
    const office=jd.replace(/\b(?:no |without |not )(?:mandatory )?(?:hybrid|on[- ]?site|in[- ]office)\b|\b(?:hybrid|on[- ]?site|in[- ]office)(?: (?:work|attendance))? (?:is )?(?:not required|optional)\b/gi,"");
    const match=office.match(/\b(?:hybrid|on[- ]?site|in[- ]office|office[- ]based|no remote|not remote|return to (?:the )?office)\b/i);
    if(match)flags.push({reason:"Your remote-only preference may conflict with office attendance.",quote:match[0]});
  }
  const place=jd.match(/(?:^|\n)\s*(?:job )?location\s*[:\-]\s*([^\n]{2,110})/i)?.[1];
  if(location.trim() && place && !place.toLowerCase().includes(location.trim().toLowerCase())&&!/remote anywhere|worldwide/i.test(place))
    flags.push({reason:"Your preferred location is missing from the posted location. Check eligibility.",quote:place});
  return <section className="card form" aria-label="Posting checks">
    <h3>Posting checks</h3>
    <small>These signals prompt questions. They cannot establish whether a job is a ghost posting. Preferences stay in this tab.</small>
    <div className="grid two">
      <label>Preferred city or country<input className="input" value={location} onChange={e=>setLocation(e.target.value)}/></label>
      <label>Days since posting<input className="input" type="number" min="0" value={age} onChange={e=>setAge(e.target.value)}/></label>
      <label><input type="checkbox" checked={visa} onChange={e=>setVisa(e.target.checked)}/> I need visa sponsorship</label>
      <label><input type="checkbox" checked={remote} onChange={e=>setRemote(e.target.checked)}/> Remote only</label>
    </div>
    <div aria-live="polite">{flags.map(f=><p key={f.reason}><strong>{f.quote}</strong> · {f.reason}</p>)}
      {!flags.length&&<small>No matching warning signals detected in this text.</small>}</div>
  </section>;
}
