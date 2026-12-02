import {cueFromCaption} from "./learning.js";
export class Rehearsal {
 constructor(stream,deck,key,startIndex,store,changed){
  const mime=["audio/webm;codecs=opus","audio/mp4"].find(type=>MediaRecorder.isTypeSupported(type));
  this.recorder=mime?new MediaRecorder(stream,{mimeType:mime}):new MediaRecorder(stream);
  this.store=store;this.changed=changed;this.chunks=[];this.finished=false;this.finishing=false;this.paused=false;this.backupFailed=false;this.pending=0;
  this.meta={id:crypto.randomUUID(),createdAt:new Date().toISOString(),deck:structuredClone(deck),deckKey:key,startIndex,markers:[],elapsedMs:0,mime:this.recorder.mimeType||mime||"audio/webm",status:"recording"};
  this.started=performance.now();this.spent=0;
  this.recorder.ondataavailable=event=>{
   if(!event.data?.size)return;const n=this.chunks.length;this.chunks.push(event.data);this.backup(store.append(this.meta.id,n,event.data));
   if(this.finished)this.blob=new Blob(this.chunks,{type:this.meta.mime});this.checkpoint();
  };
  this.recorder.onerror=()=>this.finish();
  this.recorder.start(1000);this.checkpoint();this.timer=setInterval(()=>{this.meta.elapsedMs=this.elapsed();this.changed();if(this.meta.elapsedMs>=3600000)this.finish();},500);
 }
 elapsed(){return Math.round(this.finished||this.paused?this.spent:this.spent+performance.now()-this.started);}
 backup(promise){this.pending++;this.changed();return promise.catch(()=>{this.backupFailed=true;}).finally(()=>{this.pending--;this.changed();});}
 checkpoint(){this.meta.elapsedMs=this.elapsed();return this.backup(this.store.save(structuredClone(this.meta)));}
 mark(from,index,caption){
  if(this.finished)return;
  this.meta.markers.push({ms:this.elapsed(),from,index,textEnd:(this.meta.transcript||"").length,anchor:this.paused?"":cueFromCaption(caption)});this.checkpoint();
 }
 pause(){
  if(this.finished||this.finishing||this.paused)return;
  this.spent=this.elapsed();this.paused=true;this.meta.status="paused";
  try{this.recorder.requestData();this.recorder.pause();}catch(_){}this.checkpoint();
 }
 resume(){
  if(this.finished||this.finishing||!this.paused)return;
  this.started=performance.now();this.paused=false;this.meta.status="recording";this.recorder.resume();this.checkpoint();
 }
 async finish(){
  if(this.finished)return this.take();if(this.finishing)return this.completion;
  this.finishing=true;this.spent=this.elapsed();this.paused=true;clearInterval(this.timer);this.changed();
  this.completion=(async()=>{
   let confirmed=false;
   try{confirmed=await new Promise(resolve=>{
    let done=false;const settle=value=>{if(done)return;done=true;clearTimeout(timer);resolve(value);};
    const timer=setTimeout(()=>settle(false),8000);this.recorder.onstop=()=>settle(true);this.recorder.onerror=()=>settle(false);
    try{this.recorder.stop();}catch(_){settle(false);}
   });}finally{
    this.finished=true;this.finishing=false;this.blob=new Blob(this.chunks,{type:this.meta.mime});
    this.meta.status=confirmed?"complete":"interrupted";this.meta.elapsedMs=this.spent;this.checkpoint();this.changed();
   }
   return this.take();
  })();return this.completion;
 }
 take(){return {...structuredClone(this.meta),blob:this.blob||new Blob(this.chunks,{type:this.meta.mime})};}
}
