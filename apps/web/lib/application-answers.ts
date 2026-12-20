export type Fact = {text:string; section:string; source:string; aliases?:string[]};
export type Bank = {facts:Record<string,Fact>; skills:string[]; approved?:string};
export const starters = [
  "Why do you want to join our company?",
  "Why are you suitable for this position?",
  "Tell us about yourself and your relevant experience.",
  "Describe a challenging technical project.",
  "Explain your experience with SQL.",
  "Describe your ETL and data pipeline experience.",
  "How have you ensured data quality?",
  "Tell us about a production failure you resolved.",
  "Describe a situation involving teamwork.",
  "What is your greatest achievement?",
  "Explain a gap in your employment.",
  "Give a STAR example of a challenge you overcame.",
  "How many years of relevant experience do you have?",
  "What are your current and expected CTC?",
  "What is your notice period or earliest start date?",
  "Are you open to relocation or hybrid work?",
  "Are you authorized to work here? Will you need sponsorship?",
  "How did you hear about this opportunity?",
  "Share your portfolio or LinkedIn profile.",
  "What are your strongest technical skills?",
  "Describe a time you collaborated with another team.",
  "Describe a process you improved and its impact.",
  "How did you validate the accuracy of your work?",
  "Describe a time you took ownership of a problem.",
  "Why are you looking for a change?",
  "What is your current location?",
  "Have you worked here before?",
  "Do you have any conflicts of interest?",
  "Do you need an accommodation during recruitment?",
];

export function fields(form:string){
  const lines=form.split(/\r?\n|(?<=\?)\s+(?=[A-Z])/).map(s=>s.trim()
    .replace(/^(?:[-*\u2022]|\d+[.)])\s+/,"").replace(/\s*\*+$/,"").trim());
  const seen=new Set<string>();
  return lines.filter(x=>x&&!/^(select( an option)?|choose|submit|yes|no|optional|required|upload|apply now|attach|paste|clear|autofill)$/i.test(x)).filter(line=>{
    const key=normalize(line);
    if(!key||seen.has(key))return false;
    seen.add(key);
    return true;
  });
}

const privateField = /\b(salar\w*|compensation|pay|hourly rate|day rate|daily rate|desired rate|expected rate|preferred package|ctc|lpa|remuneration|notice|lwd|join\w* date|start date|when can|availab\w*|immediate joiner|relocat\w*|location|remote|hybrid|commute|shift|travel|address|sponsor\w*|visa|immigration|authori[sz]\w*|right to work|eligible|eligibility|legally|permit|citizen\w*|nationality|passport|voluntary|disclos\w*|self.identif\w*|veteran|ethnic\w*|race|racial|gender|sex\w*|pronouns?|disabilit\w*|disabled|accommodation\w*|religion|marital|age|birth|dob|health|medical|criminal|background check|consent|agree|certify|declare|signature|accommodations?|diversity|demographic\w*|identify as|convict\w*|permission|contractual|binding|worked here|worked for us|legally|joining|joining date|expected package|fixed pay|payroll|work status|work eligibility|work rights|allowed to work in|personal details|references?|caste|orientation|military|protected|indigenous|indian citizen|preferred location|current company|looking for a change|reason for leaving|conflict of interest|non.compete|referral|relative|family|email|e-mail|phone|mobile|name|linkedin|github url|portfolio link|how many|years? of|total experience|current employer|previously|hear about|pan|aadhaar|password|ssn)\b/i;

export function kind(q:string){
  if(privateField.test(q)||/\b(gap|break)\b/i.test(q))return "manual";
  if(/\bstar\b(?![- ]+schema)|situation.+task.+action.+result/i.test(q))return "star";
  if(/why.*(join|work (?:here|at|for|with)|interested|company|apply)|what (attracts|motivates|interests)/i.test(q))return "motivation";
  if(/suitable|good fit|great fit|right fit|hire you|qualif|about yourself|relevant experience|strengths/i.test(q))return "fit";
  if(/experience|describe|explain|tell (me|us)|give an example|what (?:is|was|are|have|tools|technologies)|how (have|did|do)|project|achievement|teamwork|technical skills|\b(sql|etl|python)\b/i.test(q))return "experience";
  return "manual";
}

export const count=(s:string)=>s.trim().split(/\s+/).filter(Boolean).length;
const groups=[
  ["etl","elt","pipelines","pipeline","ingestion","orchestration"],
  ["teamwork","collaboration","team","collaborated","partnered","coordinated"],
  ["failure","incident","outage","downtime","postmortem"],
  ["achievement","achieved","reduced","increased","improved","awarded","saved"],
  ["validation","validated","quality","integrity","deduplication"],
  ["challenge","challenging","problem","resolved","overcame"],
  ["ownership","owned","led","managed"],
  ["impact","improved","increased","decreased","reduced","saved"],
  ["validate","accuracy","validated","tested","verified","validation"],
  ["project","projects"],
];
export const normalize=(s:string)=>s.normalize("NFKC").toLowerCase().trim()
  .replace(/^[*\u2022-]\s+/,"").replace(/[?.!,;:]+$/,"").replace(/\s+/g," ");

export function dedupe(bank:Bank):Bank{
  const facts:Bank["facts"]={};
  const known=new Map<string,string>();
  for(const [id,f] of Object.entries(bank.facts)){
    const key=normalize(f.text);
    const duplicate=known.get(key);
    if(duplicate)facts[duplicate].aliases!.push(id);
    else{
      known.set(key,id);
      facts[id]={...f,aliases:[id]};
    }
  }
  return {...bank,facts};
}

export function limits(q:string){
  function limit(unit:string, fallback:number){
    const amount="(\\d[\\d,]*)";
    const units="(?:"+unit+")\\b";
    const max="(?:maximum|max|limit|up to|at most|no more than|within)";
    const text=q.toLowerCase().replace(/\b(?:min(?:imum)?|at least)\s*:?\s*[\d,]+\s*(words?|characters?|chars?)\b/g,"");
    const match=text.match(new RegExp(units+"\\s*(?:limit|max(?:imum)?)?\\s*[:=]?\\s*"+amount))||
      text.match(new RegExp("(?:"+max+"\\s*:?\\s*)?"+amount+"[ -]*"+units));
    const n=Number(match?.[1].replaceAll(",",""));
    return n>0?n:fallback;
  }
  return {words:limit("words?",150),chars:limit("characters?|chars?",0)};
}

const tools=/^(sql|python|aws|azure|snowflake|spark|airflow|kafka|java|databricks|docker|kubernetes|dbt|gcp|scala|excel|tableau|powerbi|postgresql|etl|elt|mysql|hadoop|pyspark|redshift|bigquery|javascript|typescript|react|linux|c#|c\+\+)$/;
const tokens=(s:string):string[]=>s.toLowerCase().replace(/power bi/g,"powerbi").match(/[a-z0-9]+(?:\+\+|#)?/g)??[];
const stop=new Set(tokens("what is your our the for and with who when where how did do you have has are to about this that tell us me time situation describe explain give example of a an in on at experience using used skills building built work working technical greatest relevant personally please share star format answer words word limit"));
export function matches(q:string,bank:Bank){
  const category=kind(q);
  if(category==="manual")return [];
  const target=new Set(tokens(q).filter(t=>!stop.has(t)));
  const broad=category==="motivation"||category==="fit";
  const anchors=[...target].filter(t=>tools.test(t));
  const terms=new Set([...target,...(broad?bank.skills.flatMap(tokens):[])]);
  for(const group of groups)if(group.some(k=>target.has(k)))group.forEach(t=>terms.add(t));
  return Object.entries(bank.facts).map(([id,f])=>{
    const words=new Set(tokens(f.text));
    const hits=[...terms].filter(t=>words.has(t));
    const action=/^(i |we )?(built|created|implemented|led|developed|tested|designed|automated|managed|improved|reduced|delivered|resolved)\b/i.test(clean(f.text));
    let score=hits.length*3+(action?2:0)+(broad&&action?2:0);
    if(!hits.length&&!broad&&category!=="star")score=0;
    if(target.has("project")&&f.section==="Relevant Projects"&&action)score+=3;
    if(/technical skills/i.test(q)&&f.section==="Technical Skills")score+=4;
    if(/\b(teamwork|team|collaborated|collaboration)\b/i.test(q)&&!groups[1].some(k=>words.has(k)))score=0;
    if(anchors.length&&!anchors.some(k=>words.has(k)))score=0;
    if(/\bproduction\b/i.test(q)&&(!words.has("production")||uncertain(f.text)))score=0;
    if(groups[2].some(k=>target.has(k))&&!groups[2].some(k=>words.has(k)))score=0;
    if(/\[REDACTED|@/i.test(f.text)||privateField.test(f.text))score=0;
    return {id,score};
  }).filter(m=>m.score>0).sort((a,b)=>b.score-a.score).map(m=>m.id);
}
function clean(s:string){return s.trim().replace(/^[-*\u2022]\s*/,"");}
const uncertain=(text:string)=>/\b(pending|unverified|not yet|not (?:in|deployed|verified)|no production|local(?:ly)? only|simulation|simulated)\b/i.test(text);
const qualifier=(text:string)=>uncertain(text)||/\b(only|except|without|however|prototype|locally|synthetic|not|never)\b/i.test(text);
const steps=["Situation","Task","Action","Result"];
export {steps};

export function missing(q:string,text:string){
  const terms=new Set(tokens(q));
  const present=new Set(tokens(text));
  const absent=[...terms].filter(t=>tools.test(t)&&!present.has(t));
  for(const [label,pattern,support] of [
    ["data quality",/data quality/i,/quality|validation|validated|integrity|checks|duplicates?/i],
    ["pipelines",/\bpipelines?\b/i,/pipeline|\betl\b|\belt\b/i],
    ["teamwork",/teamwork|collaborat/i,/team|collaborat|partnered/i],
    ["outcome",/outcome|impact|result/i,/result|impact|increased|reduced|saved|improved|\d+%/i],
  ] as const)if(pattern.test(q)&&!support.test(text))absent.push(label);
  if(terms.has("production")&&(!present.has("production")||uncertain(text)))absent.push("production");
  return absent.map(t=>tools.test(t)?t.toUpperCase():t);
}

function wording(f:Fact,tone:string){
  const raw=clean(f.text);
  const prose=raw.replace(/^(Built|Created|Implemented|Led|Developed|Tested|Designed|Automated|Managed|Improved|Reduced|Delivered|Resolved|Collaborated|Worked|Wrote|Maintained|Deployed|Validated)\b/,v=>"I "+v.toLowerCase());
  if(tone==="Bullet points")return "- "+raw;
  const sentence=prose===raw&&f.section==="Technical Skills"&&!/^I\b/i.test(raw)
    ?"My listed skills include "+raw:prose;
  const line=sentence+(/[.!?]$/.test(sentence)?"":".");
  if(tone==="Conversational"){
    if(/^I (?:have|am) /.test(line))return line.replace(/^I have /,"I've ").replace(/^I am /,"I'm ");
    if(/^I [a-z]/.test(line))return "One example is how "+line;
  }
  return line;
}

export type Claim={text:string;ids:string[];source?:string;components?:Claim[]};
export type ResponseDraft={text:string;claims:Claim[]};
export const fits=(text:string,words:number,chars:number)=>count(text)<=words&&(!chars||text.length<=chars);

export function draft(ids:string[],bank:Bank,tone:string,words:number,chars:number,reason:string,variant:number,star=false):ResponseDraft{
  const claims:Claim[]=[];
  const order=star?ids:[...ids].sort((a,b)=>{
    const weight=(id:string)=>Number(qualifier(bank.facts[id].text))*4+
      Number(tone==="Technical"&&!tokens(bank.facts[id].text).some(t=>tools.test(t)));
    return weight(a)-weight(b);
  });
  const join=(list:Claim[])=>[reason.trim(),list.map(c=>c.text).join(
    star||tone==="Bullet points"?"\n":tone==="Technical"||variant%2?"\n\n":" "
  )].filter(Boolean).join("\n\n");
  for(const [i,id] of order.entries()){
    const f=bank.facts[id];
    const line=star?steps[i]+": "+f.text:wording(f,tone);
    const claim={text:line,ids:f.aliases??[id],source:f.text};
    if(!star&&!fits(join([...claims,claim]),words,chars)){
      if(qualifier(f.text))return {text:"",claims:[]};
      continue;
    }
    if(tone==="Concise"&&claims.length&&!star&&!qualifier(f.text))continue;
    claims.push(claim);
  }
  if(!star&&tone==="Professional"&&variant%2===0&&claims.length>=2){
    const [first,second]=claims;
    if([first,second].every(c=>/^I [a-z][^.!?]*\.$/.test(c.text)&&!qualifier(c.text))&&
       count(first.text+" "+second.text)<=28&&(!chars||join(claims).length+2<=chars)){
      claims.splice(0,2,{text:first.text.slice(0,-1)+" and "+second.text.slice(2),
        ids:[...first.ids,...second.ids],components:[first,second]});
    }
  }
  return {text:join(claims),claims};
}

// Match whole evidence lines only. Free-form changes need review.
export function checkAnswer(text:string,bank:Bank,original:ResponseDraft,reason:string){
  const parts:Claim[]=[];
  let remaining=text.trim();
  if(reason.trim()&&remaining.startsWith(reason.trim()))remaining=remaining.slice(reason.trim().length).trim();
  const current=original.claims.filter(c=>(c.components??[c]).every(part=>
    part.source&&bank.facts[part.ids[0]]?.text===part.source&&
    part.ids.every(id=>bank.facts[part.ids[0]].aliases?.includes(id))));
  const candidates=[...current,...Object.entries(bank.facts).flatMap(([id,f])=>
    [clean(f.text),wording(f,"Professional")].map(line=>({text:line,ids:f.aliases??[id]})))];
  const warnings:string[]=[];
  while(remaining){
    const found=candidates.find(c=>c.text&&remaining.startsWith(c.text)&&
      (!remaining[c.text.length]||/\s/.test(remaining[c.text.length])));
    if(!found){warnings.push("Unverified wording. Check your edits against the sources.");break;}
    parts.push(found);
    remaining=remaining.slice(found.text.length).trim();
  }
  if(original.claims.some(c=>qualifier(c.text)&&!text.includes(c.text))){
    warnings.push("An earlier qualification may be missing. Review the original wording.");
  }
  const approved=bank.approved??"";
  if(approved){
    const metrics=(s:string):string[]=>s.match(/\b\d+(?:[.,]\d+)*%?/g)??[];
    const extra=metrics(text).filter(n=>!metrics(approved).includes(n));
    if(extra.length)warnings.push("Numbers absent from the latest approved resume: "+[...new Set(extra)].join(", "));
    if(/\bproduction\b/i.test(text)&&!uncertain(text)&&uncertain(approved)&&/production/i.test(approved)){
      warnings.push("Check production status against the caveats in your approved resume.");
    }
    const differences=missing(text,approved);
    if(differences.length)warnings.push("Check topics absent or uncertain in your approved resume: "+differences.join(", "));
    for(const line of approved.split("\n")){
      if(!/\b(no|never|not|without)\b/i.test(line))continue;
      if(tokens(line).some(t=>tools.test(t)&&tokens(text).includes(t))&&!/\b(no|never|not|without)\b/i.test(text)){
        warnings.push("Possible conflict with approved wording: "+line);break;
      }
    }
  }
  return {parts,warnings};
}
