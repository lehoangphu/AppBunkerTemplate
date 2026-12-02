export function slidePicker(root,jump){
 const trigger=root.querySelector("#p1-slide-count");
 const panel=root.querySelector("#p1-slide-options");
 const header=root.closest(".p1-slide-top");
 let starts=[], buttons=[], current=1, highlighted=0, open=false, pinned=false, touchId=null;

 function highlight(number){
  if(number===highlighted)return;
  buttons[highlighted-1]?.classList.remove("is-highlighted");
  highlighted=number;
  buttons[number-1]?.classList.add("is-highlighted");
 }
 function size(){
  panel.style.setProperty("--picker-width",header.clientWidth+"px");
  panel.style.setProperty("--picker-collapsed",trigger.offsetWidth+"px");
 }
 function paint(){
  size();
  buttons=starts.map((_,index)=>{
   const number=index+1,item=document.createElement("button"),label=document.createElement("span");
   item.type="button";
   item.dataset.slideNumber=number;
   item.setAttribute("aria-label","Slide "+number);
   if(number===current)item.setAttribute("aria-current","page");
   label.textContent=number;item.append(label);
   return item;
  });
  // Keep hit areas fixed. Narrower end slots cover more slides per pixel near
  // the ends of the strip, while the endpoints themselves always stay put.
  panel.style.gridTemplateColumns=buttons.map((_,index)=>{
   const distance=Math.abs(2*index/Math.max(1,buttons.length-1)-1);
   return `${1.12-.34*distance**2}fr`;
  }).join(" ");
  panel.style.setProperty("--picker-ideal",Math.max(64,buttons.length*38)+"px");
  panel.replaceChildren(...buttons);highlighted=0;highlight(current);
 }
 function show(){
  if(open||!starts.length)return;
  open=true;paint();panel.inert=false;
  root.classList.add("is-open");trigger.setAttribute("aria-expanded","true");
 }
 function hide(){
  open=false;pinned=false;touchId=null;panel.inert=true;
  root.classList.remove("is-open");trigger.setAttribute("aria-expanded","false");
 }
 function choose(number){
  if(!open||!buttons[number-1])return;
  hide();trigger.focus({preventScroll:true});jump(starts[number-1]);
 }
 function numberAt(x){
  // Use the unscaled button boxes so magnification cannot change selection.
  const index=buttons.findIndex(item=>x<item.getBoundingClientRect().right);
  return index<0?buttons.length:index+1;
 }
 root.addEventListener("pointerenter",event=>{if(event.pointerType==="mouse")show();});
 root.addEventListener("pointerleave",event=>{
  if(event.pointerType==="mouse"&&!pinned&&!panel.contains(document.activeElement))hide();
 });
 trigger.addEventListener("click",event=>{
  if(pinned){hide();return;}
  show();pinned=true;
  if(event.detail===0)buttons[current-1]?.focus();
 });
 panel.addEventListener("pointermove",event=>{
  if(event.pointerType==="mouse"||event.pointerId===touchId)highlight(numberAt(event.clientX));
 });
 panel.addEventListener("pointerdown",event=>{
  if(event.pointerType!=="touch"||!event.isPrimary)return;
  event.preventDefault();touchId=event.pointerId;
  panel.setPointerCapture(touchId);highlight(numberAt(event.clientX));
 });
 panel.addEventListener("pointerup",event=>{
  if(event.pointerId===touchId){event.preventDefault();choose(numberAt(event.clientX));}
 });
 panel.addEventListener("pointercancel",event=>{if(event.pointerId===touchId){touchId=null;highlight(current);}});
 panel.addEventListener("click",event=>{
  const item=event.target.closest("button[data-slide-number]");
  if(item)choose(Number(item.dataset.slideNumber));
 });
 panel.addEventListener("focusin",event=>{
  const number=Number(event.target.dataset.slideNumber);
  if(number)highlight(number);
 });
 root.addEventListener("keydown",event=>{
  if(!open)return;
  const number=Number(event.target.dataset.slideNumber)||highlighted;
  const target={ArrowLeft:number-1,ArrowUp:number-1,ArrowRight:number+1,ArrowDown:number+1,
   Home:1,End:starts.length,PageUp:number-5,PageDown:number+5}[event.key];
  if(event.key==="Escape"){event.preventDefault();hide();trigger.focus();}
  else if(target!==undefined){event.preventDefault();buttons[Math.max(1,Math.min(buttons.length,target))-1]?.focus();}
 });
 root.addEventListener("focusout",event=>{
  if(event.relatedTarget&&!root.contains(event.relatedTarget))hide();
 });
 document.addEventListener("pointerdown",event=>{if(open&&!root.contains(event.target))hide();});
 new ResizeObserver(()=>{if(open)size();}).observe(header);
 return {update(next,number){
  const changed=current!==number||starts.length!==next.length;
  starts=next;current=number;
  trigger.textContent=`${current} / ${starts.length}`;
  trigger.setAttribute("aria-label",`Slide ${current} of ${starts.length}. Choose a slide.`);
  if(open&&changed)paint();
 }};
}
