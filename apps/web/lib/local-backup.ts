const encoder = new TextEncoder();
const encode = (bytes: Uint8Array) => {
  let binary = "";
  for (let i=0; i<bytes.length; i+=8192) binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
  return btoa(binary);
};
const decode = (value:string) => Uint8Array.from(atob(value),c=>c.charCodeAt(0));

async function key(password:string,salt:Uint8Array<ArrayBuffer>){
  if(password.length<12)throw Error();
  const base=await crypto.subtle.importKey("raw",encoder.encode(password),"PBKDF2",false,["deriveKey"]);
  return crypto.subtle.deriveKey({name:"PBKDF2",hash:"SHA-256",iterations:600000,salt},base,
    {name:"AES-GCM",length:256},false,["encrypt","decrypt"]);
}

export async function protect(facts:string[],password:string){
  const salt=crypto.getRandomValues(new Uint8Array(16));
  const iv=crypto.getRandomValues(new Uint8Array(12));
  const cipher=await crypto.subtle.encrypt({name:"AES-GCM",iv},await key(password,salt),encoder.encode(JSON.stringify(facts)));
  return JSON.stringify({version:1,salt:encode(salt),iv:encode(iv),cipher:encode(new Uint8Array(cipher))});
}

export async function restore(raw:string,password:string):Promise<string[]>{
  const data=JSON.parse(raw);
  if(data.version!==1||typeof data.cipher!=="string"||data.salt?.length!==24||data.iv?.length!==16)throw Error();
  const salt=decode(data.salt),iv=decode(data.iv);
  if(salt.length!==16||iv.length!==12)throw Error();
  const bytes=await crypto.subtle.decrypt({name:"AES-GCM",iv},await key(password,salt),decode(data.cipher));
  const facts=JSON.parse(new TextDecoder().decode(bytes));
  if(!Array.isArray(facts)||facts.length>200||!facts.every(f=>typeof f==="string"))throw Error();
  return facts;
}
