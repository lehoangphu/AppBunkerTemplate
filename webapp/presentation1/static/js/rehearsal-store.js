/* Private, scoped audio checkpoints. A stalled disk never locks the recording controls. */
export function rehearsalStore(scope){
 let opened,queue=Promise.resolve(),failed=false;
 const prefix=scope+":";
 const range=value=>IDBKeyRange.bound(value,value+"\uffff");
 function db(){
  return opened||=(new Promise((resolve,reject)=>{
   const request=indexedDB.open("presentation1-private-rehearsals",1);
   request.onupgradeneeded=()=>{request.result.createObjectStore("meta");request.result.createObjectStore("chunks");};
   request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);request.onblocked=()=>reject(Error("Device storage is blocked"));
  }));
 }
 function transaction(stores,mode,work,prepare){
  const task=queue.catch(()=>{}).then(()=>{
   if(failed)throw Error("Device backup is unavailable");
   let tx,timer;
   const operation=(async()=>{
    const data=prepare?await prepare():null;if(failed)throw Error("Device backup is unavailable");
    const database=await db();if(failed)throw Error("Device backup is unavailable");
    return new Promise((resolve,reject)=>{
     tx=database.transaction(stores,mode);let result;
     tx.oncomplete=()=>resolve(result);tx.onerror=tx.onabort=()=>reject(tx.error||Error("Could not save rehearsal"));
     try{work(tx,value=>result=value,data);}catch(error){try{tx.abort();}catch(_){}reject(error);}
    });
   })();
   const deadline=new Promise((_,reject)=>{timer=setTimeout(()=>{failed=true;try{tx?.abort();}catch(_){}reject(Error("Device backup took too long"));},6000);});
   return Promise.race([operation,deadline]).catch(error=>{failed=true;throw error;}).finally(()=>clearTimeout(timer));
  });queue=task;return task;
 }
 return {
  save(meta){return transaction(["meta"],"readwrite",tx=>tx.objectStore("meta").put(meta,prefix+meta.id));},
  append(id,index,blob){return transaction(["chunks"],"readwrite",(tx,_done,bytes)=>tx.objectStore("chunks").put(bytes,`${prefix}${id}:${String(index).padStart(8,"0")}`),()=>blob.arrayBuffer());},
  list(){return transaction(["meta"],"readonly",(tx,done)=>{const req=tx.objectStore("meta").getAll(range(prefix));req.onsuccess=()=>done(req.result.sort((a,b)=>b.createdAt.localeCompare(a.createdAt)));});},
  load(id){return transaction(["meta","chunks"],"readonly",(tx,done)=>{
   let meta,bytes;const finish=()=>{if(meta!==undefined&&bytes)done(meta?{...meta,blob:new Blob(bytes,{type:meta.mime})}:null);};
   const m=tx.objectStore("meta").get(prefix+id);m.onsuccess=()=>{meta=m.result||null;finish();};
   const c=tx.objectStore("chunks").getAll(range(prefix+id+":"));c.onsuccess=()=>{bytes=c.result;finish();};
  });},
  remove(id){return transaction(["meta","chunks"],"readwrite",tx=>{tx.objectStore("meta").delete(prefix+id);tx.objectStore("chunks").delete(range(prefix+id+":"));});},
 };
}
