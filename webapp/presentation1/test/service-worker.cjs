const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'../../static/sw.js'),'utf8');
(async()=>{
 for(const storage of ['working','quota','unavailable']){
  const previous=new Response('previous');let offline=false,mode='';
  const cache={match:async()=>previous,put:async()=>{if(storage==='quota')throw Error('quota');}};
  const context={self:{addEventListener(){}},Request,Response,caches:{open:async()=>{if(storage==='unavailable')throw Error('storage');return cache;}},fetch:async request=>{mode=request.cache;if(offline)throw Error('offline');return new Response('current');}};
  vm.createContext(context);vm.runInContext(source,context);
  assert.equal(await(await context.freshAsset(new Request('https://example.test/static/a.js'),'test')).text(),'current');assert.equal(mode,'no-cache');
  if(storage!=='unavailable'){offline=true;assert.equal(await(await context.freshAsset(new Request('https://example.test/static/a.js'),'test')).text(),'previous');}
 }
 console.log('PASS worker: fresh network response survives quota/storage failures; offline fallback remains available');
})().catch(error=>{console.error(error);process.exitCode=1;});
