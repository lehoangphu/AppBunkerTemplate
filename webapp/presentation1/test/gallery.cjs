/* Authored talk, recording/replay/learning, and recovery through actual app modules and sockets. */
const {chromium,webkit}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const {fakeAudio,accessible}=require('./ux.cjs');const assert=require('node:assert/strict');const {spawn}=require('node:child_process');const path=require('node:path');const os=require('node:os');const fs=require('node:fs');
const base='http://127.0.0.1:8091',delay=ms=>new Promise(r=>setTimeout(r,ms));
const activationTitle='Step 0: Activate $150 Azure Credit';
async function until(fn,msg){for(let i=0;i<120;i++){if(await fn())return;await delay(40);}throw Error(msg);}
async function checkActivation(page){
 assert.equal(await page.locator('#p1-title').textContent(),activationTitle);
 assert.deepEqual(await page.locator('.v-activation strong').allTextContents(),['Monthly allowance','Spending protection','Paying beyond $150','Permitted workloads']);
 const link=page.getByRole('link',{name:'Open activation instructions'});
 const url=await link.getAttribute('href');
 assert.equal(url,'https://microsoft.sharepoint.com/teams/AELBootCamp/SitePages/Activating-Your-Azure-Visual-Studio-FTE-Subscription.aspx');
 assert.equal(await link.locator('.p1-activation-url').textContent(),url);
 assert.equal(await link.getAttribute('target'),'_blank');
 const layout=await link.evaluate(e=>{
  const stage=document.getElementById('p1-slide-content'),slot=document.getElementById('p1-visual');
  const scene=slot.firstElementChild;
  const bounds=slot.getBoundingClientRect(),r=e.getBoundingClientRect();
  const gap=r.top-scene.querySelector('.v-activation').getBoundingClientRect().bottom;
  const urlRange=document.createRange();urlRange.selectNodeContents(e.querySelector('.p1-activation-url'));
  const lines=[...urlRange.getClientRects()];
  return {
   hit:r.width>=44&&r.height>=44&&document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('a')===e,
   gap,fullWidth:Math.abs(r.width-stage.clientWidth)<1,
   urlFits:lines.length>0&&lines.every(line=>line.left>=r.left-1&&line.right<=r.right+1&&line.top>=r.top-1&&line.bottom<=r.bottom+1),
   scrolled:stage.scrollHeight>stage.clientHeight+3,
   clipped:[...scene.querySelectorAll('li')].some(card=>{
    const r=card.getBoundingClientRect();
    return r.left<bounds.left-1||r.right>bounds.right+1||r.top<bounds.top-1||r.bottom>bounds.bottom+1;
   }),
   fontSize:parseFloat(getComputedStyle(scene.querySelector('small')).fontSize)*new DOMMatrixReadOnly(getComputedStyle(scene).transform).a,
  };
 });
 assert(layout.hit&&layout.gap>=-.5&&layout.gap<=16.5&&layout.fullWidth&&layout.urlFits&&!layout.scrolled&&!layout.clipped&&layout.fontSize>=12,`activation slide must fit legibly with a full-width link just below the cards: ${JSON.stringify(layout)}`);
}
async function checkActivationUpgrade(page,slides){
 const legacyRows=await page.locator('#p1-bootstrap').evaluate(node=>JSON.parse(node.textContent).legacySlideRows);
 const previous=slides.flatMap(slide=>slide.visual==='activation'?[]:legacyRows[slide.visual]??[slide]);
 const load=async (deck,index=2)=>{
  await page.locator('#p1-bootstrap').evaluate((node,{deck,index})=>{
   const {scope}=JSON.parse(node.textContent);
   localStorage.setItem(`presentation1-deck:${scope}`,JSON.stringify({deck,index,manual:true,animation:'none'}));
  },{deck,index});
  await page.reload();
 };
 await load(previous);
 assert.equal(await page.locator('#p1-slide-count').textContent(),'4 / 23');
 assert.equal(await page.locator('#p1-title').textContent(),previous[2].title);
 assert.equal(await page.locator('#p1-animation').inputValue(),'none');
 await page.locator('#p1-prev').click();
 assert.equal(await page.locator('#p1-title').textContent(),activationTitle);
 await load(previous,4);
 assert.equal(await page.locator('#p1-slide-count').textContent(),'6 / 23');
 assert.equal(await page.locator('#p1-title').textContent(),'An endpoint becomes an agent.');
 assert.equal(await page.locator('#p1-slide').getAttribute('data-visual'),'harness-intro');
 await load(previous,6);
 assert.equal(await page.locator('#p1-slide-count').textContent(),'7 / 23');
 assert.equal(await page.locator('#p1-title').textContent(),'Connect the agent to Azure.');
 await load(previous,9);
 assert.equal(await page.locator('#p1-slide-count').textContent(),'8 / 23');
 assert.equal(await page.locator('#p1-title').textContent(),'Now make it useful.');
 previous[2].title='My edited setup';
 await load(previous);
 assert.equal(await page.locator('#p1-slide-count').textContent(),'3 / 32');
 assert.equal(await page.locator('#p1-title').textContent(),'My edited setup');
}
async function checkFoundry(page){
 assert.equal(await page.locator('#p1-title').textContent(),'Allocate your first Azure Foundry');
 assert.match(await page.locator('#p1-deck-label').textContent(),/^Part 1: Step 1 /);
 assert.match(await page.locator('#p1-body').textContent(),/gpt-6-luna.*\n.*Central US \(centralus\)/);
 const foundry=page.locator('.v-foundry');
 assert.equal(await foundry.locator('.v-card strong').textContent(),'MODEL');
 assert.equal(await foundry.locator('.v-card small').textContent(),'Think');
 assert.match(await foundry.locator('figcaption').textContent(),/Earlier deployment example: gpt-5.6-luna/);
 const layout=await foundry.locator('img').evaluate(async image=>{
  await image.decode();
  const stage=document.getElementById('p1-slide-content'),outer=stage.getBoundingClientRect();
  const slot=document.getElementById('p1-visual').getBoundingClientRect();
  const card=document.querySelector('.v-foundry .v-card').getBoundingClientRect();
  const photo=image.getBoundingClientRect(),figure=image.parentElement.getBoundingClientRect();
  return {
   farLeft:Math.abs(card.left-outer.left)<1&&card.right<photo.left,
   naturalSize:[image.naturalWidth,image.naturalHeight],
   contained:getComputedStyle(image).objectFit==='contain'&&[card,figure,photo].every(r=>
    [outer,slot].every(box=>r.left>=box.left-1&&r.right<=box.right+1&&r.top>=box.top-1&&r.bottom<=box.bottom+1)),
   photoHeight:Math.min(photo.height,photo.width*image.naturalHeight/image.naturalWidth),
   scrolled:stage.scrollHeight>stage.clientHeight+3,
  };
 });
 assert.deepEqual(layout.naturalSize,[1788,1082],'the slide must use the full screenshot frame');
 assert(layout.farLeft&&layout.contained&&layout.photoHeight>=90&&!layout.scrolled,`Step 1 must fit with MODEL on the far left and the entire screenshot visible: ${JSON.stringify(layout)}`);
}
async function checkHarnessIntro(page){
 assert(await page.locator('#p1-slide .p1-narrative').isHidden());
 assert.equal(await page.locator('.v-harness-copy').textContent(),'Github Copilot App has great support for private LLM endpoints, better than  Codex and Claude');
 const layout=await page.locator('.v-harness-intro img').evaluate(async image=>{
  await image.decode();
  const stage=document.getElementById('p1-slide-content'),slot=document.getElementById('p1-visual').getBoundingClientRect();
  const diagram=document.querySelector('.v-harness').getBoundingClientRect();
  const copy=document.querySelector('.v-harness-copy').getBoundingClientRect(),photo=image.getBoundingClientRect();
  const below=photo.top>=Math.max(diagram.bottom,copy.bottom)-1&&Math.abs(photo.width-slot.width)<1;
  const beside=photo.left>=Math.max(diagram.right,copy.right)-1&&Math.abs(photo.top-diagram.top)<1;
  return {
   topLeft:Math.abs(diagram.left-slot.left)<1&&Math.abs(diagram.top-slot.top)<1,
   placement:below||beside,
   sharedTopRow:below&&copy.left>=diagram.right&&copy.top<diagram.bottom,
   contained:getComputedStyle(image).objectFit==='contain'&&[diagram,copy,photo].every(r=>
    r.left>=slot.left-1&&r.right<=slot.right+1&&r.top>=slot.top-1&&r.bottom<=slot.bottom+1),
   naturalSize:[image.naturalWidth,image.naturalHeight],
   photoWidth:Math.min(photo.width,photo.height*image.naturalWidth/image.naturalHeight),
   photoHeight:Math.min(photo.height,photo.width*image.naturalHeight/image.naturalWidth),
   scrolled:stage.scrollHeight>stage.clientHeight+3,
  };
 });
 assert.deepEqual(layout.naturalSize,[1688,908],'the Model providers screenshot must use the full frame');
 assert(layout.topLeft&&layout.placement&&layout.contained&&layout.photoHeight>=110&&!layout.scrolled,`Step 2 needs the top-left diagram and a fully visible screenshot: ${JSON.stringify(layout)}`);
 return layout;
}
function fakeRecording(){
 window.p1RecordedContent='';
 window.MediaRecorder=class{
  static isTypeSupported(){return true;}constructor(){this.state='inactive';this.mimeType='audio/webm';this.number=0;}
  chunk(){const text=`audio-part-${++this.number};`;window.p1RecordedContent+=text;this.ondataavailable?.({data:new Blob([text],{type:this.mimeType})});}
  start(){this.state='recording';this.timer=setInterval(()=>{if(this.state==='recording')this.chunk();},80);}
  requestData(){this.chunk();}pause(){this.state='paused';}resume(){this.state='recording';}
  stop(){this.chunk();this.state='inactive';clearInterval(this.timer);if(!window.p1MissingStop)setTimeout(()=>this.onstop?.(),0);}
 };
 const play=new WeakSet();
 HTMLMediaElement.prototype.play=function(){play.add(this);this.dispatchEvent(new Event('play'));return Promise.resolve();};
 HTMLMediaElement.prototype.pause=function(){if(play.has(this)){play.delete(this);this.dispatchEvent(new Event('pause'));}};
 Object.defineProperty(HTMLMediaElement.prototype,'paused',{get(){return !play.has(this);}});
 const times=new WeakMap();Object.defineProperty(HTMLMediaElement.prototype,'currentTime',{get(){return times.get(this)||0;},set(value){times.set(this,value);}});
}
async function main(){
 const server=spawn(process.env.PRESENTATION1_TEST_PYTHON||'python',[path.join(__dirname,'serve.py')],{env:{...process.env,PYTHON_DOTENV_DISABLED:'1',PRESENTATION1_TEST_DECK:'azure',PRESENTATION1_TEST_PORT:'8091'},stdio:['ignore','ignore','pipe']});let logs='';server.stderr.on('data',d=>logs=(logs+d).slice(-7000));const browsers=[];let lastPage;
 try{
  await until(async()=>{try{return (await fetch(base+'/presentation1/config')).ok;}catch{return false;}},'fixture startup');
  for(const [name,engine] of [['chromium',chromium],['webkit',webkit]]){
   const browser=await engine.launch();browsers.push(browser);
   for(const [width,height] of [[375,667],[390,844],[430,932],[844,390],[1440,900]]){
    const page=await browser.newPage({viewport:{width,height},serviceWorkers:'block',reducedMotion:'reduce'});const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(base+'/presentation1/');
    const slides=await page.locator('#p1-bootstrap').evaluate(e=>JSON.parse(e.textContent).deck);assert.equal(slides.length,28);
    const startsSlide=(slide,i)=>!['playbook','native-gallery'].includes(slide.visual)||slides[i-1]?.visual!==slide.visual||slides[i-1]?.group!==slide.group;
    const overflow=[];let topicColors;
    for(let i=0;i<slides.length;i++){
     assert.equal(await page.locator('#p1-slide-count').textContent(),`${slides.slice(0,i+1).filter(startsSlide).length} / ${slides.filter(startsSlide).length}`);
     assert.equal(await page.locator('#p1-title').textContent(),slides[i].title);assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.documentElement.scrollHeight<=innerHeight),'document overflow');
     await accessible(page);
     const bounds=await page.locator('#p1-slide-content').evaluate(e=>({height:e.clientHeight,scroll:e.scrollHeight}));if(bounds.scroll>bounds.height+3)overflow.push(i);
     if(i===1){
      assert.equal(await page.locator('#p1-title').textContent(),"Today's agenda");
      assert.deepEqual(await page.locator('.v-agenda li strong').allTextContents(),[
       'The setup: Turn $150 into intelligence','The basic architecture of intelligent apps','The possibilities are endless',
      ]);
      await page.waitForFunction(()=>document.querySelector('#p1-visual > .v-scene')?.style.transform.startsWith('scale'));
      const visible=await page.locator('#p1-visual').evaluate(e=>{
       const slot=e.getBoundingClientRect();
       return [...e.querySelectorAll('li')].every(item=>{
        const rect=item.getBoundingClientRect();
        return rect.left>=slot.left-1&&rect.right<=slot.right+1&&rect.top>=slot.top-1&&rect.bottom<=slot.bottom+1;
       });
      });
      assert(visible&&bounds.scroll<=bounds.height+3,'agenda cards must fit without scrolling or clipping');
      topicColors=await page.locator('.v-agenda-number').evaluateAll(nodes=>nodes.map(node=>getComputedStyle(node).color));
      assert.equal(new Set(topicColors).size,3,'each agenda card needs a distinct accent');
      if(width===390){
       await page.locator('#p1-more').click();await page.locator('#p1-notes').click();
       assert.match(await page.locator('#p1-note-title').textContent(),/^Slide 2: Today's agenda/);
       await page.locator('#p1-edit').click();
       assert.equal(await page.locator('#p1-edit-slide option:checked').textContent(),'2. Three topics');
       await page.locator('#p1-editor [data-close]').click();
      }
     }
     if(i===2)await checkActivation(page);
     else if(i===1||i===3)assert(await page.locator('#p1-activation-link').isHidden());
     if(i===4)await checkFoundry(page);
     if(i===5){
      await checkHarnessIntro(page);
      if(width===1440){
       await page.setViewportSize({width:1016,height:975});
       const preview=await checkHarnessIntro(page);
       assert(preview.sharedTopRow&&preview.photoWidth>=720,`the preview needs a larger screenshot below the diagram and comparison: ${JSON.stringify(preview)}`);
       await page.setViewportSize({width,height});
      }
     }
     const topic=slides[i].topic;
     assert.equal(await page.locator('#p1-slide').getAttribute('data-topic'),topic?.toString()??null);
     if(topic){
      assert.match(await page.locator('#p1-deck-label').textContent(),new RegExp(`^Part ${topic}: `));
      assert.equal(await page.locator('#p1-deck-label').evaluate(node=>getComputedStyle(node).color),topicColors[topic-1]);
      assert(await page.locator('.p1-slide-top').evaluate(header=>{
       const [label,count]=[...header.children].map(node=>node.getBoundingClientRect());
       return label.right<=count.left+1&&count.right<=header.getBoundingClientRect().right+1;
      }),'part heading must clear the slide counter');
     }
     if((width===375||width===390||width===844)&&[0,1,2,4,5,8,9,10,16,19,21,23,26,28].includes(i))await page.screenshot({path:path.join(os.tmpdir(),`p1-talk-${name}-${width}-${i}.png`)});
     if(i<slides.length-1)await page.keyboard.press('ArrowRight');
    }
    if(width===390)await checkActivationUpgrade(page,slides);
    assert.deepEqual(errors,[]);console.log(`PASS ${name} ${width}x${height}: all ${slides.length} slides, unobscured controls, no document overflow; bounded stage-scroll states: ${overflow.join(',')||'none'}`);
    await page.close();
   }
   const context=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block',acceptDownloads:true});const page=await context.newPage();lastPage=page;await page.addInitScript(fakeAudio);await page.addInitScript(fakeRecording);const received=[];page.on('websocket',ws=>ws.on('framereceived',e=>{try{received.push(JSON.parse(e.payload));}catch{}}));const errors=[];page.on('pageerror',e=>errors.push(e.message));
   const emit=async data=>assert.equal((await page.request.post(base+'/__test/event',{data})).status(),200);
   await page.goto(base+'/presentation1/');await page.bringToFront();await page.locator('#p1-rehearse').click();await page.locator('#p1-record').click();await page.waitForFunction(()=>document.querySelector('#p1-app').dataset.recording==='true');
   await until(()=>received.some(e=>e.t==='ready'&&e.rehearsal),'rehearsal hello');
   await emit({type:'session.input_transcript.delta',delta:'I turn this little credit into useful everyday applications'});await page.waitForFunction(()=>document.querySelector('#p1-caption').textContent.includes('applications'));
   await page.locator('#p1-next').click();assert.equal(await page.locator('#p1-slide').getAttribute('data-part'),'1');
   await emit({type:'session.input_transcript.delta',delta:' Start by activating the monthly Azure benefit for development and testing'});await page.waitForFunction(()=>document.querySelector('#p1-caption').textContent.includes('testing'));await page.locator('#p1-next').click();
   await emit({type:'session.input_transcript.delta',delta:' Hey Copilot please explain this'});await emit({type:'session.output_audio.delta',delta:Buffer.alloc(2400).toString('base64')});await page.waitForTimeout(100);assert.equal(await page.evaluate(()=>p1Played),0,'Copilot spoke during rehearsal');
   await page.bringToFront();await page.locator('#p1-rehearse').click();await page.waitForFunction(()=>document.querySelector('#p1-record-status').textContent.startsWith('Recording'));await page.locator('#p1-pause').click({delay:120});await page.waitForFunction(()=>document.querySelector('#p1-record-status').textContent.startsWith('Paused'));await page.locator('#p1-rehearsal [data-close]').click();await page.locator('#p1-next').click();await page.locator('#p1-prev').click();await page.locator('#p1-rehearse').click();await page.locator('#p1-pause').click({delay:120});await page.waitForFunction(()=>document.querySelector('#p1-record-status').textContent.startsWith('Recording'));await page.locator('#p1-rehearsal [data-close]').click();
   await page.locator('#p1-start').click();await page.locator('#p1-rehearsal[open]').waitFor();await page.waitForFunction(()=>p1Tracks===0);assert.match(await page.locator('#p1-take-summary').textContent(),/2 usable/);
   const original=await page.evaluate(()=>p1RecordedContent);await page.waitForFunction(()=>document.querySelector('#p1-backup-status').textContent.includes('Private rehearsal'));
   await page.locator('#p1-activate-cues').click();assert(await page.locator('#p1-use-profile').isChecked());await page.reload();await page.locator('#p1-rehearse').click();await page.waitForFunction(()=>document.querySelector('#p1-take-audio').getAttribute('src')?.startsWith('blob:'));
   const downloadPromise=page.waitForEvent('download');await page.locator('#p1-download-take').click();assert.equal(fs.readFileSync(await (await downloadPromise).path()).toString(),original,'audio bytes changed after reload');
   await page.locator('#p1-watch-take').click();assert.equal(await page.locator('#p1-rehearsal').evaluate(e=>e.open),false);await page.locator('#p1-rehearse').click();
   // Replay seeks use captured event positions, including a same-slide reveal.
   await page.locator('#p1-take-audio').evaluate(e=>{e.play();e.currentTime=0;e.dispatchEvent(new Event('timeupdate'));});assert.equal(await page.locator('#p1-slide').getAttribute('data-part'),'0');
   await page.locator('#p1-take-audio').evaluate(e=>{e.currentTime=100;e.dispatchEvent(new Event('timeupdate'));e.pause();});assert.equal(await page.locator('#p1-title').textContent(),activationTitle);
   await page.locator('#p1-rehearsal [data-close]').click();await page.locator('#p1-prev').click();await page.locator('#p1-prev').click();await page.locator('#p1-auto').click();await page.locator('#p1-start').click();await page.waitForFunction(()=>document.querySelector('#p1-app').dataset.listening==='true');
   await until(()=>received.some(e=>e.t==='ready'&&e.learnedCues===2&&!e.rehearsal),'deck-bound learned profile rejected');
   await page.waitForTimeout(100);
   await emit({type:'session.input_transcript.delta',delta:"Today's agenda has three topics"});await page.waitForTimeout(100);assert.equal(await page.locator('#p1-slide').getAttribute('data-part'),'0','prepared script overrode a learned transition');
   await emit({type:'session.input_transcript.delta',delta:' I turn this little credit into useful everyday applications'});await page.waitForFunction(()=>document.querySelector('#p1-slide').dataset.part==='1');
   await page.locator('#p1-manual').click();await emit({type:'session.input_transcript.delta',delta:' Start by activating the monthly Azure benefit for development and testing'});await page.waitForTimeout(100);assert.equal(await page.locator('#p1-slide').getAttribute('data-part'),'1');
   await page.locator('#p1-start').click();await page.waitForFunction(()=>p1Tracks===0);await page.locator('#p1-more').click();await page.locator('#p1-notes').click();await page.locator('#p1-edit').click();await page.locator('#p1-edit-script').fill('A deliberately changed script invalidates previous rehearsal anchors.');await page.locator('#p1-edit-form button[type=submit]').click();
   await page.locator('#p1-rehearse').click();assert(await page.locator('#p1-use-profile').isDisabled());assert(await page.locator('#p1-restore-take').isVisible());assert.deepEqual(errors,[]);
   console.log(`PASS ${name}: record/pause/reload/exact download, synchronized reveal replay, learned cue authority, manual override and deck invalidation`);await context.close();
   for(const fault of ['quota','missing-stop']){
    const page=await browser.newPage({viewport:{width:390,height:844},serviceWorkers:'block'});await page.addInitScript(fakeAudio);await page.addInitScript(fakeRecording);
    if(fault==='quota')await page.addInitScript(()=>{const put=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(){throw new DOMException('Fixture quota','QuotaExceededError');};});
    else await page.addInitScript(()=>{window.p1MissingStop=true;const timeout=setTimeout;window.setTimeout=(fn,ms,...args)=>timeout(fn,ms===8000?40:ms,...args);});
    await page.goto(base+'/presentation1/?disabled=1');await page.locator('#p1-rehearse').click();await page.locator('#p1-record').click();await page.waitForFunction(()=>document.querySelector('#p1-app').dataset.recording==='true');await page.waitForTimeout(130);await page.locator('#p1-start').click();await page.waitForFunction(()=>p1Tracks===0&&!document.querySelector('#p1-record').disabled);assert(await page.locator('#p1-download-take').isVisible());if(fault==='quota')assert.match(await page.locator('#p1-backup-status').textContent(),/unavailable/);await page.close();console.log(`PASS ${name}: ${fault} unlocks controls and keeps downloadable audio`);
   }
   await browser.close();
  }
 }catch(error){if(lastPage&&!lastPage.isClosed())console.error(await lastPage.evaluate(()=>({visibility:document.visibilityState,status:document.querySelector('#p1-record-status')?.textContent,notice:document.querySelector('#p1-notice')?.textContent})));console.error(logs);throw error;}finally{for(const browser of browsers)await browser.close().catch(()=>{});server.kill();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
