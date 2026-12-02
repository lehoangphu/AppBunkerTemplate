import {wordKey,matchWords} from "./word-matching.js";
/* Paint-only word/visual transitions. Canonical slide text stays intact and selectable. */
export const TRANSITIONS={scatter:'Scatter & gather',cascade:'Soft cascade',glide:'Cinematic glide',fade:'Simple dissolve',none:'No animation'};
const $=id=>document.getElementById(id),motion=matchMedia('(prefers-reduced-motion: reduce)');
const EASE='cubic-bezier(.45,0,.55,1)';
const HIDDEN_INK='p1-motion-ink-hidden';
let previous=null,active=null,serial=0;
const signature=slide=>JSON.stringify([slide.title,slide.body,slide.group,slide.part,slide.label,slide.section,slide.visual,slide.topic]);
const roots=()=>['p1-deck-label','p1-slide-count','p1-state-label','p1-title','p1-body'].map($).filter(Boolean);
export function cancelTransition(){
 if(!active)return;cancelAnimationFrame(active.frame);clearTimeout(active.timer);
 for(const animation of active.animations)animation.cancel();
 for(const label of active.ink)label.classList.remove(HIDDEN_INK);
 active.layer.remove();active=null;
}
function animate(run,element,frames,options){
 run.end=Math.max(run.end,(options.duration||0)+(options.delay||0));
 const animation=element.animate(frames,{fill:'both',easing:EASE,...options});run.animations.push(animation);return animation;
}
function textStyle(copy,css,scale=1){
 for(const property of ['fontFamily','fontSize','fontWeight','fontStyle','fontStretch','fontVariant','fontVariantNumeric','letterSpacing','lineHeight','color','textTransform','textShadow','direction'])copy.style[property]=css[property];
 if(scale!==1)for(const property of ['fontSize','letterSpacing']){
  const size=parseFloat(css[property]);if(Number.isFinite(size))copy.style[property]=`${size*scale}px`;
 }
}
function place(copy,rect,box){Object.assign(copy.style,{left:`${rect.left-box.left}px`,top:`${rect.top-box.top}px`,width:`${rect.width}px`,height:`${rect.height}px`});}
const overlaps=(a,b)=>a.width>0&&a.height>0&&a.right>b.left&&a.left<b.right&&a.bottom>b.top&&a.top<b.bottom;
function artFragments(range,text,token,limit){
 const word=token[0],start=token.index;
 range.setStart(text,start);range.setEnd(text,start+word.length);
 const boxes=range.getClientRects();
 if(boxes.length<=1)return boxes.length?[[word,boxes[0],wordKey(word)]]:[];
 if(boxes.length>limit)return null;
 // A long terminal command can wrap mid-word. Animate its rendered line fragments without matching them as words.
 const offsets=[start],parts=[];
 for(const char of word)offsets.push(offsets.at(-1)+char.length);
 for(let first=0;first<offsets.length-1;){
  if(parts.length===limit)return null;
  range.setStart(text,offsets[first]);
  let low=first+1,high=offsets.length-1;
  while(low<high){
   const mid=Math.ceil((low+high)/2);range.setEnd(text,offsets[mid]);
   if(range.getClientRects().length<=1)low=mid;else high=mid-1;
  }
  range.setEnd(text,offsets[low]);parts.push([text.data.slice(offsets[first],offsets[low]),range.getBoundingClientRect(),'']);
  first=low;
 }
 return parts;
}
function snapshotArtWords(visual,clip,budget,emit){
 const ink=new Set(),scene=visual.firstElementChild;
 if(visual.hidden||!scene)return ink;
 const transform=getComputedStyle(scene).transform,artScale=transform==='none'?1:new DOMMatrixReadOnly(transform).a;
 const slot=visual.getBoundingClientRect(),walker=document.createTreeWalker(scene,NodeFilter.SHOW_TEXT),range=document.createRange();
 let text;
 while(budget>0&&(text=walker.nextNode())){
  const label=text.parentElement;
  // Only mask whole text leaves; keep graphical glyphs, shapes, and card backgrounds in the artwork.
  if(label.firstChild!==label.lastChild||!/[\p{L}\p{N}]/u.test(text.data))continue;
  const css=getComputedStyle(label);
  if(css.visibility!=='visible'||!overlaps(label.getBoundingClientRect(),slot))continue;
  const words=[];let fits=true;
  for(const token of text.data.matchAll(/\S+/gu)){
   const fragments=artFragments(range,text,token,budget-words.length);
   if(!fragments){fits=false;break;}
   for(const part of fragments)if(overlaps(part[1],slot)&&overlaps(part[1],clip))words.push(part);
   if(words.length>budget){fits=false;break;}
  }
  // Oversized custom labels retain their usual artwork fade rather than showing partial text.
  if(!fits||!words.length)continue;
  let opacity=Number(css.opacity);
  for(let parent=label.parentElement;parent!==visual;parent=parent.parentElement)opacity*=Number(getComputedStyle(parent).opacity);
  if(!opacity)continue;
  const svg=label instanceof SVGTextElement,scale=svg?(label.getScreenCTM()?.a??artScale):artScale;
  const appearance={scale,opacity,svg,art:true,focal:label.hasAttribute('data-motion-focal')};
  for(const [word,bounds,key] of words)emit(word,bounds,css,key,appearance);
  ink.add(label);budget-=words.length;
 }
 return ink;
}
function snapshotWords(run,visual){
 const copies=[];let budget=160;
 const clip=$('p1-slide-content').getBoundingClientRect();
 const add=(element,rect,key,opacity=1,focal=false)=>{
  place(element,rect,run.box);element.dataset.word=key;
  copies.push({element,key,opacity,focal,x:rect.left-run.box.left,y:rect.top-run.box.top,width:rect.width,height:rect.height});
 };
 const emit=(text,bounds,css,key,{scale=1,opacity=1,svg=false,art=false,focal=false}={})=>{
  const copy=document.createElement('span');copy.className='p1-motion-word';copy.textContent=text;
  textStyle(copy,css,scale);copy.style.lineHeight=`${bounds.height}px`;
  if(svg)copy.style.color=css.fill;
  if(art)copy.dataset.motionSource='artwork';
  add(copy,bounds,key,opacity,focal);
 };
 for(const root of roots()){
  const css=getComputedStyle(root),rect=root.getBoundingClientRect();if(!rect.width||!rect.height||css.display==='none')continue;
  const tokens=[...root.textContent.matchAll(/\S+/gu)];
  if(tokens.length>budget){
   const copy=document.createElement('div');copy.className='p1-motion-word p1-motion-paragraph';copy.textContent=root.textContent;textStyle(copy,css);add(copy,rect,'');continue;
  }
  budget-=tokens.length;
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),range=document.createRange();let text;
  while((text=walker.nextNode()))for(const token of text.textContent.matchAll(/\S+/gu)){
   range.setStart(text,token.index);range.setEnd(text,token.index+token[0].length);const bounds=range.getBoundingClientRect();
   // Snapshot visible words only when custom slide text has an internal scroll area.
   if(root.id==='p1-body'&&!overlaps(bounds,clip))continue;
   emit(token[0],bounds,getComputedStyle(text.parentElement),wordKey(token[0]));
  }
 }
 const ink=snapshotArtWords(visual,clip,budget,emit);
 run.layer.append(...copies.map(word=>word.element));
 return {words:copies,ink};
}
function snapshotVisual(run,visual,ink){
 if(visual.hidden||!visual.firstElementChild||visual.querySelector("iframe"))return null;
 const copy=visual.cloneNode(true),rect=visual.getBoundingClientRect(),ids=new Map();
 for(const element of [copy,...copy.querySelectorAll('[id]')])if(element.id){const old=element.id,next=`p1-motion-${run.id}-${old}`;ids.set(old,next);element.id=next;}
 for(const element of [copy,...copy.querySelectorAll('*')])for(const attr of [...element.attributes]){
  let value=attr.value;for(const [old,next] of ids){value=value.replaceAll(`url(#${old})`,`url(#${next})`);if(value===`#${old}`)value=`#${next}`;}if(value!==attr.value)element.setAttribute(attr.name,value);
 }
 const originals=[visual,...visual.querySelectorAll('*')],copies=[copy,...copy.querySelectorAll('*')];
 originals.forEach((element,i)=>{
  if(element.getAnimations().length){const css=getComputedStyle(element);for(const property of ['opacity','transform','strokeDashoffset'])copies[i].style[property]=css[property];}
  if(ink.has(element))copies[i].classList.add(HIDDEN_INK);
 });
 copy.classList.add('p1-motion-visual');place(copy,rect,run.box);
 // Freeze the fitted art layout; animation transforms belong to its outer snapshot.
 const scene=copy.firstElementChild,source=visual.firstElementChild;
 for(const property of ['height','flex','maxHeight','transform','transformOrigin'])scene.style[property]=getComputedStyle(source)[property];
 run.layer.prepend(copy);return copy;
}
function wordFrames(style,incoming,position,total,run,direction,opacity){
 const duration=style==='scatter'?1400:style==='cascade'?1100:style==='glide'?1250:1050;
 let x=0,y=0,rotation=0,delay=0;
 if(style==='scatter'){
  const angle=Math.random()*Math.PI*2,distance=Math.hypot(run.box.width,run.box.height)+100;
  x=Math.cos(angle)*distance;y=Math.sin(angle)*distance;rotation=(Math.random()-.5)*40;delay=incoming?180+Math.random()*140:Math.random()*100;
 }else if(style==='cascade'){y=incoming?38:-28;delay=(position/Math.max(total,1))*180+(incoming?120:0);}
 else if(style==='glide'){x=direction*(incoming?90:-90);delay=incoming?160:0;}
 else delay=incoming?140:0;
 const away={opacity:0,transform:`translate3d(${x}px,${y}px,0) rotate(${rotation}deg)`},home={opacity,transform:'translate3d(0,0,0) rotate(0deg)'};
 return {frames:incoming?[away,home]:[home,away],options:{duration:incoming?duration:Math.min(duration,1100),delay}};
}
function reuseWord(run,from,to,stationary){
 const word=to.element,dx=from.x-to.x,dy=from.y-to.y,sx=from.width/Math.max(1,to.width),sy=from.height/Math.max(1,to.height);
 const start={opacity:from.opacity,transform:`translate3d(${dx}px,${dy}px,0) scale(${sx},${sy})`,color:from.element.style.color,fontWeight:from.element.style.fontWeight};
 const end={opacity:to.opacity,transform:'translate3d(0,0,0) scale(1,1)',color:word.style.color,fontWeight:word.style.fontWeight};
 word.style.transformOrigin='top left';word.dataset.motion=stationary?'loop':'reuse';
 for(const [key,value] of Object.entries({fromX:from.x,fromY:from.y,toX:to.x,toY:to.y}))word.dataset[key]=String(value);
 from.element.remove();
 if(stationary){
  const angle=Math.random()*Math.PI*2,reach=30+Math.random()*20;
  animate(run,word,[{...start,offset:0,easing:EASE},{offset:.5,transform:`translate3d(${dx+Math.cos(angle)*reach}px,${dy+Math.sin(angle)*reach}px,0) scale(${(sx+1)/2},${(sy+1)/2})`,easing:EASE},{...end,offset:1}],{duration:1500,delay:60,easing:'linear'});
 }else animate(run,word,[start,end],{duration:1500,delay:60});
}
export function beginTransition(slide,direction=1,preferred='scatter'){
 const next=signature(slide);if(next===previous)return()=>{};
 const first=previous===null;previous=next;cancelTransition();
 const returningFromEnding=direction<0&&$('p1-slide').dataset.group==='ending'&&slide.group==='native-builds';
 const style=returningFromEnding?preferred:slide.visual==="playbook"?"none":slide.transition||preferred;
 if(first||motion.matches||document.hidden||style==='none'||!TRANSITIONS[style]||!Element.prototype.animate)return()=>{};
 const app=$('p1-app'),layer=document.createElement('div');layer.className='p1-transition-layer';layer.dataset.style=style;layer.setAttribute('aria-hidden','true');layer.inert=true;app.append(layer);
 const run={id:++serial,layer,box:app.getBoundingClientRect(),animations:[],ink:[],frame:0,timer:0,end:0};active=run;
 const visual=$('p1-visual'),before=visual.getBoundingClientRect(),{words:outgoing,ink}=snapshotWords(run,visual);
 const oldVisual=snapshotVisual(run,visual,ink);
 const morph=$('p1-slide').dataset.visual==='architecture'&&$('p1-slide').dataset.part==='0'&&slide.visual==='architecture'&&slide.part===1;
 return()=>{
  run.frame=requestAnimationFrame(()=>{
   if(active!==run)return;
   // Word destinations use settled geometry. Leave chart drawing, waves and other artwork effects running.
   for(const animation of visual.getAnimations({subtree:true}))
    if(animation.animationName==='v-rise'||['opacity','transform'].includes(animation.transitionProperty))animation.finish();
   const {words:incoming,ink}=snapshotWords(run,visual);
   run.ink=ink;for(const label of ink)label.classList.add(HIDDEN_INK);
   const pairs=style==='fade'?[]:matchWords(outgoing,incoming),usedOld=new Set(),usedNext=new Set();
   for(const pair of pairs){usedOld.add(pair.from);usedNext.add(pair.to);reuseWord(run,outgoing[pair.from],incoming[pair.to],pair.stationary);}
   outgoing.forEach((word,i)=>{if(usedOld.has(i))return;word.element.dataset.motion='outgoing';const {frames,options}=wordFrames(style,false,i,outgoing.length,run,direction,word.opacity);animate(run,word.element,frames,options);});
   incoming.forEach((word,i)=>{if(usedNext.has(i))return;word.element.dataset.motion='incoming';const {frames,options}=wordFrames(style,true,i,incoming.length,run,direction,word.opacity);animate(run,word.element,frames,options);});
   if(oldVisual)animate(run,oldVisual,[{opacity:1},{opacity:0}],{duration:850});
   const after=visual.getBoundingClientRect();
   const start={opacity:0},end={opacity:1};
   if(morph&&style!=='fade'&&after.width&&after.height){start.transform=`translate(${before.x-after.x}px,${before.y-after.y}px) scale(${before.width/after.width},${before.height/after.height})`;end.transform='none';}
   animate(run,visual,[start,end],{duration:morph?1500:1300,delay:180});
   const endTime=run.end;for(const root of roots())animate(run,root,[{opacity:0},{opacity:0}],{duration:endTime});
   run.timer=setTimeout(()=>{if(active===run)cancelTransition();},endTime+60);
  });
 };
}
motion.addEventListener('change',cancelTransition);
document.addEventListener('visibilitychange',()=>{if(document.hidden)cancelTransition();});
$('p1-slide-content').addEventListener('scroll',cancelTransition);
window.addEventListener('resize',cancelTransition);window.addEventListener('pagehide',cancelTransition);
