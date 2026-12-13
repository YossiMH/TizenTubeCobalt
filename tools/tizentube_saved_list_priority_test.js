'use strict';
// Large cold scan: every fetch is synthetic. No account, titles or real IDs.
// Each of three workers takes two simulated seconds per existing playlist.
const assert=require('assert');
const mod=require('../x.js'), S=mod.state;
const saved='phone-save1', liked='phone-like1', blocked='notallowed1';
const later=()=>new Promise(r=>setImmediate(r));
const row=videoId=>({playlistVideoRenderer:{videoId}});
const card=contentId=>({tileRenderer:{contentType:'TILE_CONTENT_TYPE_PLAYLIST',contentId}});
const reply=x=>({ok:true,json:async()=>x});
const page=v=>reply({contents:[row(v)]});
const lists=Array.from({length:75},(_,i)=>'PL'+i);
const delayed=[], counts=new Map();
const now=Date.now;
let clock=1000000, added=false, cards=0, active=0, peak=0;
function listed() {
  for (const route of ['search','browse']) {
    const x=mod.processApiPayload(new URL('https://www.youtube.com/youtubei/v1/'+route),
      {contents:[saved,liked,blocked,'oldVLPL1'].map(row)},{});
    assert.deepStrictEqual(x.contents,[row(saved),row(liked)],route+' membership and revocation');
  }
}
async function fetchFake(_,init) {
  const {browseId:id}=JSON.parse(init.body);
  if(id==='VLLL')return page(added?liked:'prior-like1');
  active++;peak=Math.max(active,peak);
  try {
    if(id==='FElibrary'){
      cards++;
      await Promise.resolve();
      return reply({contents:lists.map(card)});
    }
    counts.set(id,(counts.get(id)||0)+1);
    if(id==='VLPLadded')return page(saved);
    await new Promise(r=>delayed.push(r));
    return page('old'+id);
  } finally { active--; }
}
async function run() {
  Date.now=()=>clock;
  Object.assign(S,{ctx:{client:{clientName:'TVHTML5'}},ready:true,loggedIn:true,fetch0:fetchFake});
  const first=mod.refreshRecentAccountLibrary({});
  await later();
  assert.strictEqual(delayed.length,3);
  added=true;
  lists.splice(lists.indexOf('PL1'),1);  // an in-flight list is removed
  lists.splice(lists.indexOf('PL73'),1); // a queued list is removed
  lists.unshift('PLadded');
  let likedAt,savedAt;
  for(let sec=2;sec<=64;sec+=2){
    clock+=2000;
    delayed.splice(0).forEach(f=>f());await later();
    if(Date.now()>=S.librarySyncAfter)mod.refreshRecentAccountLibrary({});
    await later();
    if(!likedAt&&mod.allowed(liked))likedAt=sec;
    if(!savedAt&&mod.allowed(saved))savedAt=sec;
    if(sec===30) {
      assert.strictEqual(savedAt,30,'new list should not wait for a 50-second cold scan plus another poll');
      assert.strictEqual(likedAt,30);
      assert(delayed.length,'old lists must still be in flight');
      listed();
    }
  }
  await first;
  assert.strictEqual(peak,3,'include the index in the three-reader budget');
  assert.strictEqual(cards,2);
  assert(!counts.has('VLPL73'),'do not request revoked backlog entries');
  assert([...counts.values()].every(n=>n===1),'never duplicate a pending playlist download');
  assert(S.completePlaylists.has('VLPL74'),'do not starve the end of the backlog');
  assert.strictEqual(S.pendingSavedPlaylists.size,0);
  listed();
  console.log('PASS cold scan: saved playlist and like at 30s, revocation, no duplicate reads, three active at most');
}
run().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{
  Date.now=now;
  delayed.splice(0).forEach(f=>f());
});
