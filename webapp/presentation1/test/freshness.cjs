const {chromium,webkit}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const assert=require('node:assert/strict'),{spawn}=require('node:child_process'),path=require('node:path');
const base='http://127.0.0.1:8093';
const server=spawn(process.env.PRESENTATION1_TEST_PYTHON||'python',[path.join(__dirname,'serve.py')],{env:{...process.env,PYTHON_DOTENV_DISABLED:'1',PRESENTATION1_TEST_DECK:'azure',PRESENTATION1_TEST_PORT:'8093'},stdio:['ignore','ignore','pipe']});
let logs='';server.stderr.on('data',d=>logs+=d);let browser;
(async()=>{try{
 for(let i=0;i<100;i++){try{if((await fetch(base+'/presentation1/config')).ok)break;}catch{}await new Promise(r=>setTimeout(r,100));}
 for(const [name,engine] of [['chromium',chromium],['webkit',webkit]]){
  browser=await engine.launch({headless:true});const context=await browser.newContext({viewport:{width:390,height:844}}),page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(base+'/presentation1/');await page.waitForFunction(()=>document.querySelector('#p1-title').textContent.length>0);
  const original=await page.locator('#p1-title').textContent();
  assert.match((await page.request.get(base+'/presentation1/')).headers()['cache-control'],/no-cache/);
  const imports=await page.locator('script[type=importmap]').textContent();assert(Object.values(JSON.parse(imports).imports).every(url=>url.includes('rev=')));
  const moduleResponse=await page.request.get(base+Object.values(JSON.parse(imports).imports)[0]);assert.match(moduleResponse.headers()['cache-control'],/no-cache/);
  await page.evaluate(async()=>{await navigator.serviceWorker.ready; if(!navigator.serviceWorker.controller)await new Promise(resolve=>navigator.serviceWorker.addEventListener('controllerchange',resolve,{once:true}));});
  // A long-lived HTTP cache and old worker-cache content must not win over online updates.
  const before=await page.evaluate(async()=>await(await fetch('/static/__freshness.js')).text());
  await page.evaluate(async()=>{const c=await caches.open('proto-pwa-v2');await c.put('/static/__freshness.js',new Response('obsolete cache'));const b=await caches.open('proto-boot-v2');await b.put('/presentation1/static/js/__freshness.js',new Response('obsolete boot'));});
  await page.request.post(base+'/__test/version');
  const after=await page.evaluate(async()=>await(await fetch('/static/__freshness.js')).text());assert.notEqual(after,before);assert.notEqual(after,'obsolete cache');
  const boot=await page.evaluate(async()=>await(await fetch('/presentation1/static/js/__freshness.js')).text());assert.equal(boot,after);
  // Playwright WebKit offline mode blocks even worker-handled fetches; Chromium covers fallback.
  if(name==='chromium'){await context.setOffline(true);
  assert.equal(await page.evaluate(async()=>await(await fetch('/static/__freshness.js')).text()),after);
  assert.equal(await page.evaluate(async()=>await(await fetch('/presentation1/static/js/__freshness.js')).text()),after);
  await context.setOffline(false);}
  // A known old default migrates, while edited decks and rehearsals remain untouched.
  await page.evaluate(async()=>{
   const cfg=JSON.parse(document.querySelector('#p1-bootstrap').textContent),m=await import('/presentation1/static/js/deck-refresh.js');
   const old=structuredClone(cfg.deck);old[0].title='Older supplied presentation';
   const hash=await m.fingerprint(old);const current=cfg.deck;
   if(!await m.needsDefaultUpgrade({deck:old},current,[hash]))throw Error('known default did not upgrade');
   if(await m.needsDefaultUpgrade({deck:old,deckOrigin:'custom'},current,[hash]))throw Error('custom deck was replaced');
   if(await m.needsDefaultUpgrade({deck:old},current,[]))throw Error('unknown personal deck was replaced');
   if(!await m.needsDefaultUpgrade({deck:old,deckOrigin:'default',defaultDeckFingerprint:hash},current,[]))throw Error('future default did not upgrade');
   localStorage.setItem('presentation1-deck:'+cfg.scope,JSON.stringify({deck:old,deckOrigin:'default',defaultDeckFingerprint:hash,index:0,profile:{fixture:true},useProfile:true}));
   localStorage.setItem('rehearsal-preservation-check','keep');
  });
  await page.reload();await page.waitForFunction(expected=>document.querySelector('#p1-title').textContent===expected,original);
  assert.match(await page.locator('#p1-notice').textContent(),/updated/);
  assert(await page.evaluate(()=>Object.keys(localStorage).some(k=>k.endsWith(':previous-default'))));
  assert.equal(await page.evaluate(()=>localStorage.getItem('rehearsal-preservation-check')),'keep');
  await page.evaluate(()=>{const cfg=JSON.parse(document.querySelector('#p1-bootstrap').textContent),deck=structuredClone(cfg.deck);deck[0].title='My personal title';localStorage.setItem('presentation1-deck:'+cfg.scope,JSON.stringify({deck,index:0,deckOrigin:'custom'}));});
  await page.reload();await page.waitForFunction(()=>document.querySelector('#p1-title').textContent==='My personal title');
  for(const width of [375,390,430]){await page.setViewportSize({width,height:844});const bounds=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth}));assert(bounds.scroll<=bounds.width);}
  assert.deepEqual(errors,[]);console.log('PASS '+name+': fresh shared/boot assets, versioned module graph, default upgrade, custom preservation, phone layout');
  await context.close();await browser.close();browser=null;
 }
}catch(e){console.error(logs.slice(-5000));throw e;}finally{if(browser)await browser.close();server.kill();}})().catch(e=>{console.error(e);process.exitCode=1;});
