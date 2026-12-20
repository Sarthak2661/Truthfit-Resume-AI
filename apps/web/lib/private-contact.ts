export type Contact={name:string;email:string;phone:string;city:string;url:string};

export function contactLines(c:Contact){
  return [c.name.trim(),[c.email,c.phone,c.city].filter(Boolean).join(" | "),c.url];
}

export async function personalize(file:Blob,fmt:string,c:Contact){
  const lines=contactLines(c);
  if(fmt==="pdf"){
    const {PDFDocument,StandardFonts}=await import("pdf-lib");
    const pdf=await PDFDocument.load(await file.arrayBuffer());
    const page=pdf.getPages()[0];
    for(const [i,line] of lines.entries()){
      if(!line)continue;
      const font=await pdf.embedFont(i?StandardFonts.Helvetica:StandardFonts.HelveticaBold);
      const size=i?10:17;
      try{
        if(font.widthOfTextAtSize(line,size)>page.getWidth()-84)throw Error();
        page.drawText(line,{x:42,y:page.getHeight()-[60,77,92][i],font,size});
      }catch{throw Error("The contact header is too wide or uses characters unavailable in PDF. Shorten it or choose DOCX.");}
    }
    return new Blob([new Uint8Array(await pdf.save())],{type:file.type});
  }
  if(fmt==="docx"){
    const {unzipSync,zipSync,strFromU8,strToU8}=await import("fflate");
    const files=unzipSync(new Uint8Array(await file.arrayBuffer()));
    const path="word/document.xml";
    const xml=new DOMParser().parseFromString(strFromU8(files[path]),"application/xml");
    const ns="http://schemas.openxmlformats.org/wordprocessingml/2006/main";
    const paras=xml.getElementsByTagNameNS(ns,"p");
    lines.forEach((line,i)=>{
      const p=paras[i];
      if(!p||p.getElementsByTagNameNS(ns,"t").length)throw Error("Contact space unavailable. Refresh the preview.");
      const run=p.appendChild(xml.createElementNS(ns,"w:r"));
      const props=run.appendChild(xml.createElementNS(ns,"w:rPr"));
      if(!i)props.appendChild(xml.createElementNS(ns,"w:b"));
      props.appendChild(xml.createElementNS(ns,"w:sz")).setAttributeNS(ns,"w:val",i?"20":"34");
      run.appendChild(xml.createElementNS(ns,"w:t")).textContent=line;
    });
    files[path]=strToU8(new XMLSerializer().serializeToString(xml));
    return new Blob([new Uint8Array(zipSync(files))],{type:file.type});
  }
  const source=await file.text();
  if(fmt==="json"){
    const data=JSON.parse(source);
    const {city,...rest}=c;
    for(const [k,v] of Object.entries(rest))if(v)data.basics[k]=v;
    if(city)data.basics.location={city};
    return new Blob([JSON.stringify(data,null,2)],{type:file.type});
  }
  const header=lines.filter(Boolean).join("\n");
  return new Blob([fmt==="md"?header.replace(/([\\*_\x60#<>\[\]~!|+-])/g,"\\$1").replaceAll("\n","  \n"):header,"\n\n",source],{type:file.type});
}
