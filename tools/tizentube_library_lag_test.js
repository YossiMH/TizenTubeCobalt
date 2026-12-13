'use strict';
// No real account: turn optional enrichment, a large playlist and a hung JSON
// read into independent deterministic blockers, then advance the polling clock.
const assert = require('assert');
const mod = require('../x.js');
const S = mod.state;
const later = () => new Promise(resolve => setImmediate(resolve));
const drain = async () => { for (let i=0;i<9;i++) await later(); };
const page = video => ({ contents:[{playlistVideoRenderer:{videoId:video}}] });
const index = ids => ({ contents:ids.map(id=>({tileRenderer:{contentType:'TILE_CONTENT_TYPE_PLAYLIST',contentId:id}})) });
const response = x => ({ok:true,json:async()=>x});
const original = {setTimeout,clearTimeout,now:Date.now,AbortController:globalThis.AbortController};
let stamp=1000000, timers=new Set();
function setup(source) {
  Object.assign(S,{ctx:{client:{clientName:'TV'}},ready:true,loggedIn:true,
      librarySync:null,librarySyncAfter:0,likesJob:null,likesChecked:0,likesPollAt:0,
      likedHead:null,likedComplete:false,fetch0:async(_,init)=>{
        const body=JSON.parse(init.body);
        return source(body.browseId||body.continuation,init);
      }});
  for (const k of ['liked','playlist','savedPlaylists','playlistMembers','completePlaylists',
      'playlistFingerprints','playlistChecked','pendingSavedPlaylists']) S[k].clear();
  Date.now=()=>stamp;
  globalThis.setTimeout=(fn,ms)=>{let t={fn,ms};timers.add(t);return t};
  globalThis.clearTimeout=t=>timers.delete(t);
}
function elapse(ms) {
  stamp+=ms;
  for (const t of Array.from(timers)) if (t.ms<=ms&&timers.delete(t)) t.fn();
}
async function unrelated() {
  let release, busy=false, saved=false, scans=0;
  const wait=new Promise(r=>{release=r});
  setup(async id=>{
    if(id==='FEmusic_library'){busy=true;await wait;}
    if(id==='VLLL')return response(page('favorite'));
    if(id==='FElibrary'){scans++;return response(index(saved?['PLafter']:[]));}
    if(id==='VLPLafter')return response(page('newly-saved'));
    return response({contents:[]});
  });
  try{
    mod.startBackgroundEnrichment({});
    elapse(2500);await drain();
    assert(busy,'test did not hit optional music path');
    saved=true;stamp+=30001;
    mod.refreshRecentAccountLibrary({});await drain();
    assert(mod.allowed('newly-saved'),'a slow optional music read must not block a new phone playlist');
    assert.strictEqual(scans,2);
  }finally{release();await drain();}
}
async function pool() {
  let release, active=0,peak=0;
  const wait=new Promise(r=>{release=r});
  setup(async id=>{
    if(id==='VLLL')return response(page('favorite'));
    if(id==='FElibrary')return response(index(['PLslow','PLb','PLc','PLd','PLe','PLf']));
    active++;peak=Math.max(peak,active);
    try{if(id==='VLPLslow')await wait;else await later();return response(page(id+'-member'));}
    finally{active--;}
  });
  try{
    const job=mod.refreshRecentAccountLibrary({});
    await drain();
    assert(mod.allowed('VLPLf-member'),'one slow request must not stall unrelated playlists');
    assert(!mod.allowed('VLPLslow-member'));
    assert.strictEqual(peak,3);
    assert.strictEqual(mod.refreshRecentAccountLibrary({}),job);
    release();await job;
    assert(mod.allowed('VLPLslow-member'));
  }finally{release();await drain();}
}
async function hungBody(hasCancel) {
  globalThis.AbortController=hasCancel?original.AbortController:undefined;
  let finish, calls=0,signal;
  const wait=new Promise(r=>{finish=r});
  setup(async(id,init)=>{
    if(id==='FElibrary')return response(index([]));
    assert.strictEqual(id,'VLLL');
    if(++calls>1)return response(page('current'));
    signal=init.signal;
    return {ok:true,json:async()=>{await wait;return page('expired')}};
  });
  try{
    mod.refreshRecentAccountLibrary({});await drain();
    elapse(31000);await drain();
    assert(!S.likesJob,'a stuck JSON body must release the likes job');
    if(hasCancel)assert(signal&&signal.aborted,'cancel timed-out network activity where supported');
    await mod.refreshRecentAccountLibrary({});
    assert(mod.allowed('current'));
    finish();await drain();
    assert(!mod.allowed('expired'),'late data cannot write after timeout');
    assert.strictEqual(timers.size,0);
  }finally{finish();await drain();}
}
async function capped() {
  globalThis.AbortController=undefined;
  let unblock,likes=0,saved=0,wedged=true;
  const wait=new Promise(r=>{unblock=r});
  setup(async id=>{
    if(id==='FElibrary')return response(index(['PL1','PL2','PL3']));
    if(id==='VLLL')likes++;
    else saved++;
    if(wedged){await wait;return response(page('timed-out'));}
    return response(page(id+'-fresh'));
  });
  async function refresh(){
    const job=mod.refreshRecentAccountLibrary({});
    await drain();elapse(31000);await drain();await job;
  }
  try{
    for(let i=0;i<10;i++)await refresh();
    assert.deepStrictEqual([likes,saved],[2,6]);
    assert.strictEqual(S.pendingSavedPlaylists.size,3);
    wedged=false;unblock();await drain();
    assert(!mod.allowed('timed-out'));
    await refresh();
    assert.strictEqual(S.pendingSavedPlaylists.size,0);
    assert(mod.allowed('VLLL-fresh')&&mod.allowed('VLPL3-fresh')&&!mod.allowed('timed-out'));
    assert.strictEqual(timers.size,0);
  }finally{unblock();await drain();}
}
const channel=id=>({contents:[{channelRenderer:{channelId:id,title:{simpleText:id}}}]});
async function stalledBoot() {
  globalThis.AbortController=original.AbortController;
  let calls=0,unblock,result;
  const wait=new Promise(r=>{unblock=r});
  setup(async id=>{
    if(id==='VLLL'){
      if(++calls===1){await wait;return response(page('expired-at-boot'));}
      return response(page('boot-like'));
    }
    assert.strictEqual(id,'FEchannels');
    return response(channel(calls===1?'UCpartial':'UCcurrent'));
  });
  S.subs.clear();S.allowedNames.clear();S.errors.length=0;
  try{
    mod.bootWithRetry({maxAttempts:2,baseDelayMs:50}).then(r=>{result=r;});
    await drain();assert(!S.ready);
    elapse(12000);await drain();elapse(50);await drain();
    assert(result&&result.ok,'hung boot must release the renderer and retry');
    assert.strictEqual(result.attempts,2);
    assert(S.ready&&mod.allowed('boot-like')&&S.subs.has('UCcurrent'));
    assert(!S.subs.has('UCpartial')&&!S.allowedNames.has('ucpartial'));
    unblock();await drain();assert(!mod.allowed('expired-at-boot'));
  }finally{unblock();await drain();}
}
async function rotatedBoot() {
  let unblock,result;
  const wait=new Promise(r=>{unblock=r});
  setup(async id=>{if(id==='VLLL'){await wait;return {ok:false,status:403};}
                    return response(channel('UColder'));});
  S.subs.clear();S.allowedNames.clear();S.errors.length=0;
  try{
    mod.bootWithRetry({maxAttempts:1}).then(r=>{result=r;});
    await drain();
    S.ctx={client:{clientName:'TV'},user:{authenticatedUser:'second'}};
    S.loggedIn=true;S.ready=true;S.booting=false;
    unblock();await drain();
    assert(result&&result.superseded,'old login failure must not replace the new account with guest mode');
    assert(S.loggedIn&&S.ready&&!S.subs.has('UColder')&&!S.allowedNames.has('ucolder'));
    assert.strictEqual(S.errors.length,0);
  }finally{unblock();await drain();}
}
async function partialBoot() {
  setup(async id=>response(id==='VLLL'?{error:{code:503}}:channel('UCignored')));
  S.subs.clear();S.allowedNames.clear();S.errors.length=0;
  const result=await mod.bootWithRetry({maxAttempts:1});
  assert(!result.ok&&!result.guest&&!S.ready&&!S.subs.has('UCignored'),
    '200 error pages must not authorize a partial boot');
}
async function authHistory() {
  for(const last of ['unavailable','timeout','fake','mixed','auth']){
    let turn=0,unblock,result;
    const wait=new Promise(r=>{unblock=r});
    setup(async id=>{
      if(id==='VLLL')turn++;
      if(turn===1)return {ok:false,status:401};
      if(last==='auth')return {ok:false,status:403};
      if(last==='mixed')return {ok:false,status:id==='VLLL'?403:503};
      if(id==='FEchannels')return response(channel('UCpartial'));
      if(last==='timeout'){await wait;return response(page('discarded'));}
      if(last==='fake')throw Error('bad JSON at position 403');
      return {ok:false,status:503};
    });
    S.subs.clear();S.allowedNames.clear();S.errors.length=0;
    try{
      mod.bootWithRetry({maxAttempts:2,baseDelayMs:50}).then(r=>{result=r;});
      await drain();elapse(50);await drain();elapse(12000);await drain();
      assert(result&&!result.ok);
      assert(!S.subs.has('UCpartial')&&!mod.allowed('not-approved'));
      if(last==='auth'){
        assert(result.guest&&S.ready&&!S.loggedIn,'persistent 401/403 must enforce empty guest state');
      }else{
        assert(!result.guest&&!S.ready,'do not latch earlier 401 after '+last);
        S.fetch0=async(_,init)=>response(JSON.parse(init.body).browseId==='VLLL'?
          page('recovered'):channel('UCfresh'));
        const recovered=await mod.bootWithRetry({maxAttempts:1});
        assert(recovered.ok&&S.ready&&mod.allowed('recovered')&&S.subs.has('UCfresh'));
      }
      unblock();await drain();
      assert(!mod.allowed('discarded'));
    }finally{unblock();await drain();timers.clear();}
  }
}
async function run() {
  for(const test of [unrelated, pool, ()=>hungBody(true), ()=>hungBody(false), capped, stalledBoot, rotatedBoot, partialBoot, authHistory]){
    timers.clear();
    try {await test();console.log('PASS',test.name||'hung body');}
    catch(e){console.error('FAIL',test.name,e.message);process.exitCode=1;}
  }
}
run().finally(()=>{
  globalThis.setTimeout=original.setTimeout;globalThis.clearTimeout=original.clearTimeout;
  globalThis.AbortController=original.AbortController;Date.now=original.now;
});
