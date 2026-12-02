/* One-to-one visible-word matching, preferring movement over stationary reuse. */
export function wordKey(text){return text.normalize('NFKC').toLowerCase().replace(/[’‘]/g,"'").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu,'');}
const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
export function matchWords(outgoing,incoming){
 const groups=new Map(),pairs=[];
 outgoing.forEach((word,i)=>{if(word.key){if(!groups.has(word.key))groups.set(word.key,{old:[],next:[]});groups.get(word.key).old.push(i);}});
 incoming.forEach((word,i)=>groups.get(word.key)?.next.push(i));
 for(const {old,next} of groups.values()){
  // When duplicates compete for a single match, carry the designated focal copy in either direction.
  if((old.length===1&&next.length>1)||(next.length===1&&old.length>1)){
   const from=old.length===1?old[0]:old.find(i=>outgoing[i].focal);
   const to=next.length===1?next[0]:next.find(i=>incoming[i].focal);
   if(from!==undefined&&to!==undefined){
    pairs.push({from,to,stationary:distance(outgoing[from],incoming[to])<=2});continue;
   }
  }
  // First maximize moved matches. Augmenting paths prevent a greedy assignment from
  // stranding a repeated word at its original location when a swap is possible.
  const candidates=new Map(old.map(i=>[i,next.filter(j=>distance(outgoing[i],incoming[j])>2).sort((a,b)=>distance(outgoing[i],incoming[a])-distance(outgoing[i],incoming[b]))]));
  // An unchanged word with no alternate destination must do the short return loop,
  // even if a surplus old copy could otherwise displace it from that only slot.
  const fixedOld=new Set(),fixedNext=new Set();
  for(const from of old)if(!candidates.get(from).length){
   const to=next.find(j=>!fixedNext.has(j));if(to===undefined)continue;
   fixedOld.add(from);fixedNext.add(to);pairs.push({from,to,stationary:true});
  }
  for(const from of old)candidates.set(from,candidates.get(from).filter(j=>!fixedNext.has(j)));
  const owners=new Map();
  function assign(i,seen){
   for(const j of candidates.get(i)){
    if(seen.has(j))continue;seen.add(j);
    if(!owners.has(j)||assign(owners.get(j),seen)){owners.set(j,i);return true;}
   }
   return false;
  }
  for(const i of old.filter(i=>!fixedOld.has(i)).sort((a,b)=>candidates.get(a).length-candidates.get(b).length))assign(i,new Set());
  const usedOld=new Set([...fixedOld,...owners.values()]),usedNext=new Set([...fixedNext,...owners.keys()]);
  for(const [to,from] of owners)pairs.push({from,to,stationary:false});
  for(const from of old)if(!usedOld.has(from)){
   const to=next.find(j=>!usedNext.has(j));if(to===undefined)continue;
   usedNext.add(to);pairs.push({from,to,stationary:distance(outgoing[from],incoming[to])<=2});
  }
 }
 return pairs;
}
