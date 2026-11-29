export const words=text=>(text||"").toLowerCase().match(/[\p{L}\p{N}]+/gu)||[];
export function cueFromCaption(text){return words(text).slice(-10).join(" ");}
export function goodCue(text){const list=words(text);return !/\bhey[\s,!.-]+co[\s-]*pilot\b/i.test(text)&&list.length>=4&&list.length<=20&&new Set(list.filter(w=>w.length>3)).size>=2;}
export async function deckKey(deck){
 const rows=deck.map(s=>[s.title,s.body,s.script,s.cue,s.group||"",s.part||0]);
 const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify(rows)));
 return [...new Uint8Array(hash)].map(n=>n.toString(16).padStart(2,"0")).join("");
}
export function makeProfile(take){
 const selected=new Map();
 for(const mark of take.markers||[]){if(mark.index===mark.from+1&&mark.index>0&&mark.index<take.deck.length)selected.set(mark.index,mark);}
 const used=new Set(),cues=[];
 for(const [index,mark] of [...selected].sort((a,b)=>a[0]-b[0])){
  const anchor=words(mark.anchor).join(" ");
  if(goodCue(anchor)&&!used.has(anchor)){used.add(anchor);cues.push({index,anchor});}
 }
 return {version:1,deckKey:take.deckKey,takeId:take.id,createdAt:take.createdAt,cues};
}
export function positionAt(take,seconds){
 let index=take.startIndex||0;
 for(const mark of take.markers||[])if(mark.ms<=seconds*1000)index=mark.index;
 return index;
}
