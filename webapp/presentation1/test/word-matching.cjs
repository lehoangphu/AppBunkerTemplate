const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
(async()=>{
 const source=fs.readFileSync(path.join(__dirname,'../static/js/word-matching.js'),'utf8');const {wordKey,matchWords}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
 const word=(text,x,y=0)=>({key:wordKey(text),x,y});
 assert.equal(wordKey('“Orbit,”'),'orbit');assert.equal(wordKey('can’t'),wordKey("can't"));assert.equal(wordKey('✦'),'');assert.equal(wordKey('Ｍｏｏｎ'),'moon');
 const check=(a,b)=>{const pairs=matchWords(a,b);assert.equal(new Set(pairs.map(p=>p.from)).size,pairs.length);assert.equal(new Set(pairs.map(p=>p.to)).size,pairs.length);for(const p of pairs)assert.equal(a[p.from].key,b[p.to].key);return pairs;};
 let pairs=check([word('Orbit',0),word('orbit',100)],[word('orbit',0),word('ORBIT',100)]);assert.equal(pairs.length,2);assert(pairs.every(p=>p.from!==p.to&&!p.stationary));
 pairs=check([word('Moon',0)],[word('moon',0)]);assert.equal(pairs.length,1);assert(pairs[0].stationary);
 pairs=check([word('Moon',0),word('moon',100)],[word('moon',0)]);assert.deepEqual(pairs,[{from:0,to:0,stationary:true}]);
 pairs=check([word('moon',0)],[word('moon',0),word('moon',100)]);assert.deepEqual(pairs,[{from:0,to:1,stationary:false}]);
 pairs=check([word('moon',0),word('moon',100)],[word('moon',100),word('moon',200)]);assert.equal(pairs.length,2);assert(pairs.every(p=>!p.stationary));
 pairs=check([word('moon',0),word('moon',100)],[word('moon',0),word('moon',0)]);assert.equal(pairs.length,2);assert.equal(pairs.filter(p=>p.stationary).length,1);
 const credit=[word('$150',0),word('$150',40),{...word('$150',100),focal:true}],agenda=[word('$150',0)];
 assert.deepEqual(check(credit,agenda),[{from:2,to:0,stationary:false}]);
 assert.deepEqual(check(agenda,credit),[{from:0,to:2,stationary:false}]);
 assert.equal(check([word('moon',0),word('✦',1)],[word('comet',1),word('✦',2)]).length,0);
 const dense=Array.from({length:160},(_,i)=>word('the',i*10));pairs=check(dense,dense);assert.equal(pairs.length,160);assert(pairs.every(p=>!p.stationary));
 console.log('PASS word matching: punctuation/case, duplicate swaps, single-word loops, focal priority, maximum moved matches and bounded dense groups');
})().catch(error=>{console.error(error);process.exitCode=1;});
