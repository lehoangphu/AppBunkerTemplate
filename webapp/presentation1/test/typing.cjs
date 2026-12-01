const {chromium,webkit}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const assert=require('node:assert/strict'),{spawn}=require('node:child_process'),path=require('node:path'),fs=require('node:fs');
const base='http://127.0.0.1:8094';
const server=spawn(process.env.PRESENTATION1_TEST_PYTHON||'python',[path.join(__dirname,'serve.py')],{env:{...process.env,PYTHON_DOTENV_DISABLED:'1',PRESENTATION1_TEST_DECK:'azure',PRESENTATION1_TEST_PORT:'8094'},stdio:['ignore','ignore','pipe']});let logs='',browser;server.stderr.on('data',d=>logs+=d);
(async()=>{try{
 for(let i=0;i<100;i++){try{if((await fetch(base+'/presentation1/config')).ok)break;}catch{}await new Promise(r=>setTimeout(r,100));}
 for(const [name,engine] of [['chromium',chromium],['webkit',webkit]]){
  browser=await engine.launch({headless:true});
  for(const [width,height] of [[375,667],[390,844],[430,932],[844,390],[1440,900]]){
   const page=await browser.newPage({viewport:{width,height},serviceWorkers:'block'}),errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.goto(base+'/presentation1/');await page.waitForFunction(()=>document.querySelector('#p1-title').textContent.length>0);
   await page.locator('#p1-more').click();await page.locator('#p1-notes').click();await page.getByText('Slide animations',{exact:true}).click();await page.locator('#p1-animation').selectOption('none');await page.locator('#p1-script [data-close]').click();
   for(let i=0;i<9;i++)await page.locator('#p1-next').click();
   await page.waitForSelector('.v-playbook-laptop');
   assert.equal(await page.locator('.v-playbook-hand').evaluateAll(hands=>hands.flatMap(h=>h.getAnimations()).length),0);
   const layout=await page.evaluate(()=>{
    const laptop=document.querySelector('.v-playbook-laptop').getBoundingClientRect(),person=document.querySelector('.v-playbook-person').getBoundingClientRect(),stage=document.querySelector('#p1-visual').getBoundingClientRect(),terminal=document.querySelector('.v-playbook-terminal').getBoundingClientRect();
    return {laptopWidth:laptop.width,inside:laptop.left>=stage.left-1&&laptop.right<=stage.right+1&&laptop.top>=stage.top-1&&laptop.bottom<=stage.bottom+1,clear:terminal.bottom<=person.top+5,overflow:document.documentElement.scrollWidth>innerWidth||document.documentElement.scrollHeight>innerHeight};
   });assert(layout.laptopWidth>=40,JSON.stringify(layout));assert(layout.inside,JSON.stringify(layout));assert(layout.clear,JSON.stringify(layout));assert(!layout.overflow);
   await page.locator('#p1-next').click();await page.waitForSelector('.v-typing');
   const observations=await page.evaluate(async()=>{
    const sides=new Set(),lengths=new Set();
    for(let i=0;i<25;i++){
     for(const side of ['left','right'])if(document.querySelector('.v-playbook-hand-'+side).getAnimations().length)sides.add(side);
     lengths.add(document.querySelector('.v-playbook-command').textContent.length);await new Promise(r=>setTimeout(r,20));
    }
    return {sides:[...sides],lengths:[...lengths]};
   });assert.equal(observations.sides.length,2);assert(observations.lengths.length>2);
   if(name==='chromium'&&[390,1440].includes(width))await page.screenshot({path:path.join(process.env.TEMP||'Q:/temp',`presentation1-laptop-${width}.png`)});
   await page.waitForFunction(()=>!document.querySelector('.v-typing'));
   assert.equal(await page.locator('.v-playbook-hand,.v-playbook-key').evaluateAll(parts=>parts.flatMap(p=>p.getAnimations()).length),0);
   await page.locator('#p1-next').click();await page.waitForSelector('.v-typing');await page.locator('#p1-prev').click();
   assert.equal(await page.locator('.v-typing').count(),0);
   assert.equal(await page.locator('.v-playbook-hand,.v-playbook-key').evaluateAll(parts=>parts.flatMap(p=>p.getAnimations()).length),0);
   await page.emulateMedia({reducedMotion:'reduce'});await page.locator('#p1-next').click();assert.equal(await page.locator('.v-typing').count(),0);
   for(let i=0;i<4;i++)await page.locator('#p1-next').click();
   assert.equal(await page.locator('#p1-title').textContent(),'How I use a single WebApp to build my own Collection of Apps');
   assert.match(await page.locator('#p1-slide-count').textContent(),/^11 \/ /);
   await page.waitForSelector('.v-playbook-laptop');
   const prompt=await page.locator('.v-playbook-command').textContent();
   for(const term of ['portfolio of smaller apps','prefixed with the app name','AGENTS.md','Microsoft Foundry','Azure Speech','(ACS)'])assert(prompt.includes(term));
   if(width===390)await page.emulateMedia({reducedMotion:'no-preference'});
   await page.locator('#p1-next').click();
   assert.equal(await page.locator('#p1-title').textContent(),'Cost Control');
   assert.match(await page.locator('#p1-slide-count').textContent(),/^12 \/ /);
   assert.equal(await page.locator('.v-arch-off').count(),0);
   const costCommand=page.locator('.v-playbook-command'),webCost=page.locator('[data-cost-line="0"]'),dbCost=page.locator('[data-cost-line="1"]');
   const webLine='The web apps cost $12 per month.',dbLine='The database costs $20 per month.';
   if(width===390){
    assert.equal(await webCost.isVisible(),false);
    assert.equal(await dbCost.isVisible(),false);
    await webCost.waitFor({state:'visible'});
    assert.equal(await dbCost.isVisible(),false);
    assert((await costCommand.textContent()).startsWith(webLine));
    await dbCost.waitFor({state:'visible'});
    assert((await costCommand.textContent()).startsWith(`${webLine}\n${dbLine}`));
   }
   await page.waitForFunction(()=>!document.querySelector('.v-typing'));
   assert.equal(await costCommand.textContent(),`${webLine}\n${dbLine}\nTotal monthly cost is less than $50.`);
   assert.equal(await costCommand.evaluate(el=>getComputedStyle(el).whiteSpace),'pre-wrap');
   assert.equal(await webCost.textContent().then(text=>text.trim()),'$12');
   assert.equal(await dbCost.textContent().then(text=>text.trim()),'$20');
   assert(await webCost.isVisible()&&await dbCost.isVisible());
   assert(await page.locator('.v-playbook-prompt').evaluate(el=>el.scrollHeight<=el.clientHeight+1));
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.documentElement.scrollHeight<=innerHeight));
   if(name==='chromium'&&[390,1440].includes(width))await page.screenshot({path:path.join(process.env.TEMP||'Q:/temp',`presentation1-cost-${width}.png`)});
   await page.emulateMedia({reducedMotion:'reduce'});await page.locator('#p1-next').click();
   assert.match(await page.locator('#p1-slide-count').textContent(),/^13 \/ /);
   await page.locator('#p1-prev').click();assert(await dbCost.isVisible());
   assert.deepEqual(errors,[]);console.log(`PASS ${name} ${width}x${height}: laptop visible, hands alternate with text, finish/back/reduced-motion rest, no overflow`);await page.close();
  }
  await browser.close();browser=null;
 }
}catch(error){console.error(logs.slice(-2000));throw error;}finally{if(browser)await browser.close();server.kill();}})().catch(error=>{console.error(error);process.exitCode=1;});
