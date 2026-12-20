export async function readForm(file:File,columns=false){
  if(!["image/png","image/jpeg","image/webp"].includes(file.type)||file.size>8*1024*1024)
    throw Error("Use a PNG, JPEG or WebP screenshot up to 8 MB.");
  const image=await createImageBitmap(file);
  const pixels=image.width*image.height;
  const {width,height}=image;
  image.close();
  if(pixels>16000000)throw Error("Crop the screenshot to fewer than 16 million pixels.");
  const {createWorker,OEM}=await import("tesseract.js");
  const base=location.origin+"/ocr/";
  const worker=await createWorker("eng",OEM.LSTM_ONLY,{
    workerPath:base+"worker.min.js",corePath:base+"tesseract-core-lstm.wasm.js",
    langPath:base.slice(0,-1),cacheMethod:"none",workerBlobURL:false,
    errorHandler:()=>{},
  });
  try{
    if(columns){
      const split=Math.floor(width/2);
      const parts=[];
      for(const left of [0,split]){
        const rectangle={left,top:0,width:left?width-split:split,height};
        const result=await worker.recognize(file,{rectangle});
        parts.push(result.data.text.trim());
      }
      return parts.filter(Boolean).join("\n");
    }
    const {data}=await worker.recognize(file);
    return data.text.trim();
  }finally{await worker.terminate();}
}
