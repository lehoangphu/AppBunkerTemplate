/* Code-native presentation artwork. No remote assets, executable deck markup or GPU dependency. */
const $=id=>document.getElementById(id);
const node=(tag,cls,text)=>{const n=document.createElement(tag);n.className=cls;if(text!==undefined)n.textContent=text;return n;};
const lines=body=>body.split("\n").map(line=>line.trim()).filter(Boolean);
const svg=(body,label)=>{const box=node("div","v-svg");box.innerHTML=`<svg viewBox="0 0 600 360" role="img" aria-label="${label}">${body}</svg>`;return box;};
const card=(title,text,icon="✦")=>{const n=node("div","v-card");n.append(node("span","v-symbol",icon),node("strong","",title),node("small","",text));return n;};
function modelCard(){
 const box=card("MODEL","Think","◈");
 for(const label of box.querySelectorAll("strong, small"))label.dataset.motionFocal="";
 return box;
}
function architecture(showCosts=false){
 const nodes=[
  ["GitHub",16,89],["WebApp",240,89],["Database",464,89],
  ["Foundry",16,246],["Azure Speech",240,246],["ACS",464,246]
 ];
 const server=(x,label,step)=>`<g data-arch-step="${step}">
  <rect x="${x}" y="41" width="144" height="134" rx="18" fill="#102b35" stroke="#77a8a0" stroke-dasharray="5 4"/>
  <text x="${x+72}" y="71" text-anchor="middle" fill="#bdd4d5" font-size="14">${label}</text>
 </g>`;
 let body=server(228,"App Server",2)+server(452,"Database Server",3);
 body+='<defs><marker id="v-arch-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10Z" fill="#a5f0d2"/></marker></defs>';
 const links=[["M136 121H238",2],["M360 121H462",3],["M300 153V205H76V244",4],
  ["M300 153V244",5],["M300 153V205H524V244",5]];
 for(const [path,step] of links){
  body+=`<g class="v-arch-link" data-arch-step="${step}">`;
  body+=`<path d="${path}" fill="none" stroke="#a5f0d2" stroke-opacity=".45" stroke-width="2" marker-end="url(#v-arch-arrow)"/>
   <path class="v-arch-flow" d="${path}" pathLength="120" aria-hidden="true"/></g>`;
 }
 nodes.forEach(([label,x,y],index)=>{body+=`<g class="v-arch-node" data-arch-step="${Math.min(index+1,5)}"><rect x="${x}" y="${y}" width="120" height="64" rx="15"/><text x="${x+60}" y="${y+38}" text-anchor="middle">${label}</text></g>`;});
 if(showCosts){
  for(const [index,x,service] of [[0,300,"Web apps"],[1,524,"Database"]]){
   body+=`<g class="v-arch-cost" data-cost-line="${index}" data-service="${service}" role="img" hidden>
    <rect x="${x-63}" y="4" width="126" height="32" rx="12"/>
    <text x="${x}" y="27" text-anchor="middle"></text>
   </g>`;
  }
 }
 return svg(body,"GitHub connects to WebApp inside App Server. WebApp connects to Database inside Database Server, Foundry, Azure Speech, and ACS.");
}
function playbook(showCosts){
 const scene=node("div","v-playbook");
 const station=node("div","v-playbook-station");
 const terminal=node("div","v-playbook-terminal");
 terminal.append(node("div","v-playbook-chrome","●  ●  ●"),node("div","v-playbook-prompt"));
 const person=node("div","v-playbook-person");
 person.innerHTML=`<svg viewBox="0 0 190 126" role="img" aria-label="Presenter typing on a laptop">
  <path d="M15 120h164M34 54v51h43" fill="none" stroke="#587782" stroke-width="6" stroke-linecap="round"/>
  <path d="M51 89h26l13 27M57 89l9 27" fill="none" stroke="#91b6e5" stroke-width="12" stroke-linecap="round"/>
  <path d="M49 90l9-39 22 5 1 34Z" fill="#9ce8ca"/>
  <path d="M66 43c-10-4-12-15-7-23 7-10 23-9 28 1l1 8 5 7-6 2-1 6c-1 3-6 4-13 2l-3 8-10-3Z" fill="#e7aa7c"/>
  <path d="M60 39c-9-6-7-20 1-25 9-7 24-4 28 7l-11 1-7 8-4-2-1 9Z" fill="#212b45"/>
  <circle cx="83" cy="29" r="1.3" fill="#212b45"/>
  <path d="M83 87h95M97 87v33M170 87v33" fill="none" stroke="#8bb0ba" stroke-width="5" stroke-linecap="round"/>
  <g class="v-playbook-laptop">
   <path d="M105 80h51l19-39 4 1-19 43h-55q-3 0-3-3Z" fill="#91b4c6"/>
   <path d="m158 80 18-37M106 84h50" fill="none" stroke="#cee4ec" stroke-width="1.5" stroke-linecap="round"/>
   <path d="M111 79h5m3 0h5m3 0h5m3 0h5m3 0h5" stroke="#557889" stroke-width="2" stroke-linecap="round"/>
  </g>
  <g class="v-playbook-hand v-playbook-hand-right">
   <path d="M76 57l16 14 33 2q5 0 9 4" fill="none" stroke="#cf926c" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <g class="v-playbook-hand v-playbook-hand-left">
   <path d="M65 60l16 18 34-4q5 0 9 3" fill="none" stroke="#e7aa7c" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <g fill="none" stroke="#ffe39b" stroke-width="1.6" stroke-linecap="round">
   <path class="v-playbook-key v-playbook-key-left" d="m121 67-2-4m7 3 1-5m3 7 4-3"/>
   <path class="v-playbook-key v-playbook-key-right" d="m134 66-1-4m6 4 2-5m2 8 4-2"/>
  </g>
 </svg>`;
 station.append(terminal,person);scene.append(station,architecture(showCosts));return scene;
}
function appDemo(group){
 const scene=node("div","v-app-demo");
 const controls=node("div","v-app-demo-controls");
 controls.setAttribute("role","group");
 controls.setAttribute("aria-label","Choose an app to demo");
 const phone=node("div","v-app-demo-phone");
 const screen=node("div","v-app-demo-screen");
 const frame=node("iframe","v-app-demo-frame");
 const apps=group==="more-app-demos"?[
  ["Story Maker","/story_maker"],
  ["Book Reader","/bookreader"],
  ["Stock Simulator","/stocksim"],
  ["Second Brain","/secondbrain"]
 ]:[
  ["App Bunker","/"],
  ["Music Note Learning","/music_note_learning"],
  ["Reading Grade 2","/reading_grade_2"],
  ["Math Skill","/math_skill"]
 ];
 const buttons=apps.map(([label,path])=>{
  const button=node("button","",label);
  button.type="button";
  button.setAttribute("aria-pressed","false");
  const url=new URL(path,"https://appbunker.org").href;
  button.onclick=()=>{
   if(frame.getAttribute("src")===url)return;
   for(const option of controls.children)option.setAttribute("aria-pressed",String(option===button));
   frame.title=label+" live demo";
   frame.src=url;
  };
  return button;
 });
 controls.append(...buttons);
 screen.append(frame);
 phone.append(screen);
 scene.append(controls,phone);
 buttons[0].click();
 return scene;
}
function videoComparison(){
 const comparison=node("div","v-video-comparison");
 for(const [name,file] of [["Codex Mobile","codex-mobile"],["Master Builder","master-builder"]]){
  const panel=node("div","v-video-panel"),title=node("strong","",name);
  const video=node("video","");
  video.src=new URL("../images/"+file+"-demo.mp4",import.meta.url).href;
  video.preload="metadata";
  video.playsInline=true;
  video.setAttribute("aria-label",name+" demo");
  const timeline=node("input","v-video-timeline");
  timeline.type="range";
  timeline.min="0";
  timeline.max="0";
  timeline.step="0.01";
  timeline.disabled=true;
  timeline.setAttribute("aria-label",name+" video timeline");
  const timeText=seconds=>Math.floor(seconds/60)+":"+String(Math.floor(seconds%60)).padStart(2,"0");
  const sync=()=>{
   if(!Number.isFinite(video.duration)||video.duration<=0)return;
   timeline.disabled=false;
   timeline.max=String(video.duration);
   timeline.value=String(video.currentTime);
   timeline.setAttribute("aria-valuetext",timeText(video.currentTime)+" of "+timeText(video.duration));
  };
  video.addEventListener("loadedmetadata",sync);
  video.addEventListener("timeupdate",sync);
  timeline.addEventListener("input",()=>{
   video.pause();
   video.currentTime=timeline.valueAsNumber;
   sync();
  });
  const controls=node("div","v-video-controls");
  const playback=node("button","v-video-playback");
  playback.type="button";
  const syncPlayback=()=>{
   const playing=!video.paused&&!video.ended;
   playback.textContent=playing?"❚❚":"▶";
   playback.setAttribute("aria-label",(playing?"Pause ":"Play ")+name);
  };
  for(const event of ["play","pause","ended"])video.addEventListener(event,syncPlayback);
  playback.addEventListener("click",async()=>{
   if(!video.paused&&!video.ended){video.pause();return;}
   try{await video.play();}catch(error){syncPlayback();}
  });
  syncPlayback();
  controls.append(playback,timeline);
  panel.append(title,video,controls);
  comparison.append(panel);
 }
 return comparison;
}
function build(kind,part,body,group){
 if(kind==="video-comparison")return videoComparison();
 if(kind==="playbook")return playbook(group==="cost-control");
 if(kind==="folders")return appDemo(group);
 const wrap=node("div","v-scene");
 if(kind==="credit"){
  const amount=node("strong","v-amount","$150");amount.dataset.motionFocal="";
  const orb=node("div","v-credit");orb.append(node("span","v-credit-small","YOUR AZURE CREDIT"),amount,node("span","v-credit-small","A STARTING POINT, NOT A LIMIT"));wrap.append(orb);
  const routes=node("div","v-route");routes.append(card("01 / Set up","Turn a subscription into an engine","↗"),card("02 / Build","Turn daily friction into an app","✧"));routes.dataset.at="1";wrap.append(routes);
 }else if(kind==="agenda"){
  const topics=node("ol","v-agenda");topics.setAttribute("role","list");
  lines(body).forEach((topic,i)=>{
   const item=node("li","v-card"),number=node("span","v-agenda-number",String(i+1).padStart(2,"0"));
   if(i<3)item.dataset.topic=String(i+1);
   number.setAttribute("aria-hidden","true");item.append(number,node("strong","",topic));topics.append(item);
  });
  wrap.append(topics);
 }else if(kind==="activation"){
  const rules=node("ul","v-activation");rules.setAttribute("role","list");
  for(const line of lines(body)){
   const item=node("li","v-card"),split=line.indexOf(": ");
   if(split>0)item.append(node("strong","",line.slice(0,split)));
   item.append(node("small","",split>0?line.slice(split+2):line));rules.append(item);
  }
  wrap.append(rules);
 }else if(kind==="pipeline"||kind==="bridge"){
  const row=node("div","v-pipeline");row.append(modelCard(),node("span","v-flow","→"),card("HARNESS","Act","⌘"),node("span","v-flow","→"),card("AZURE","Build","☁"));wrap.append(row);
 }else if(kind==="foundry"){
  wrap.classList.add("v-foundry");
  const example=node("figure",""),image=node("img","");
  image.width=1788;image.height=1082;
  image.alt="Microsoft Foundry deployment details: Global Standard, provisioning succeeded.";
  image.src=new URL("../images/foundry-deployment.webp",import.meta.url).href;
  example.append(image,node("figcaption","","Earlier deployment example: gpt-5.6-luna"));
  wrap.append(modelCard(),example);
 }else if(kind==="tokens"){
  const rows=node("div","v-token-math");rows.append(node("span","v-tag","ILLUSTRATIVE · NOT A MODEL PRICE QUOTE"),card("3,000 in","at $0.10 / million input tokens","↓"),card("1,000 out","at $0.50 / million output tokens","↑"));
  const answer=node("div","v-cost");answer.dataset.at="1";answer.append(node("strong","","$0.0008"),node("small","","per assumed request · ≈187,500 for $150"));rows.append(answer);wrap.append(rows);
 }else if(kind==="harness"||kind==="harness-intro"){
  const ring=node("div","v-harness");ring.append(card("FOUND­RY MODEL","An endpoint","◈"),node("span","v-flow","→"),card("AGENT HARNESS","Files + tools + code","⌘"));wrap.append(ring);
  if(kind==="harness-intro"){
   wrap.classList.add("v-harness-intro");
   const image=node("img","");
   image.width=1688;image.height=908;
   image.alt="GitHub Copilot app Model providers settings with Microsoft Foundry configured for gpt-6-luna.";
   image.src=new URL("../images/copilot-model-providers.webp",import.meta.url).href;
   wrap.append(node("p","v-harness-copy",body),image);
  }else{
   const steps=node("div","v-provider");steps.dataset.at="1";["Settings","Model providers","Microsoft Foundry","Endpoint + key"].forEach((text,i)=>{const pill=node("span","",text);pill.style.setProperty("--i",i);steps.append(pill);});wrap.append(steps);
   const badge=node("div","v-account","GitHub account ✓  ·  Own provider ✓");badge.dataset.at="2";wrap.append(badge);
  }
 }else if(kind==="terminal"){
  const terminal=node("div","v-terminal");terminal.append(node("div","v-terminal-top","●  ●  ●     azure-cli"),node("code","v-command","$ az login"),node("code","v-command","$ az account set --subscription <credited-subscription>"),node("span","v-terminal-ok","✓ Subscription selected"));
  const services=node("div","v-provider");services.dataset.at="1";["AI Search","Azure OpenAI","Web App"].forEach(t=>services.append(node("span","",t)));terminal.append(services);wrap.append(terminal);
 }else if(kind==="architecture"){
  wrap.append(architecture());const tag=node("span","v-tag","ONE SHARED FOUNDATION");wrap.append(tag);
 }else if(kind==="native-gallery"){
  const gallery=node("div","v-native-gallery");
  const descriptions=["TestFlight app list","AppBunker app switcher","AppBunker device settings","Phu Keyboard voice controls"];
  descriptions.forEach((description,index)=>{
   const preview=node("div","v-native-preview"),photo=node("img","");
   photo.alt=description;
   photo.src=new URL("../images/native-demo-"+(index+1)+".jpg",import.meta.url).href;
   preview.append(photo);gallery.append(preview);
  });
  return gallery;
 }else if(kind==="roadmap"){
  const row=node("div","v-family v-roadmap");
  for(const line of lines(body)){const [title,detail=""]=line.split("|");row.append(card(title,detail));}
  wrap.append(row);
 }else if(kind==="family"&&part===0){
  const grid=node("div","v-family");grid.append(card("Math","Small practice. Growing confidence.","2 + 3"),card("Reading","A story becomes a conversation.","Aa"),card("Music","A little rhythm every day.","♫"));wrap.append(grid);
 }else if(kind==="family"){
  const drone=node("div","v-drone");for(let i=0;i<4;i++){const rotor=node("i","v-rotor");rotor.style.setProperty("--i",i);drone.append(rotor);}drone.append(node("strong","","✦"));
  const grid=node("div","v-kid-builds");grid.append(drone,card("DRONE SHOWCASE","A kid becomes a creator","↗"),card("TOY PRANK SOUNDS","Play is a reason to build","BOOP"));wrap.append(grid);
 }else if(kind==="personal"&&part===0){
  wrap.append(svg('<defs><linearGradient id="p1-chart-fill" x2="0" y2="1"><stop stop-color="#a5f0d2" stop-opacity=".35"/><stop offset="1" stop-color="#a5f0d2" stop-opacity="0"/></linearGradient></defs><path class="v-grid" d="M40 80H570M40 160H570M40 240H570M40 320H570"/><path fill="url(#p1-chart-fill)" d="M40 280 95 240 140 260 195 190 240 210 295 140 345 175 395 100 445 130 510 65 570 85V320H40Z"/><path class="v-chart" d="M40 280 95 240 140 260 195 190 240 210 295 140 345 175 395 100 445 130 510 65 570 85"/><text x="40" y="352">ILLUSTRATIVE CHART · NOT ACTUAL STRATEGY RETURNS</text>',"Illustrative stock simulation chart"));
 }else if(kind==="personal"){
  const reader=node("div","v-reader");const page=node("div","v-book-page");page.append(node("span","","CHAPTER 01"),node("strong","","A book you can talk to."));for(let i=0;i<5;i++)page.append(node("i","v-book-line"));reader.append(page,wave());wrap.append(reader);
 }else if(kind==="builder"){
  wrap.append(wave());const pipe=node("div","v-builder-flow");pipe.append(card("VOICE","Tell it what you need","◎"),node("span","v-flow","→"),card("MASTER BUILDER","Shape it, build it, ship it","⌘"),node("span","v-flow","→"),card("YOUR APP","A working idea","▣"));wrap.append(pipe);
 }else if(kind==="horizon"){
  const orbit=node("div","v-horizon");orbit.append(card("MODEL + HARNESS","A reusable engine","✦"));["Agent pipelines","Daily workflows","New interfaces"].forEach((t,i)=>{const n=node("div","v-satellite",t);n.style.setProperty("--i",i);n.dataset.at="1";orbit.append(n);});wrap.append(orbit);
 }else if(kind==="closing"){
  const steps=node("div","v-closing");["CLAIM","PICK","DEPLOY"].forEach((t,i)=>{const n=card(t,["Your credit","One friction point","Your first model"][i],String(i+1).padStart(2,"0"));n.style.setProperty("--i",i);steps.append(n);});wrap.append(steps);
 }
 return wrap;
}
function wave(){const n=node("div","v-wave");for(let i=0;i<28;i++){const b=node("i","");b.style.setProperty("--i",i);b.style.setProperty("--h",12+Math.sin(i*.7)**2*65);n.append(b);}return n;}
let key="",fitFrame,observer;
function fitArtwork(){
 const container=$("p1-visual"),scene=container.firstElementChild;
 if(scene?.classList.contains("v-app-demo")){
  const screen=scene.querySelector(".v-app-demo-screen");
  const scale=screen.clientWidth/430;
  if(scale>0){
   const frame=screen.firstElementChild;
   frame.style.height=Math.round(screen.clientHeight/scale)+"px";
   frame.style.transform="scale("+scale+")";
  }
  return;
 }
 if(!scene||container.hidden||$("p1-slide").dataset.group==="remote-build"||["activation","foundry","harness-intro","video-comparison"].includes($("p1-slide").dataset.visual))return;
 scene.style.transform="none";
 const width=Math.max(scene.scrollWidth,scene.offsetWidth),height=Math.max(scene.scrollHeight,scene.offsetHeight);
 const scale=Math.min(1,(container.clientWidth-4)/Math.max(1,width),(container.clientHeight-4)/Math.max(1,height));
 scene.style.transform=`scale(${Math.max(.1,scale)})`;
}
function scheduleFit(){
 if(fitFrame!==undefined)return;
 fitFrame=requestAnimationFrame(()=>{fitFrame=undefined;fitArtwork();});
}
let playbookFrame, playbookPrompt, playbookStep, playbookText;
function restPlaybookHands(station){
 if(!station)return;
 station.classList.remove("v-typing");
 station.querySelectorAll(".v-playbook-hand,.v-playbook-key").forEach(part=>part.getAnimations().forEach(animation=>animation.cancel()));
}
function cancelPlaybookTyping(){
 restPlaybookHands(playbookPrompt?.closest(".v-playbook-station"));
 if(playbookFrame!==undefined)cancelAnimationFrame(playbookFrame);
 playbookFrame=undefined;playbookPrompt=undefined;
}
function paintPlaybook(container,slide,direction){
 const appStore=slide.group==="app-store";
 const costControl=slide.group==="cost-control";
 const fullyBuilt=appStore||costControl;
 const step=fullyBuilt?Infinity:slide.part||0,text=slide.body||"";
 const prompt=container.querySelector(".v-playbook-prompt");
 if(prompt===playbookPrompt&&step===playbookStep&&text===playbookText)return;
 const forward=prompt!==playbookPrompt||step>playbookStep;
 cancelPlaybookTyping();
 playbookPrompt=prompt;playbookStep=step;playbookText=text;
 const station=prompt.closest(".v-playbook-station");
 const command=node("span","v-playbook-command");
 prompt.replaceChildren(command);
 prompt.scrollTop=0;
 let typedThrough=0;
 const promptLines=text.split("\n");
 const costs=Array.from(container.querySelectorAll("[data-cost-line]"),badge=>{
  const line=promptLines[Number(badge.dataset.costLine)]||"";
  const threshold=typedThrough+Array.from(line).length;
  typedThrough=threshold+1;
  const label=line.match(/\$[\d,]+(?:\.\d{1,2})?/)?.[0]||"";
  badge.querySelector("text").textContent=label;
  badge.setAttribute("aria-label",`${badge.dataset.service}: ${label}`);
  return {badge,threshold,label};
 });
 const revealCosts=length=>costs.forEach(({badge,threshold,label})=>badge.toggleAttribute("hidden",!label||length<threshold));
 const enable=through=>container.querySelectorAll("[data-arch-step]").forEach(element=>{
  const enabled=Number(element.dataset.archStep)<=through;
  element.classList.toggle("v-arch-off",!enabled);
  if(element.classList.contains("v-arch-node"))element.classList.toggle("v-focused",enabled);
 });
 const finish=()=>{
  command.textContent=text;restPlaybookHands(station);
  playbookFrame=undefined;enable(step);revealCosts(Infinity);
 };
 if(!text||direction<0||!forward||matchMedia("(prefers-reduced-motion: reduce)").matches){finish();return;}
 enable(fullyBuilt?Infinity:step-1);revealCosts(0);
 station.classList.add("v-typing");
 const characters=Array.from(text),duration=Math.min(4000,Math.max(1000,characters.length*32));
 let start, shown=0,stroke=0,lastStroke=-Infinity;
 function tap(now){
  if(now-lastStroke<70)return;
  lastStroke=now;
  const side=stroke++%2?"right":"left";
  const hand=station.querySelector(".v-playbook-hand-"+side),key=station.querySelector(".v-playbook-key-"+side);
  hand.getAnimations().forEach(animation=>animation.cancel());
  hand.animate([{transform:"translateY(0)"},{transform:"translateY(1.6px)",offset:.4},{transform:"translateY(0)"}],{duration:120,easing:"ease-in-out"});
  key.animate([{opacity:0,transform:"translateY(2px)"},{opacity:1,offset:.35},{opacity:0,transform:"translateY(-4px)"}],{duration:160,easing:"ease-out"});
 }

 function tick(now){
  start??=now;
  const length=Math.min(characters.length,Math.floor((now-start)*characters.length/duration));
  if(length===characters.length){finish();return;}
  if(length!==shown){shown=length;command.textContent=characters.slice(0,length).join("");revealCosts(length);prompt.scrollTop=prompt.scrollHeight;tap(now);}
  playbookFrame=requestAnimationFrame(tick);
 }
 playbookFrame=requestAnimationFrame(tick);
}
export function paintVisual(slide,direction=1){
 const stage=$("p1-slide"),container=$("p1-visual"),kind=slide.visual||"";
 const renderer=kind;
 const id=renderer+(["playbook","folders"].includes(kind)?":"+slide.group:"")+(["agenda","activation","harness-intro","roadmap"].includes(kind)?`:${slide.body}`:["family","personal"].includes(kind)?`-${slide.part||0}`:"");
 stage.dataset.visual=kind;stage.dataset.group=slide.group||"";stage.dataset.part=String(slide.part||0);
 if(slide.topic)stage.dataset.topic=String(slide.topic);else delete stage.dataset.topic;
 $("p1-state-label").textContent=slide.label||"";
 $("p1-deck-label").textContent=slide.section||"YOUR PRESENTATION";
 if(id!==key){key=id;container.querySelectorAll(".v-video-panel video").forEach(video=>video.pause());container.replaceChildren();if(kind)container.append(build(renderer,slide.part||0,slide.body,slide.group));}
 container.hidden=!kind;
 if(kind==="native-gallery"){
  const gallery=container.firstElementChild;
  [...gallery.children].forEach((preview,index)=>{
   const active=index+1===slide.part;
   preview.classList.toggle("v-native-focused",active);
   if(active)preview.setAttribute("aria-current","true");else preview.removeAttribute("aria-current");
  });
 }
 for(const element of container.querySelectorAll("[data-at]"))element.classList.toggle("v-shown",element.classList.contains("v-arch-node")||Number(element.dataset.at)<=(slide.part||0));
 if(kind==="playbook")paintPlaybook(container,slide,direction);
 else{
  cancelPlaybookTyping();
  container.querySelectorAll(".v-arch-node").forEach(element=>element.classList.add("v-focused"));
 }
 scheduleFit();if(!observer&&window.ResizeObserver){observer=new ResizeObserver(scheduleFit);observer.observe(container);}
}
export function startAtmosphere(){
 const canvas=$("p1-atmosphere");let ctx;try{ctx=canvas.getContext("2d");}catch(_){return;}if(!ctx)return;
 const reduced=matchMedia("(prefers-reduced-motion: reduce)");let frame,last=0;
 function draw(time=0){
  if(document.hidden)return;
  const width=canvas.clientWidth,height=canvas.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
  if(canvas.width!==Math.round(width*dpr)||canvas.height!==Math.round(height*dpr)){canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);}
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,width,height);ctx.strokeStyle="#a5f0d218";ctx.fillStyle="#b6ffdc48";
  const points=Array.from({length:width<600?14:26},(_,i)=>({x:width*((i*.618)%1)+Math.sin(time*.00012+i)*8,y:height*((i*.381+.13)%1)+Math.cos(time*.0001+i)*10}));
  for(let i=0;i<points.length;i++){const p=points[i];ctx.beginPath();ctx.arc(p.x,p.y,1.4,0,Math.PI*2);ctx.fill();for(let j=i+1;j<points.length;j++){const q=points[j];if(Math.hypot(p.x-q.x,p.y-q.y)<140){ctx.beginPath();ctx.moveTo(p.x,p.y);ctx.lineTo(q.x,q.y);ctx.stroke();}}}
 }
 function loop(time){if(document.hidden)return;if(time-last>40){draw(time);last=time;}if(!reduced.matches)frame=requestAnimationFrame(loop);}
 function resume(){cancelAnimationFrame(frame);if(!document.hidden){draw();if(!reduced.matches)frame=requestAnimationFrame(loop);}}
 document.addEventListener("visibilitychange",resume);reduced.addEventListener("change",resume);window.addEventListener("resize",resume);resume();
}
