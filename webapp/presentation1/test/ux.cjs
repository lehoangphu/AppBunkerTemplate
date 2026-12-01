/* Actual HTML/modules, WebSocket bridge and state machine; only devices/provider are fixtures. */
const {chromium,webkit}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const assert=require('node:assert/strict');const {spawn}=require('node:child_process');const path=require('node:path');const os=require('node:os');const fs=require('node:fs');
const url='http://127.0.0.1:8087';
const fakeAudio=()=>{
 window.p1Played=0;window.p1Tracks=0;
 Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>{if(window.p1WaitPermission)await new Promise(resolve=>window.p1Allow=resolve);window.p1Tracks++;let active=true;const track={enabled:true,stop(){if(active){active=false;window.p1Tracks--;}}};return {getTracks:()=>[track],getAudioTracks:()=>[track]};}}});
 class Context{
  constructor(){this.sampleRate=24000;this.state='running';this.currentTime=0;this.timers=[];this.destination={};this.audioWorklet={addModule:async()=>{}};}
  resume(){return window.p1WaitResume?new Promise(()=>{}):Promise.resolve();}createMediaStreamSource(){return {connect(){},disconnect(){}};}createGain(){return {gain:{value:0},connect(){},disconnect(){}};}
  createBuffer(_channels,n,rate){return {duration:n/rate,copyToChannel(){}};}
  createBufferSource(){return {connect(){},start(){window.p1Played++;setTimeout(()=>this.onended?.(),100);},stop(){this.onended?.();}};}
  close(){this.state='closed';this.timers.forEach(clearInterval);return Promise.resolve();}
 }
 window.AudioContext=Context;
 window.AudioWorkletNode=class{constructor(context){this.port={onmessage:null};const timer=setInterval(()=>this.port.onmessage?.({data:{rms:.05,frame:new Float32Array(2048)}}),40);context.timers.push(timer);}connect(){}disconnect(){}};
};
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function until(fn,message){for(let i=0;i<100;i++){if(await fn())return;await delay(50);}throw Error(message);}
async function accessible(page){const blocked=await page.locator('.p1 button:visible').evaluateAll(nodes=>nodes.map(node=>{const r=node.getBoundingClientRect();const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.left<0||r.right>innerWidth||r.top<0||r.bottom>innerHeight||hit?.closest('button')!==node?{id:node.id,rect:[r.x,r.y,r.width,r.height],hit:hit?.id}:null;}).filter(Boolean));assert.deepEqual(blocked,[],'controls obscured or outside viewport');}
async function main(){
 const browsers=[];
 const server=spawn(process.env.PRESENTATION1_TEST_PYTHON||'python',[path.join(__dirname,'serve.py')],{env:{...process.env,PYTHON_DOTENV_DISABLED:'1'},stdio:['ignore','ignore','pipe']});let logs='';server.stderr.on('data',d=>{logs=(logs+d).slice(-5000);});
 try{
  await until(async()=>{try{return (await fetch(url+'/presentation1/config')).ok;}catch{return false;}},'fixture server did not start');
  for(const [name,engine] of [['chromium',chromium],['webkit',webkit]]){
   const browser=await engine.launch();browsers.push(browser);
   for(const [width,height] of (process.argv.includes('--landscape')?[[844,390]]:[[375,667],[390,844],[430,932],[844,390],[1280,800]])){
    const context=await browser.newContext({viewport:{width,height},serviceWorkers:'block',acceptDownloads:true});const page=await context.newPage();await page.addInitScript(fakeAudio);
    const errors=[],received=[];page.on('pageerror',e=>errors.push(e.message));page.on('websocket',ws=>ws.on('framereceived',event=>{try{received.push(JSON.parse(event.payload));}catch{}}));
    const emit=async event=>{const response=await page.request.post(url+'/__test/event',{data:event});assert.equal(response.status(),200);};
    const heard=async delta=>emit({type:'session.input_transcript.delta',delta});
    const synced=()=>until(()=>received.some(e=>e.t==='answer'&&!e.enabled&&e.revision===Number(pageRev)),'control ack missing');let pageRev=1;
    await page.goto(url+'/presentation1/');
    assert.equal(await page.locator('#p1-title').textContent(),'Your story starts here.');
    await page.locator('#p1-start').click();await page.waitForFunction(()=>document.querySelector('#p1-app').dataset.listening==='true');await synced();
    await until(async()=>(await (await page.request.get(url+'/__test/state')).json()).audio>1,'PCM frames never reached provider');
    const pcm=Buffer.alloc(2400);for(let i=0;i<pcm.length;i+=2)pcm.writeInt16LE(3000,i);const audio={type:'session.output_audio.delta',delta:pcm.toString('base64')};
    await emit(audio);await page.waitForTimeout(100);assert.equal(await page.evaluate(()=>window.p1Played),0,'unsolicited audio played');
    await heard('Let your voice');await heard(' lead the presentation.');await page.waitForFunction(()=>document.querySelector('#p1-title').textContent==='Let your voice lead.');
    await page.locator('#p1-manual').click();pageRev++;await synced();await heard('A quiet copilot stays in the background.');await page.waitForTimeout(100);
    assert.equal(await page.locator('#p1-title').textContent(),'Let your voice lead.');
    await heard(' Hey Co');await heard('pilot, what is this presentation about?');await page.waitForFunction(()=>document.querySelector('#p1-app').dataset.answer==='true');
    await emit(audio);await emit({type:'session.output_transcript.delta',delta:'This is a rehearsal deck.'});await page.waitForFunction(()=>window.p1Played>0);
    await page.locator('#p1-quiet').click();pageRev++;await synced();const played=await page.evaluate(()=>window.p1Played);await emit(audio);await page.waitForTimeout(100);assert.equal(await page.evaluate(()=>window.p1Played),played);
    await page.locator('#p1-auto').click();pageRev++;await synced();await heard('A quiet copilot stays in the background.');await page.waitForFunction(()=>document.querySelector('#p1-title').textContent==='A quiet copilot.');
    // The start button retains focus after a click; arrows must still work there.
    await page.locator('#p1-start').focus();await page.keyboard.press('ArrowRight');pageRev++;await synced();assert.equal(await page.locator('#p1-title').textContent(),'You stay in control.');
    assert.equal(await page.locator('#p1-manual').getAttribute('aria-pressed'),'true');await page.locator('#p1-prev').click();pageRev++;await synced();
    await page.locator('#p1-mic').click();pageRev++;await synced();assert.equal(await page.locator('#p1-mic').getAttribute('aria-pressed'),'false');
    await heard('Hey Copilot');await page.waitForTimeout(100);assert.equal(await page.locator('#p1-app').getAttribute('data-answer'),'false');
    await page.locator('#p1-mic').click();pageRev++;await synced();await heard('Hey Copilot, explain this slide.');await page.waitForFunction(()=>document.querySelector('#p1-app').dataset.answer==='true');
    if(width===390)await page.screenshot({path:path.join(os.tmpdir(),`presentation1-${name}-answer.png`)});
    await page.screenshot({path:path.join(os.tmpdir(),`presentation1-current-${name}-${width}.png`)});await accessible(page);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.documentElement.scrollHeight<=innerHeight),'document overflow');
    // Provider errors release the real session and fake hardware; manual controls survive.
    await emit({type:'error'});await page.waitForFunction(()=>window.p1Tracks===0&&document.querySelector('#p1-start').textContent==='Start presenting');
    await until(async()=>(await (await page.request.get(url+'/__test/state')).json()).active===0,'provider was not closed');
    await page.locator('#p1-next').click();pageRev++;
    await page.locator('#p1-more').click();await page.locator('#p1-notes').click();await page.locator('#p1-edit').click();await page.locator('#p1-edit-title').fill('My upcoming presentation');await page.locator('#p1-edit-script').fill('This is my carefully prepared presentation script.');
    // Keyboard arrows inside the editor must not navigate slides.
    await page.locator('#p1-edit-script').press('ArrowLeft');assert.equal(await page.locator('#p1-title').textContent(),'You stay in control.');
    await page.locator('#p1-edit-form button[type=submit]').click();assert.equal(await page.locator('#p1-title').textContent(),'My upcoming presentation');
    await page.reload();assert.equal(await page.locator('#p1-title').textContent(),'My upcoming presentation');assert.equal(await page.locator('#p1-start').textContent(),'Start presenting');
    assert.equal(await page.evaluate(()=>window.p1Tracks),0,'reload reactivated microphone');
    await page.locator('#p1-more').click();await page.locator('#p1-notes').click();assert.match(await page.locator('#p1-note-script').textContent(),/carefully prepared/);await page.locator('#p1-script [data-close]').click();
    const badTargets=await page.locator('.p1 button:visible').evaluateAll(nodes=>nodes.filter(n=>{const r=n.getBoundingClientRect();return r.width<43.9||r.height<43.9;}).map(n=>n.id));assert.deepEqual(badTargets,[],'undersized touch targets');
    await accessible(page);
    await page.locator('#p1-more').click();await page.locator('#p1-notes').click();await page.locator('#p1-edit').click();const downloadPromise=page.waitForEvent('download');await page.locator('#p1-export').click();const download=await downloadPromise;const downloaded=fs.readFileSync(await download.path());assert.equal(JSON.parse(downloaded).deck[3].title,'My upcoming presentation');
    await page.locator('#p1-import-file').setInputFiles({name:'broken.json',mimeType:'application/json',buffer:Buffer.from('{}')});await page.waitForFunction(()=>document.querySelector('#p1-edit-error').textContent.length>0);
    await page.locator('#p1-import-file').setInputFiles({name:'backup.json',mimeType:'application/json',buffer:downloaded});await page.waitForFunction(()=>document.querySelector('#p1-edit-error').textContent.includes('Deck opened'));await page.locator('#p1-edit-form button[type=submit]').click();
    if(width===390){await page.screenshot({path:path.join(os.tmpdir(),`presentation1-${name}-stage.png`)});await page.locator('#p1-app').evaluate(e=>{e.style.setProperty('--safe-top','47px');e.style.setProperty('--safe-bottom','34px');});assert(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight));}
    assert.deepEqual(errors,[]);console.log(`PASS ${name} ${width}x${height}: real socket, silence/wake gate, auto/manual/keyboard/mic, error teardown, edit/reload, layout`);
    await context.close();
   }
   // Permission failure remains recoverable without opening a paid provider session.
   const page=await browser.newPage();await page.addInitScript(()=>Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>{throw new DOMException('Denied','NotAllowedError');}}}));
   await page.goto(url+'/presentation1/');await page.locator('#p1-start').click();await page.waitForFunction(()=>document.querySelector('#p1-notice').textContent.includes('denied'));await page.locator('#p1-next').click();assert.equal(await page.locator('#p1-manual').getAttribute('aria-pressed'),'true');await page.close();
   console.log(`PASS ${name}: microphone permission denied recovery`);await browser.close();
   const recoveryBrowser=await engine.launch();browsers.push(recoveryBrowser);const cancel=await recoveryBrowser.newPage();await cancel.addInitScript(`(${fakeAudio.toString()})();window.p1WaitPermission=true;`);
   await cancel.goto(url+'/presentation1/');await cancel.locator('#p1-start').click();await cancel.waitForFunction(()=>typeof window.p1Allow==='function');await cancel.locator('#p1-start').click();await cancel.evaluate(()=>window.p1Allow());await cancel.waitForTimeout(100);assert.equal(await cancel.evaluate(()=>window.p1Tracks),0);assert.equal(await cancel.locator('#p1-start').textContent(),'Start presenting');
   await cancel.reload();await cancel.evaluate(()=>{window.p1WaitPermission=false;window.p1WaitResume=true;});await cancel.locator('#p1-start').click();await cancel.waitForFunction(()=>window.p1Tracks===1);await cancel.locator('#p1-start').click();await cancel.waitForFunction(()=>window.p1Tracks===0,{},{timeout:2000});
   await cancel.goto(url+'/presentation1/?disabled=1');assert(await cancel.locator('#p1-start').isDisabled());await cancel.locator('#p1-next').click();assert.equal(await cancel.locator('#p1-manual').getAttribute('aria-pressed'),'true');await recoveryBrowser.close();console.log(`PASS ${name}: cancelled permission/audio-startup cleanup and missing-service manual fallback`);
  }
 }catch(error){console.error(logs);throw error;}finally{for(const browser of browsers)await browser.close().catch(()=>{});server.kill();}
}
module.exports={fakeAudio,accessible};
if(require.main===module)main().catch(error=>{console.error(error);process.exitCode=1;});
