import {slidePicker} from "./slide-picker.js";
import {transcriptWorkspace} from "./transcripts.js";
import {canonicalDeck,fingerprint,needsDefaultUpgrade} from "./deck-refresh.js";
import {TRANSITIONS,beginTransition} from "./transitions.js";
import {startStreamCapture} from "./stream-capture.js";
import {PcmPlayer,decodePcm} from "./pcm-player.js";
import {paintVisual,startAtmosphere} from "./visuals.js";
import {deckKey,makeProfile,goodCue,positionAt} from "./learning.js";
import {rehearsalStore} from "./rehearsal-store.js";
import {Rehearsal} from "./rehearsal.js";

const $=id=>document.getElementById(id),config=JSON.parse($("p1-bootstrap").textContent);
const storageKey=`presentation1-deck:${config.scope}`,store=rehearsalStore(config.scope);
const activationIndex=config.deck.findIndex(slide=>slide.visual==="activation");
const visuals=new Set(["credit","agenda","activation","pipeline","foundry","tokens","harness-intro","harness","terminal","bridge","architecture","playbook","folders","roadmap","video-comparison","native-gallery","family","personal","builder","horizon","closing"]);
let deck=structuredClone(config.deck),index=0,manual=false,revision=0,key="",ready=false,profile=null,useProfile=false,animation="scatter";
let socket=null,capture=null,player=null,abort=null,attempt=0,starting=false,connected=false,muted=false,answer=false;
let startupTimer,heartbeat,wakeLock,caption="",answerCaption="",saved=true,editDeck=[],editIndex=0,importedProfile=null;
let recording=null,lastRecorder=null,finishing=false,selectedTake=null,takes=[],takeUrl="",playingTake=false,storageFailed=false,backupPending=0;
const transcripts = transcriptWorkspace({
 scope: config.scope, csrf: config.csrf, getTakes: () => takes, deckKey: () => key,
 busy: () => Boolean(capture || starting || recording || finishing)
});
const audio=$("p1-take-audio"),time=ms=>`${Math.floor(Math.max(0,ms)/60000)}:${String(Math.floor(Math.max(0,ms)/1000)%60).padStart(2,"0")}`;
function notice(text){$("p1-notice").textContent=text;$("p1-notice").hidden=!text;}
function validDeck(value){
 if(!Array.isArray(value)||value.length<1||value.length>40)throw Error("Use between 1 and 40 slide parts.");
 const clean=value.map(row=>{
  if(!row||typeof row!=="object")throw Error("Each slide needs a title and script.");const slide={};
  for(const [field,max] of Object.entries({title:120,body:2500,script:5000,cue:180})){
   if(typeof row[field]!=="string"||row[field].length>max)throw Error(`Slide ${field} is too long (maximum ${max} characters).`);slide[field]=row[field].trim();
  }
  if(!slide.title)throw Error("Give each slide a title.");
  for(const [field,max] of Object.entries({group:80,section:100,label:180}))if(field in row){if(typeof row[field]!=="string"||row[field].length>max)throw Error("Invalid layout metadata.");slide[field]=row[field];}
  if("visual" in row){if(!visuals.has(row.visual))throw Error("Unknown slide visual.");slide.visual=row.visual;}
  if("transition" in row){if(typeof row.transition!=="string"||!Object.hasOwn(TRANSITIONS,row.transition))throw Error("Unknown slide animation.");slide.transition=row.transition;}
  for(const field of ["part","parts"])if(field in row){if(!Number.isInteger(row[field])||row[field]<0||row[field]>40)throw Error("Invalid slide part.");slide[field]=row[field];}
  if("topic" in row){if(![1,2,3].includes(row.topic))throw Error("A slide topic must be 1, 2 or 3.");slide.topic=row.topic;}
  return slide;
 });
 if(clean.reduce((n,s)=>n+s.title.length+s.body.length+s.script.length+s.cue.length,0)>24000)throw Error("Keep the deck within 24,000 characters, including scripts.");return clean;
}
const legacy=value=>Array.isArray(value)&&value.length===config.legacyDeck?.length&&value.every((s,i)=>["title","body","script","cue"].every(k=>s[k]===config.legacyDeck[i][k]));
const defaultDeckFingerprint=await fingerprint(validDeck(config.deck));
let addedActivation=false,updatedDefault=false;
try{const old=JSON.parse(localStorage.getItem(storageKey));if(old){
 if(await needsDefaultUpgrade({...old,deck:validDeck(old.deck)},validDeck(config.deck),config.knownDefaultDecks||[])){
  // Keep the complete old snapshot, including learned cues, available for recovery.
  localStorage.setItem(storageKey+":previous-default",JSON.stringify(old));
  old.index=old.deck.slice(old.index||0).map(position=>config.deck.findIndex(slide=>slide.group===position.group&&slide.part===position.part)).find(position=>position>=0)??0;
  old.deck=structuredClone(config.deck);old.profile=null;old.useProfile=false;updatedDefault=true;
  notice("The supplied slides have been updated. Your rehearsals and previous deck backup are kept on this device.");
 }

 if(!legacy(old.deck)){
  deck=validDeck(old.deck);index=Math.max(0,Math.min(deck.length-1,Number.isInteger(old.index)?old.index:0));manual=old.manual===true;
  const legacyRows=config.legacySlideRows;
  if(activationIndex>=0&&legacyRows&&!old.activationDeckSeen&&!old.profile){
   const previous=config.deck.flatMap((slide,i)=>i===activationIndex?[]:legacyRows[slide.visual]??[slide]);
   if(deck.length===previous.length&&JSON.stringify(deck)===JSON.stringify(validDeck(previous))){
    deck=structuredClone(config.deck);
    // Keep the open reveal, or advance to the first one that still exists.
    index=previous.slice(index).map(position=>deck.findIndex(slide=>slide.group===position.group&&slide.part===position.part))
      .find(position=>position>=0)??deck.length-1;
    addedActivation=true;
   }
  }
 }
 if(typeof old.animation==="string"&&Object.hasOwn(TRANSITIONS,old.animation))animation=old.animation;
 profile=old.profile||null;useProfile=old.useProfile===true;
}}catch(_){notice("Your saved deck could not load. The supplied presentation is available; saved data was not deleted.");}
function save(){try{localStorage.setItem(storageKey,JSON.stringify({deck,index,manual,profile,useProfile,animation,deckOrigin:canonicalDeck(validDeck(deck))===canonicalDeck(validDeck(config.deck))?"default":"custom",defaultDeckFingerprint,activationDeckSeen:activationIndex>=0}));saved=true;}catch(_){saved=false;notice("Browser backup is unavailable. Keep this page open and download the deck from Script & captions → Edit deck.");}}
if(addedActivation||updatedDefault)save();
const activeProfile=()=>profile?.version===1&&profile.deckKey===key&&Array.isArray(profile.cues)&&profile.cues.length>0&&profile.cues.length<=40&&profile.cues.every(c=>Number.isInteger(c.index)&&c.index>0&&c.index<deck.length&&goodCue(c.anchor));
const metaOnly=take=>{const {blob,...meta}=take;return meta;};
function send(data){if(socket?.readyState===WebSocket.OPEN)socket.send(JSON.stringify(data));}
function closeAnswer(direction=1){answer=false;player?.flush();render(direction);}
function control(data,direction=1){revision++;closeAnswer(direction);send({...data,revision});}
const picker=slidePicker($("p1-slide-picker"),target=>move(target-index));
function render(direction=1){
 const slide=deck[index],finishTransition=beginTransition(slide,direction,animation);$("p1-title").textContent=slide.title;$("p1-body").textContent=slide.visual==="roadmap"?"":slide.body;
 const starts=deck.flatMap((row,i)=>!["playbook","native-gallery"].includes(row.visual)||deck[i-1]?.visual!==row.visual||row.group!==deck[i-1]?.group?[i]:[]);
 const number=starts.filter(start=>start<=index).length;
 picker.update(starts,number);
 $("p1-prev").disabled=index===0;$("p1-next").disabled=index===deck.length-1;
 $("p1-auto").setAttribute("aria-pressed",String(!manual));$("p1-manual").setAttribute("aria-pressed",String(manual));$("p1-auto").disabled=Boolean(recording)||finishing;
 $("p1-start").textContent=finishing?"Keeping rehearsal…":recording?"Finish rehearsal":starting?"Cancel start":connected?"Stop presenting":"Start presenting";
 $("p1-start").disabled=finishing||!ready||(!config.configured&&!recording&&!connected&&!starting);
 $("p1-mic").disabled=!capture||finishing;$("p1-mic").textContent=capture&&!muted?"🎙 Mic on":"Mic off";$("p1-mic").setAttribute("aria-pressed",String(Boolean(capture&&!muted)));
 const learning=useProfile&&activeProfile();
 $("p1-status").textContent=recording?`${recording.paused?"Paused":"Recording"} · ${time(recording.elapsed())}`:starting?"Opening microphone…":playingTake?"Rehearsal replay":connected?muted?"Microphone paused":manual?"Manual · Copilot listening":learning?"Auto · Learned rehearsal cues":"Auto · Following your script":manual?"Manual · Use arrows or keyboard":"Ready to present";
 $("p1-silence").textContent=recording?"Copilot muted":answer?"Copilot can answer":connected?"Silent listening":"Audio off";
 $("p1-hint").textContent=recording?"Press → at each slide or reveal change. Your voice and cues are being captured.":!config.configured?"Voice service unavailable. Manual slides and local rehearsal still work.":manual?"Slides stay under your control. Say “Hey Copilot” for a spoken answer.":learning?"Following your learned words, not a timer. Manual always overrides.":"Auto follows your script. Say “Hey Copilot” to ask a question.";
 $("p1-quiet").hidden=!answer;$("p1-edit").disabled=Boolean(capture)||starting||finishing;$("p1-record").disabled=Boolean(capture)||starting||finishing||!ready||!window.MediaRecorder;
 $("p1-app").dataset.listening=String(connected&&!muted);$("p1-app").dataset.answer=String(answer);$("p1-app").dataset.mode=manual?"manual":"auto";$("p1-app").dataset.recording=String(Boolean(recording));
 $("p1-note-title").textContent=`Slide ${number}: ${slide.title}${slide.label?` · ${slide.label}`:""}`;$("p1-note-script").textContent=slide.script||"Add a script in Edit deck.";$("p1-note-cue").textContent=slide.cue?`Prepared opening cue: “${slide.cue}”`:"No opening cue; Auto uses the script.";
 $("p1-note-next").hidden=!recording;$("p1-note-next").disabled=index===deck.length-1||recording?.paused;
 paintVisual(slide,direction);finishTransition();renderRecord();
}
function setMode(value){if(recording&&!value)return;manual=value;control({type:"mode",manual,index});save();render();}
function pausePlayback(){audio.pause();playingTake=false;}
function move(change){
 if(!change||index+change<0||index+change>=deck.length||finishing)return;
 pausePlayback();const before=index;index+=change;manual=true;recording?.mark(before,index,caption);control({type:"mode",manual,index},change);save();render(change);
}
async function keepAwake(){try{if(capture&&document.visibilityState==="visible"&&!wakeLock)wakeLock=await navigator.wakeLock?.request("screen");wakeLock?.addEventListener("release",()=>wakeLock=null,{once:true});}catch(_){}}
function disconnect(){
 const old=socket;socket=null;connected=false;clearInterval(heartbeat);clearTimeout(startupTimer);answer=false;player?.flush();
 if(old){try{if(old.readyState===WebSocket.OPEN)old.send(JSON.stringify({type:"stop"}));old.close();}catch(_){}}
}
function stopCore(message=""){
 attempt++;starting=false;disconnect();muted=false;abort?.abort();abort=null;player?.flush();player=null;capture?.stop();capture=null;wakeLock?.release().catch(()=>{});wakeLock=null;render();if(message)notice(message);
}
function voiceFailure(text){
 if(recording){disconnect();caption="";notice(`${text} Recording continues. Use the arrows and finish normally; new cues may need review.`);render();}else stopCore(text);
}
function openSocket(current,rehearsal=false){
 const ws=new WebSocket(`${location.protocol==="https:"?"wss:":"ws:"}//${location.host}/presentation1/stream`);socket=ws;
 startupTimer=setTimeout(()=>{if(current===attempt&&socket===ws)voiceFailure("GPT-Live did not connect in time.");},30000);
 ws.onopen=()=>{
  if(current!==attempt||socket!==ws)return;
  try{
   ws.send(JSON.stringify({csrf:config.csrf,deck,index,manual,rehearsal,
    transcriptPlan:rehearsal?null:transcripts.plan(),
    profile:!rehearsal&&useProfile&&activeProfile()?profile:null}));
  }catch(error){stopCore(error.message);}
 };
 ws.onmessage=event=>{
  if(current!==attempt||socket!==ws)return;let data;try{data=JSON.parse(event.data);}catch(_){voiceFailure("The live connection returned invalid data.");return;}
  if(data.t==="ready"){
   clearTimeout(startupTimer);connected=true;control({type:"mode",manual,index});if(muted)control({type:"mic",enabled:false});
   heartbeat=setInterval(()=>send({type:"ping"}),10000);keepAwake();render();
  }else if(data.t==="caption"&&!muted){
   caption=(caption+String(data.delta||"")).slice(-5000);$("p1-caption").textContent=caption;
   if(recording&&!recording.paused)recording.meta.transcript=((recording.meta.transcript||"")+String(data.delta||"")).slice(0,200000);
  }else if(data.t==="slide"&&connected&&!recording&&!muted&&!manual&&!answer&&data.revision===revision&&Number.isInteger(data.index)&&data.index===index+1&&data.index<deck.length){index=data.index;save();render();}
  else if(data.t==="answer"&&data.revision===revision){
   if(data.enabled&&connected&&!muted&&!recording){answer=true;answerCaption="";$("p1-answer").textContent="Listening for your question…";}else closeAnswer();render();
  }else if(data.t==="audio"&&answer&&connected&&!recording&&!muted&&data.revision===revision){
   try{if(player.cursor-player.context.currentTime>3){control({type:"quiet"});notice("The answer fell behind. Say “Hey Copilot” to try again.");return;}player.enqueue(decodePcm(data.b64));}catch(_){control({type:"quiet"});notice("Audio playback failed. The answer text is in Script & captions.");}
  }else if(data.t==="answer_caption"&&answer&&!recording&&data.revision===revision){answerCaption=(answerCaption+String(data.delta||"")).slice(-5000);$("p1-answer").textContent=answerCaption;}
  else if(data.t==="error")voiceFailure(data.error||"GPT-Live stopped.");
 };
 ws.onerror=()=>{if(current===attempt&&socket===ws)voiceFailure("Could not reach GPT-Live.");};
 ws.onclose=()=>{if(current===attempt&&socket===ws)voiceFailure("The live session ended. Your deck and position are kept.");};
}
async function begin(rehearsal=false){
 if(starting||capture||finishing||!ready)return;
 if(!navigator.mediaDevices?.getUserMedia){notice("Microphone access needs HTTPS and a supported browser. Manual slides still work.");return;}
 pausePlayback();const current=++attempt;abort=new AbortController();const signal=abort.signal;starting=true;caption="";answerCaption="";
 $("p1-caption").textContent="Listening for your presentation…";$("p1-answer").textContent="Silent until you say “Hey Copilot”.";notice("");render();
 startupTimer=setTimeout(()=>{if(current===attempt)stopCore("Microphone startup took too long. Try again or use Manual.");},30000);
 try{
  const handle=await startStreamCapture({signal,onFrame:frame=>{
   if(current!==attempt||!connected||muted||socket?.readyState!==WebSocket.OPEN)return;
   if(socket.bufferedAmount>240000){voiceFailure("The connection fell behind.");return;}socket.send(frame);
  },onLevel:level=>$("p1-app").style.setProperty("--mic-level",String(Math.min(1,level*8)))});
  if(current!==attempt){handle.stop();return;}clearTimeout(startupTimer);capture=handle;player=new PcmPlayer(handle.context);starting=false;
  if(rehearsal){
   index=0;manual=true;let created;
   created=new Rehearsal(handle.stream,deck,key,index,store,()=>{
    if(created?.finished&&selectedTake?.id===created.meta.id&&created.blob?.size!==selectedTake.blob?.size){selectedTake.blob=created.blob;bindTakeAudio();}
    renderRecord();if(created?.finished&&recording===created&&!finishing)finishPractice();
   });recording=created;lastRecorder=created;$("p1-rehearsal").close();
  }
  if(config.configured)openSocket(current,rehearsal);else if(rehearsal)notice("Recording locally. Without live captions, use the prepared script or add cues during review.");
  keepAwake();render();
 }catch(error){stopCore(error.name==="NotAllowedError"?"Microphone access was denied. Allow it in browser settings, or use Manual.":"Could not start the microphone or recorder. Your saved rehearsals are kept.");}
}
async function finishPractice(message=""){
 if(!recording||finishing)return;finishing=true;const current=recording;render();
 try{selectedTake=await current.finish();recording=null;stopCore(message);upsertTake(selectedTake);bindTakeAudio();renderCueList();$("p1-rehearsal").showModal();}
 finally{finishing=false;render();}
}
function toggleMic(){
 if(!capture||finishing)return;muted=!muted;if(recording){if(muted)recording.pause();else recording.resume();}
 caption="";capture.mute(muted);control({type:"mic",enabled:!muted});render();
 if(recording&&!muted&&!socket&&config.configured)openSocket(attempt,true);
}
function upsertTake(take){takes=[metaOnly(take),...takes.filter(t=>t.id!==take.id)].sort((a,b)=>b.createdAt.localeCompare(a.createdAt));renderTakeOptions();}
function renderTakeOptions(){
 const select=$("p1-takes");select.replaceChildren();if(!takes.length){const option=document.createElement("option");option.value="";option.textContent="No rehearsal yet";select.append(option);}
 for(const take of takes){const option=document.createElement("option");option.value=take.id;option.textContent=`${new Date(take.createdAt).toLocaleString()} · ${time(take.elapsedMs)}${take.status!=="complete"?" · recovered / incomplete":""}`;select.append(option);}
 if(selectedTake)select.value=selectedTake.id;
}
function bindTakeAudio(){
 pausePlayback();if(takeUrl)URL.revokeObjectURL(takeUrl);takeUrl="";audio.removeAttribute("src");
 if(selectedTake?.blob?.size){takeUrl=URL.createObjectURL(selectedTake.blob);audio.src=takeUrl;$("p1-download-take").href=takeUrl;$("p1-download-take").download=`presentation1-rehearsal.${selectedTake.mime?.includes("mp4")?"m4a":"webm"}`;}
 renderRecord();
}
async function selectTake(id){
 if(recording||capture||starting)return;$("p1-take-summary").textContent="Opening rehearsal…";
 try{const take=await store.load(id);if(recording||capture||starting)return;if(!take)throw Error("Missing rehearsal");selectedTake=take;$("p1-caption").textContent=take.transcript||"No transcript was captured for this rehearsal.";bindTakeAudio();renderCueList();renderRecord();}
 catch(_){notice("Could not open that rehearsal. Stored audio was not deleted. Try reloading this page.");}
}
function renderRecord(){
 if(!$("p1-record-status"))return;
 $("p1-record-status").textContent=recording?`${recording.paused?"Paused":"Recording"} · ${time(recording.elapsed())} · ${recording.meta.markers.length} changes captured${connected?" · learning spoken cues":" · local audio"}`:finishing?"Keeping your available audio…":window.MediaRecorder?"Practice at your own pace. Arrow changes teach the next live run.":"This browser cannot record audio. Manual presenting still works.";
 $("p1-record").disabled=Boolean(capture)||starting||finishing||!ready||!window.MediaRecorder;
 $("p1-pause").hidden=!recording;$("p1-finish").hidden=!recording;$("p1-mark-next").hidden=!recording;
 $("p1-pause").disabled=finishing;$("p1-finish").disabled=finishing;const pauseLabel=recording?.paused?"Resume recording":"Pause recording";if($("p1-pause").textContent!==pauseLabel)$("p1-pause").textContent=pauseLabel;$("p1-mark-next").disabled=recording?.paused||index===deck.length-1||finishing;
 $("p1-takes").disabled=Boolean(capture)||finishing;audio.hidden=!selectedTake?.blob?.size||Boolean(capture);$("p1-download-take").hidden=!selectedTake?.blob?.size||Boolean(recording);
 $("p1-watch-take").hidden=!selectedTake?.blob?.size||Boolean(capture);$("p1-watch-take").disabled=selectedTake?.deckKey!==key;
 $("p1-delete-take").disabled=!selectedTake||Boolean(capture)||finishing;$("p1-restore-take").hidden=!selectedTake||selectedTake.deckKey===key;
 $("p1-restore-take").disabled=Boolean(capture)||starting||finishing;
 const learned=selectedTake?makeProfile(selectedTake):null;
 $("p1-take-summary").textContent=selectedTake?`${time(selectedTake.elapsedMs)} audio · ${selectedTake.markers.length} slide/reveal changes · ${learned.cues.length} usable spoken cues${selectedTake.deckKey!==key?". Restore its deck to replay visuals or use its cues.":"."}`:"Your recorded audio and slide changes will appear here.";
 $("p1-activate-cues").disabled=!learned?.cues.length||selectedTake?.deckKey!==key||Boolean(capture)||finishing;
 const failed=storageFailed||lastRecorder?.backupFailed,pending=backupPending+(lastRecorder?.pending||0);
 $("p1-backup-status").textContent=failed?"Device backup unavailable. Keep this page open and download important audio.":pending?"Backing up on this device… Playback and controls remain available.":selectedTake?"Private rehearsal stored on this device. Download a copy before clearing browser data.":"Rehearsals are private to this browser. Keep a downloaded copy of important audio.";
 $("p1-use-profile").disabled=!activeProfile()||Boolean(capture);$("p1-use-profile").checked=useProfile&&activeProfile();
 $("p1-profile-status").textContent=activeProfile()?`${profile.cues.length} learned cues ${useProfile?"enabled":"available"}. Untrained parts use the prepared script.`:profile?"The deck changed. Restore the rehearsal deck or record a new practice run.":"No learned cues yet. Auto can still follow the prepared script.";
 if(recording){$("p1-status").textContent=`${recording.paused?"Paused":"Recording"} · ${time(recording.elapsed())}`;}
}
function checkpointMeta(take){backupPending++;renderRecord();return store.save(metaOnly(take)).catch(()=>storageFailed=true).finally(()=>{backupPending--;renderRecord();});}
function renderCueList(){
 const list=$("p1-cue-list");list.replaceChildren();if(!selectedTake)return;
 selectedTake.markers.forEach((mark,i)=>{
  const label=document.createElement("label");label.className="p1-field";label.append(document.createTextNode(`${time(mark.ms)} → ${selectedTake.deck[mark.index]?.label||selectedTake.deck[mark.index]?.title||"Part"}`));
  const input=document.createElement("input");input.value=mark.anchor||"";input.maxLength=240;input.placeholder="Spoken words just before this change";input.dataset.marker=String(i);
  input.onchange=()=>{mark.anchor=input.value;if(lastRecorder?.meta.id===selectedTake.id)lastRecorder.meta.markers=structuredClone(selectedTake.markers);checkpointMeta(selectedTake);renderRecord();};label.append(input);list.append(label);
 });
}
async function applyDeck(next,nextIndex=0){
 deck=validDeck(next);index=Math.min(Math.max(nextIndex,0),deck.length-1);ready=false;render();key=await deckKey(deck);ready=true;if(!activeProfile())useProfile=false;save();render();
}
function rememberEdit(){if(!editDeck.length)return;const effect=$("p1-edit-transition").value;if(effect)editDeck[editIndex].transition=effect;else delete editDeck[editIndex].transition;for(const field of ["title","body","script","cue"])editDeck[editIndex][field]=$("p1-edit-"+field).value;}
function showEdit(){
 const select=$("p1-edit-slide");select.replaceChildren();editDeck.forEach((slide,i)=>{const option=document.createElement("option");option.value=String(i);option.textContent=`${i+1}. ${slide.label||slide.title||"Untitled"}`;select.append(option);});select.value=String(editIndex);
 $("p1-edit-transition").value=editDeck[editIndex].transition||"";
 for(const field of ["title","body","script","cue"])$("p1-edit-"+field).value=editDeck[editIndex][field];$("p1-delete").disabled=editDeck.length===1;$("p1-add").disabled=editDeck.length===40;
}
$("p1-edit").onclick=()=>{if(capture||starting)return;$("p1-script").close();editDeck=structuredClone(deck);editIndex=index;importedProfile=null;$("p1-edit-error").textContent="";showEdit();$("p1-editor").showModal();};
$("p1-edit-slide").onchange=()=>{rememberEdit();editIndex=Number($("p1-edit-slide").value);showEdit();};
$("p1-add").onclick=()=>{rememberEdit();if(editDeck.length>=40)return;editDeck.push({title:"Your next idea",body:"",script:"",cue:"",group:crypto.randomUUID()});editIndex=editDeck.length-1;showEdit();};
$("p1-delete").onclick=()=>{if(editDeck.length<=1||!confirm("Remove this part from the draft deck?"))return;editDeck.splice(editIndex,1);editIndex=Math.min(editIndex,editDeck.length-1);showEdit();};
$("p1-edit-form").onsubmit=async event=>{event.preventDefault();rememberEdit();try{const next=validDeck(editDeck);if(importedProfile)profile=importedProfile;await applyDeck(next,editIndex);$("p1-editor").close();}catch(error){$("p1-edit-error").textContent=error.message;}};
$("p1-export").onclick=()=>{rememberEdit();const url=URL.createObjectURL(new Blob([JSON.stringify({version:2,deck:editDeck,profile},null,2)],{type:"application/json"}));const link=document.createElement("a");link.href=url;link.download="presentation1-deck.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$("p1-import").onclick=()=>$("p1-import-file").click();$("p1-import-file").onchange=async()=>{
 const file=$("p1-import-file").files?.[0];$("p1-import-file").value="";if(!file)return;
 try{if(file.size>120000)throw Error("Choose a deck smaller than 120 KB.");const data=JSON.parse(await file.text());editDeck=validDeck(data.deck||data);importedProfile=data.profile||null;editIndex=0;showEdit();$("p1-edit-error").textContent="Deck opened. Choose Use this deck when ready.";}catch(error){$("p1-edit-error").textContent=error.message||"Could not open this deck. Your presentation is unchanged.";}
};
$("p1-default-deck").onclick=()=>{if(!confirm("Load the supplied Azure credit presentation into the editor? Download your current deck first if needed."))return;editDeck=structuredClone(config.deck);editIndex=0;importedProfile=null;showEdit();};
$("p1-rehearse").onclick=()=>{renderRecord();$("p1-rehearsal").showModal();};
$("p1-record").onclick=()=>{if(takes.length>=5){notice("Download or delete a rehearsal before adding another. This browser keeps up to five.");return;}begin(true);};
$("p1-pause").onclick=toggleMic;$("p1-finish").onclick=()=>finishPractice();$("p1-mark-next").onclick=()=>move(1);$("p1-note-next").onclick=()=>move(1);
$("p1-takes").onchange=()=>selectTake($("p1-takes").value);
$("p1-watch-take").onclick=async()=>{if(capture||selectedTake?.deckKey!==key)return;try{$("p1-replay").checked=true;audio.currentTime=0;await audio.play();$("p1-rehearsal").close();notice("Replaying your recorded slide changes. Open Rehearse for audio controls, or use an arrow to stop replay.");}catch(_){notice("Could not play this recording. Try the audio controls or download it.");}};
$("p1-activate-cues").onclick=()=>{if(!selectedTake||selectedTake.deckKey!==key)return;profile=makeProfile(selectedTake);useProfile=profile.cues.length>0;save();render();notice(`${profile.cues.length} rehearsal cues ready. Choose Auto, then Start presenting for the live run.`);};
$("p1-use-profile").onchange=()=>{useProfile=$("p1-use-profile").checked&&activeProfile();save();render();};
$("p1-delete-take").onclick=async()=>{if(!selectedTake||capture||!confirm("Delete this rehearsal and any active cues learned from it? Download its audio first if needed."))return;const id=selectedTake.id;pausePlayback();try{await store.remove(id);transcripts.remove(id);if(profile?.takeId===id){profile=null;useProfile=false;save();}selectedTake=null;if(takeUrl)URL.revokeObjectURL(takeUrl);takeUrl="";takes=takes.filter(t=>t.id!==id);renderTakeOptions();bindTakeAudio();renderCueList();render();}catch(_){notice("Could not delete this rehearsal. It was kept.");}};
$("p1-restore-take").onclick=async()=>{if(!selectedTake||capture||!confirm("Replace the current deck with the rehearsal's deck? Download your current deck first if needed."))return;await applyDeck(selectedTake.deck,selectedTake.startIndex||0);renderRecord();};
audio.onplay=()=>{if(capture){audio.pause();return;}playingTake=true;manual=true;if(selectedTake?.deckKey!==key)notice("Audio is playing. Restore its matching deck to replay the recorded visual changes.");render();};
audio.onpause=audio.onended=()=>{playingTake=false;render();};audio.ontimeupdate=()=>{if(!playingTake||!selectedTake||selectedTake.deckKey!==key||!$("p1-replay").checked)return;const next=transcripts.playback(selectedTake,audio.currentTime)??positionAt(selectedTake,audio.currentTime);if(next!==index&&next>=0&&next<deck.length){const direction=next>index?1:-1;index=next;render(direction);}};
$("p1-prev").onclick=()=>move(-1);$("p1-next").onclick=()=>move(1);$("p1-auto").onclick=()=>setMode(false);$("p1-manual").onclick=()=>setMode(true);
$("p1-start").onclick=()=>recording?finishPractice():capture||starting?stopCore():begin();$("p1-mic").onclick=toggleMic;$("p1-quiet").onclick=()=>control({type:"quiet"});$("p1-more").onclick=()=>$("p1-more-menu").showModal();
$("p1-notes").onclick=()=>{$("p1-more-menu").close();$("p1-script").showModal();};
$("p1-view-transcript").onclick=()=>{$("p1-more-menu").close();transcripts.open();};
document.querySelectorAll("[data-close]").forEach(button=>button.onclick=()=>button.closest("dialog").close());
$("p1-fullscreen").onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await $("p1-app").requestFullscreen();}catch(_){notice("Fullscreen is unavailable here. Open Presentation1 directly in a browser tab.");}};
document.addEventListener("keydown",event=>{
 if(event.defaultPrevented||document.querySelector(".p1 dialog[open]")||event.target.closest?.("input,textarea,select")||event.ctrlKey||event.metaKey||event.altKey)return;if(event.key===" "&&event.target.closest?.("button,a"))return;
 if(["ArrowRight","PageDown"," "].includes(event.key)){event.preventDefault();move(1);}if(["ArrowLeft","PageUp"].includes(event.key)){event.preventDefault();move(-1);}
});
window.addEventListener("beforeunload",event=>{if(recording||finishing||!saved){event.preventDefault();event.returnValue="";}});
window.addEventListener("pagehide",()=>{if(recording)recording.finish();stopCore();});
document.addEventListener("visibilitychange",()=>{if(document.hidden){if(recording){if(!recording.paused)toggleMic();disconnect();notice("Rehearsal paused while the page was hidden. Resume when ready; your audio is kept.");}else if(capture||starting)stopCore("Presentation paused when the page was hidden. Press Start when ready.");}else keepAwake();});
$("p1-fact-notes").textContent=config.factNotes||"";for(const source of config.sources||[]){const link=document.createElement("a");link.href=source.url;link.textContent=source.title;link.target="_blank";link.rel="noopener";$("p1-sources").append(link);}
for(const [value,label] of Object.entries(TRANSITIONS))for(const id of ["p1-animation","p1-edit-transition"]){const option=document.createElement("option");option.value=value;option.textContent=label;$(id).append(option);}
$("p1-animation").value=animation;$("p1-animation").onchange=()=>{animation=$("p1-animation").value;save();};
startAtmosphere();render();deckKey(deck).then(value=>{key=value;ready=true;render();}).catch(()=>{ready=false;notice("This browser needs HTTPS and secure storage support for voice presenting. Manual navigation still works.");});
store.list().then(async rows=>{takes=rows;renderTakeOptions();if(rows.length)await selectTake(rows[0].id);}).catch(()=>{storageFailed=true;renderRecord();});
