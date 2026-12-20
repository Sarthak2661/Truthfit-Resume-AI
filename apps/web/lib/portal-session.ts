import {type Bank,type ResponseDraft,checkAnswer,fits,limits,kind,missing} from "./application-answers";

export type AnswerState = {
  text:string; reason:string; personal:boolean; edited:boolean; reviewed:boolean;
  words:number; chars:number; original:ResponseDraft; collapsed:boolean; tone:string;
};
export type PortalSession = {
  form:string; questions:string[]; profile:boolean; answers:Record<string,AnswerState>;
};
export function emptySession():PortalSession{
  return {form:"",questions:[],profile:false,answers:{}};
}
export function blank(q:string):AnswerState{
  return {...limits(q),reason:"",text:"",personal:false,edited:false,reviewed:false,
    collapsed:false,tone:"Professional",original:{text:"",claims:[]}};
}
export function review(q:string,a:AnswerState,bank:Bank){
  const manual=kind(q)==="manual"||a.personal;
  const result=manual||!a.text?{parts:[],warnings:[]}:checkAnswer(a.text,bank,a.original,a.reason);
  const gaps=manual?[]:missing(q,a.text);
  const required=result.warnings.length>0||!!gaps.length;
  const ready=!!a.text.trim()&&fits(a.text,a.words,a.chars)&&(!required||a.reviewed);
  return {...result,gaps,ready,required};
}
export function saveText(text:string,name:string){
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));
  link.download=name;link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),10000);
}
