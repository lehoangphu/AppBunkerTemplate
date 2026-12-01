/* Real WAAPI, Range snapshots and UI preferences in Chromium/WebKit, not animation mocks. */
const {chromium,webkit}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const {accessible}=require('./ux.cjs'),assert=require('node:assert/strict'),{spawn}=require('node:child_process'),path=require('node:path'),os=require('node:os');
const base=process.env.P1_TRANSITION_BASE_URL||'http://127.0.0.1:8092';
async function checkArtwork(page){
 const result=await page.evaluate(async()=>{
  const deck=JSON.parse(document.getElementById('p1-bootstrap').textContent).deck;
  const visual=document.getElementById('p1-visual'),next=document.getElementById('p1-next'),prev=document.getElementById('p1-prev');
  const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
  const tokenBounds=(label,token)=>{
   const range=document.createRange(),offset=label.textContent.indexOf(token);
   range.setStart(label.firstChild,offset);range.setEnd(label.firstChild,offset+token.length);
   return range.getBoundingClientRect();
  };
  const app=document.getElementById('p1-app').getBoundingClientRect();
  const orbAmount=tokenBounds(visual.querySelector('.v-amount'),'$150');
  const fliesBetween=(word,from,to)=>{
   const frames=word?.getAnimations()[0]?.effect.getKeyframes();
   return word?.dataset.motion==='reuse'&&frames?.length===2&&frames.every(f=>f.opacity==='1')&&
    Math.abs(Number(word.dataset.fromX)-(from.left-app.left))<.5&&Math.abs(Number(word.dataset.fromY)-(from.top-app.top))<.5&&
    Math.abs(Number(word.dataset.toX)-(to.left-app.left))<.5&&Math.abs(Number(word.dataset.toY)-(to.top-app.top))<.5;
  };
  const issues=[];let agenda,architecture,progressive,modelFrom,modelFlight;
  for(let i=1;i<deck.length;i++){
   next.click();await frame();
   const layer=document.querySelector('.p1-transition-layer');
   const words=[...layer?.querySelectorAll('[data-motion-source=artwork]:not([data-motion=outgoing])')||[]];
   const names=words.map(word=>word.dataset.word);
   const labels=[...visual.querySelectorAll('*')].filter(e=>e.childNodes.length===1&&e.firstChild.nodeType===Node.TEXT_NODE&&/[\p{L}\p{N}]/u.test(e.textContent)&&e.getBoundingClientRect().width>0);
   const unmasked=labels.filter(e=>(e instanceof SVGTextElement?getComputedStyle(e).fill:getComputedStyle(e).webkitTextFillColor)!=='rgba(0, 0, 0, 0)');
   if(!words.length||unmasked.length)issues.push([i,deck[i].visual,unmasked.map(e=>e.textContent)]);
   if(!words.every(word=>{
    const frames=word.getAnimations()[0]?.effect.getKeyframes();
    return frames?.some(f=>f.transform!==frames[0].transform);
   }))issues.push([i,deck[i].visual,'artwork word did not move']);
   if(deck[i].visual==='agenda'){
    const badges=[...visual.querySelectorAll('.v-agenda-number')],label=visual.querySelector('li strong');
    const word=words.find(w=>w.dataset.word==='intelligence'),bounds=tokenBounds(label,'intelligence');
    const agendaAmount=tokenBounds(label,'$150');
    const scale=new DOMMatrixReadOnly(getComputedStyle(visual.firstElementChild).transform).a;
    agenda={
     topicWords:['intelligence','architecture','endless'].every(value=>names.includes(value)),
     badgeColors:badges.every(badge=>words.some(word=>word.textContent===badge.textContent&&word.style.color===getComputedStyle(badge).color)),
     outgoing:!!layer?.querySelector('[data-motion-source=artwork][data-motion=outgoing][data-word=credit]'),
     fitted:Math.abs(parseFloat(word?.style.fontSize)-parseFloat(getComputedStyle(label).fontSize)*scale)<.05,
     positioned:Math.abs(parseFloat(word?.style.left)-(bounds.left-app.left))<.5&&Math.abs(parseFloat(word?.style.top)-(bounds.top-app.top))<.5,
     creditFromOrb:fliesBetween(words.find(w=>w.dataset.word==='150'),orbAmount,agendaAmount),
     orbDoesNotScatter:!layer?.querySelector('[data-motion-source=artwork][data-motion=outgoing][data-word="150"]')
    };
    prev.click();await frame();
    const returnedOrb=tokenBounds(visual.querySelector('.v-amount'),'$150');
    agenda.creditToOrb=fliesBetween(document.querySelector('[data-motion-source=artwork][data-word="150"][data-motion=reuse]'),agendaAmount,returnedOrb);
    next.click();await frame();
   }else if(deck[i].visual==='architecture'&&deck[i].part===1){
    architecture={svgLabel:names.includes('github'),diagramMoves:!!visual.getAnimations()[0]?.effect.getKeyframes()[0].transform?.includes('scale(')};
   }else if(deck[i].visual==='pipeline'){
    modelFrom=tokenBounds(visual.querySelector('.v-pipeline .v-card strong'),'MODEL');
   }else if(deck[i].visual==='foundry'){
    const modelTo=tokenBounds(visual.querySelector('.v-foundry .v-card strong'),'MODEL');
    modelFlight=fliesBetween(words.find(word=>word.dataset.word==='model'),modelFrom,modelTo);
   }else if(deck[i].visual==='horizon'&&deck[i].part===0){
    progressive={hidden:!names.includes('workflows')};
   }else if(deck[i].visual==='horizon'&&deck[i].part===1){
    const previousSatellite=layer?.querySelector('.p1-motion-visual .v-satellite');
    progressive.revealed=names.includes('workflows');
    progressive.hiddenInClone=!!previousSatellite&&getComputedStyle(previousSatellite).display==='none';
    progressive.outgoingHidden=!layer?.querySelector('[data-motion-source=artwork][data-motion=outgoing][data-word="workflows"]');
   }
  }
  while(!prev.disabled)prev.click();
  return {issues,agenda,architecture,progressive,modelFlight};
 });
 assert.deepEqual(result.issues,[],'visible artwork text should fly on every reveal');
 assert.deepEqual(result.agenda,{topicWords:true,badgeColors:true,outgoing:true,fitted:true,positioned:true,creditFromOrb:true,orbDoesNotScatter:true,creditToOrb:true});
 assert.deepEqual(result.architecture,{svgLabel:true,diagramMoves:true});
 assert.equal(result.modelFlight,true,'the MODEL label must fly from its overview card to its Step 1 card');
 assert.deepEqual(result.progressive,{hidden:true,hiddenInClone:true,revealed:true,outgoingHidden:true});
}
async function main(){
 const server=process.env.P1_TRANSITION_BASE_URL?null:spawn(process.env.PRESENTATION1_TEST_PYTHON||'python',[path.join(__dirname,'serve.py')],{env:{...process.env,PYTHON_DOTENV_DISABLED:'1',PRESENTATION1_TEST_DECK:'azure',PRESENTATION1_TEST_PORT:'8092'},stdio:['ignore','ignore','pipe']});let logs='';server?.stderr.on('data',d=>logs=(logs+d).slice(-4000));let browser,lastPage;
 try{
  for(let i=0;i<150;i++){try{if((await fetch(base+'/presentation1/config')).ok)break;}catch{}await new Promise(r=>setTimeout(r,40));}
  for(const [name,engine] of [['chromium',chromium],['webkit',webkit]]){
   browser=await engine.launch();
   for(const [width,height] of [[375,667],[430,932],[844,390],[1440,900]].filter(([w])=>!process.env.P1_TRANSITION_WIDTH||w===Number(process.env.P1_TRANSITION_WIDTH))){
    const page=await browser.newPage({viewport:{width,height},serviceWorkers:'block',reducedMotion:'no-preference'}),errors=[];lastPage=page;page.on('pageerror',e=>errors.push(e.message));await page.goto(base+'/presentation1/');await page.bringToFront();await page.evaluate(()=>document.fonts.ready);await page.waitForTimeout(150);
    const settled=()=>page.waitForFunction(()=>!document.querySelector('.p1-transition-layer'));
    const choose=async style=>{await page.locator('#p1-more').click();await page.locator('#p1-notes').click();if(!await page.locator('#p1-animation').evaluate(e=>e.closest('details').open))await page.getByText('Slide animations',{exact:true}).click();await page.locator('#p1-animation').selectOption(style);await page.locator('#p1-script [data-close]').click();};
    assert.equal(await page.locator('.p1-transition-layer').count(),0);
    await checkArtwork(page);await settled();
    assert.equal(await page.locator('.p1-motion-ink-hidden').count(),0,'artwork text remained masked after settling');
    for(const style of ['scatter','cascade','glide','fade']){
     if(style!=='scatter')await choose(style);
     await page.locator('#p1-next').click();await page.locator('.p1-transition-layer').waitFor();const layer=await page.locator('.p1-transition-layer').elementHandle();
     await page.waitForFunction(()=>document.querySelector('#p1-title').getAnimations().length>0);
     assert.equal(await page.locator('.p1-transition-layer').getAttribute('data-style'),style);
     const words=await page.locator('.p1-motion-word').evaluateAll(nodes=>nodes.map(n=>n.getAnimations()[0]?.effect.getKeyframes()).filter(Boolean));
     assert(words.some(f=>f[0].opacity==='0'&&f.at(-1).opacity==='1'),'missing incoming words');
     assert(words.some(f=>f[0].opacity==='1'&&f.at(-1).opacity==='0'),'missing outgoing words');
     if(style==='scatter')assert(new Set(words.map(f=>f.at(-1).transform)).size>5,'outgoing words did not scatter');
     if(style==='fade'){
      const art=await page.locator('[data-motion-source=artwork]').evaluateAll(nodes=>nodes.map(n=>n.getAnimations()[0]?.effect.getKeyframes()));
      assert(art.length&&art.every(frames=>frames?.every(f=>f.transform===frames[0].transform)),'dissolve should fade artwork words without moving them');
     }
     const timings=await page.locator('.p1-motion-word').evaluateAll(nodes=>nodes.flatMap(n=>n.getAnimations().map(a=>({kind:n.dataset.motion,timing:a.effect.getTiming(),frames:a.effect.getKeyframes()}))));
     assert(timings.some(a=>a.timing.duration>=1050),'words are still too fast');
     assert(timings.every(a=>a.timing.easing.includes('0.45')||a.frames.some(f=>f.easing.includes('0.45'))),'missing acceleration/deceleration');
     const visualTiming=await page.locator('#p1-visual').evaluate(e=>e.getAnimations()[0].effect.getTiming());assert(visualTiming.duration>=1300,'visual fade is too short');
     assert.equal(await page.locator('#p1-title').count(),1,'duplicate canonical IDs');
     assert.equal(await page.locator('.p1-transition-layer').getAttribute('aria-hidden'),'true');
     assert.equal(await page.locator('.p1-transition-layer').evaluate(e=>getComputedStyle(e).pointerEvents),'none');await accessible(page);
     assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.documentElement.scrollHeight<=innerHeight),'animation leaked document scroll');
     if(style==='scatter'&&[375,1440].includes(width)){await page.waitForTimeout(250);await page.screenshot({path:path.join(os.tmpdir(),`p1-fluid-${name}-${width}-mid.png`)});}
     // Session/mode repaints must not restart the same slide transition.
     await page.locator('#p1-manual').click();assert(await layer.evaluate(e=>!document.querySelector('.p1-transition-layer')||document.querySelector('.p1-transition-layer')===e),'mode repaint restarted a transition');
     await settled();assert.equal(await page.locator('#p1-title').evaluate(e=>getComputedStyle(e).opacity),'1');
    }
    await choose('scatter');for(let i=0;i<5;i++)await page.keyboard.press(i%2?'ArrowLeft':'ArrowRight');
    assert.equal(await page.locator('.p1-transition-layer').count(),1);await settled();
    await page.keyboard.press('ArrowRight');await page.locator('.p1-transition-layer').waitFor();await page.emulateMedia({reducedMotion:'reduce'});await settled();
    assert.equal(await page.locator('#p1-title').evaluate(e=>getComputedStyle(e).opacity),'1');
    assert.equal(await page.locator('.p1-motion-ink-hidden').count(),0,'reduced motion did not restore artwork text');
    await page.keyboard.press('ArrowRight');assert.equal(await page.locator('.p1-transition-layer').count(),0);
    await page.emulateMedia({reducedMotion:'no-preference'});await choose('none');await page.keyboard.press('ArrowRight');assert.equal(await page.locator('.p1-transition-layer,.p1-motion-ink-hidden').count(),0);
    await page.reload();await page.locator('#p1-more').click();await page.locator('#p1-notes').click();await page.getByText('Slide animations',{exact:true}).click();assert.equal(await page.locator('#p1-animation').inputValue(),'none');await page.locator('#p1-script [data-close]').click();
    if(width===375){
     const deck=await page.locator('#p1-bootstrap').evaluate(e=>JSON.parse(e.textContent).deck);deck[0].transition='fade';deck[1].transition='cascade';
     await page.locator('#p1-more').click();await page.locator('#p1-notes').click();await page.locator('#p1-edit').click();await page.locator('#p1-import-file').setInputFiles({name:'animated.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({deck}))});await page.waitForFunction(()=>document.querySelector('#p1-edit-error').textContent.includes('Deck opened'));await page.locator('#p1-edit-form button[type=submit]').click();await settled();
     await page.keyboard.press('ArrowRight');await page.locator('.p1-transition-layer[data-style=cascade]').waitFor();await settled();await page.keyboard.press('ArrowLeft');await page.locator('.p1-transition-layer[data-style=fade]').waitFor();await settled();
     await page.reload();await page.locator('#p1-more').click();await page.locator('#p1-notes').click();await page.locator('#p1-edit').click();assert.equal(await page.locator('#p1-edit-transition').inputValue(),'fade');await page.locator('#p1-editor [data-close]').click();
     await page.emulateMedia({reducedMotion:'reduce'});await choose('scatter');
     const stock=deck.findIndex(s=>s.visual==='personal'&&s.part===0);for(let i=0;i<stock;i++)await page.keyboard.press('ArrowRight');
     await page.emulateMedia({reducedMotion:'no-preference'});await page.waitForTimeout(100);await page.keyboard.press('ArrowRight');await page.locator('.p1-motion-visual svg').waitFor({state:'attached'});
     assert(await page.locator('.p1-motion-visual').evaluate(e=>[...e.querySelectorAll('[fill]')].every(n=>{const m=n.getAttribute('fill').match(/^url\(#(.+)\)$/);return !m||Boolean(document.getElementById(m[1]));})),'snapshot SVG reference broke');await settled();
    }
    if(width===375||width===1440){
     await choose('scatter');
     const deck=[0,1].map(i=>({title:'Orbit orbit',body:'Moon comet',script:'A clear rehearsal script remains unchanged.',cue:'A clear rehearsal script',group:'matching-'+i}));
     await page.locator('#p1-more').click();await page.locator('#p1-notes').click();await page.locator('#p1-edit').click();await page.locator('#p1-import-file').setInputFiles({name:'matching.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({deck}))});await page.waitForFunction(()=>document.querySelector('#p1-edit-error').textContent.includes('Deck opened'));await page.locator('#p1-edit-form button[type=submit]').click();await settled();
     await page.keyboard.press('ArrowRight');await page.waitForFunction(()=>document.querySelectorAll('.p1-motion-word[data-motion=reuse][data-word=orbit]').length===2);
     const matches=await page.locator('.p1-motion-word[data-motion=reuse][data-word=orbit]').evaluateAll(nodes=>nodes.map(n=>({from:Number(n.dataset.fromX),to:Number(n.dataset.toX),frames:n.getAnimations()[0].effect.getKeyframes(),timing:n.getAnimations()[0].effect.getTiming()})));
     assert(matches.every(m=>Math.abs(m.from-m.to)>2),'duplicate words did not swap positions');assert.equal(new Set(matches.map(m=>m.to)).size,2,'one destination was reused twice');assert(matches.every(m=>m.frames.every(f=>f.opacity==='1')&&m.timing.duration>=1500),'reused words blinked or moved too fast');
     const loop=await page.locator('.p1-motion-word[data-motion=loop][data-word=moon]').evaluate(n=>n.getAnimations()[0].effect.getKeyframes());assert.equal(loop.length,3);assert.notEqual(loop[1].transform,loop[2].transform);assert.equal(loop[0].opacity,'1');assert.equal(loop[2].opacity,'1');
     await page.screenshot({path:path.join(os.tmpdir(),`p1-word-morph-${name}-${width}.png`)});await settled();
    }
    assert.deepEqual(errors,[]);await accessible(page);console.log(`PASS ${name} ${width}x${height}: artwork words across all reveals, eased motion, matching, reversal, presets and reduced motion`);await page.close();
   }
   await browser.close();browser=null;
  }
 }catch(error){if(lastPage&&!lastPage.isClosed())console.error(await lastPage.evaluate(()=>({hidden:document.hidden,part:document.querySelector('#p1-slide')?.dataset.part,layer:document.querySelector('.p1-transition-layer')?.getBoundingClientRect().toJSON(),title:document.querySelector('#p1-title')?.textContent,preference:document.querySelector('#p1-animation')?.value,reduced:matchMedia('(prefers-reduced-motion: reduce)').matches})));console.error(logs);throw error;}finally{await browser?.close();server?.kill();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
