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
function architecture(){
 const labels=["GitHub","Web App","App plan","Database","Foundry","Speech","ACS","Environment"];
 const positions=[[60,55],[240,55],[420,55],[60,180],[240,180],[420,180],[420,290],[240,290]];
 let body='<path class="v-wires" d="M120 85H480M120 85V210H480V85M300 85V320H480M120 210V320H300"/>';
 positions.forEach(([x,y],i)=>{body+=`<g data-at="${i}" class="v-arch-node"><rect x="${x}" y="${y}" width="120" height="64" rx="15"/><text x="${x+60}" y="${y+38}" text-anchor="middle">${labels[i]}</text></g>`;});
 return svg(body,"Azure architecture: GitHub, Web App, plan, database, Foundry, Speech, ACS and environment settings");
}
function build(kind,part,body){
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
 }else if(kind==="folders"){
  const folders=node("div","v-folders");folders.append(node("div","v-folder-root","webapp /"));["math_skill /","reading /","music /","bookreader /","masterbuilder /"].forEach((text,i)=>{const n=node("div","v-folder",text);n.style.setProperty("--i",i);folders.append(n);});wrap.append(folders);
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
 if(!scene||container.hidden||["activation","foundry","harness-intro"].includes($("p1-slide").dataset.visual))return;
 scene.style.transform="none";
 const width=Math.max(scene.scrollWidth,scene.offsetWidth),height=Math.max(scene.scrollHeight,scene.offsetHeight);
 const scale=Math.min(1,(container.clientWidth-4)/Math.max(1,width),(container.clientHeight-4)/Math.max(1,height));
 scene.style.transform=`scale(${Math.max(.1,scale)})`;
}
function scheduleFit(){
 if(fitFrame!==undefined)return;
 fitFrame=requestAnimationFrame(()=>{fitFrame=undefined;fitArtwork();});
}
export function paintVisual(slide,direction=1){
 const stage=$("p1-slide"),container=$("p1-visual"),kind=slide.visual||"";
 const renderer=kind==="playbook"?"architecture":kind;
 const id=renderer+(["agenda","activation","harness-intro"].includes(kind)?`:${slide.body}`:["family","personal"].includes(kind)?`-${slide.part||0}`:"");
 stage.dataset.visual=kind;stage.dataset.part=String(slide.part||0);
 if(slide.topic)stage.dataset.topic=String(slide.topic);else delete stage.dataset.topic;
 $("p1-state-label").textContent=slide.label||"";
 $("p1-deck-label").textContent=slide.section||"YOUR PRESENTATION";
 if(id!==key){key=id;container.replaceChildren();if(kind)container.append(build(renderer,slide.part||0,slide.body));}
 container.hidden=!kind;
 for(const element of container.querySelectorAll("[data-at]"))element.classList.toggle("v-shown",element.classList.contains("v-arch-node")||Number(element.dataset.at)<=(slide.part||0));
 const active=kind==="playbook"?[0,1,3,4,5,6,7][slide.part||0]:-1;
 container.querySelectorAll(".v-arch-node").forEach((n,i)=>{n.classList.toggle("v-focused",kind!=="playbook"||i===active||i===2&&active===1);});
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
