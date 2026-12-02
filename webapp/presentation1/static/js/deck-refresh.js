/* Upgrade only recognizable supplied decks; personal edits and imported decks stay private. */
export const canonicalDeck=deck=>JSON.stringify(deck.map(row=>Object.fromEntries(Object.entries(row).sort(([a],[b])=>a<b?-1:a>b?1:0))));
export async function fingerprint(deck){
 const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonicalDeck(deck)));
 return [...new Uint8Array(digest)].map(n=>n.toString(16).padStart(2,"0")).join("");
}
export async function needsDefaultUpgrade(saved,current,known){
 if(!Array.isArray(saved.deck)||saved.deckOrigin==="custom"||canonicalDeck(saved.deck)===canonicalDeck(current))return false;
 const hash=await fingerprint(saved.deck);
 return known.includes(hash)||(saved.deckOrigin==="default"&&saved.defaultDeckFingerprint===hash);
}
