'use strict';
// Exercise phone changes invisible to a metadata-only cache. Never contact a
// real account; the only inputs are signed-in library routes and fake clocks.
const assert = require('assert');
const mod = require('../x.js');
const state = mod.state;
const page = (v, token) => ({
  contents: { playlistVideoListRenderer: {
    contents: [{ tileRenderer: { contentType: 'TILE_CONTENT_TYPE_VIDEO', contentId: v } }],
    continuations: token ? [{ nextContinuationData: { continuation: token } }] : []
  }}
});
const card = id => ({ tileRenderer: { contentType:'TILE_CONTENT_TYPE_PLAYLIST',
  contentId:id, metadata:{ title:{simpleText:'Unchanged'}, count:{simpleText:'1'} } } });
const allowed = v => mod.allowed(v);
const later = () => new Promise(resolve => setImmediate(resolve));
const assertListed = v => {
  for (const route of ['search', 'browse']) {
    const x = mod.processApiPayload(new URL('https://www.youtube.com/youtubei/v1/'+route),
      { contents:[{ videoId:v },{videoId:'not-approved'}] }, {});
    assert.deepStrictEqual(x.contents, [{videoId:v}], route+' membership must match');
  }
};
async function main() {
  const originalNow = Date.now;
  let now = originalNow();
  Date.now = () => now;
  const ids = Array.from({length:9}, (_,i) => 'PLsaved'+i);
  let revision=1, fail=false, requests=[], hold, count=0, peak=0;
  Object.assign(state, { ctx:{}, ready:true, loggedIn:true, librarySync:null });
  state.fetch0 = async (_, init) => {
    const body = JSON.parse(init.body), id = body.browseId || body.continuation;
    requests.push(id);
    count++; peak=Math.max(peak,count);
    try {
      await later();
      if (id==='VLLL') return { ok:true, json:async()=>page('same-head','later-likes') };
      if (id==='later-likes') return { ok:!fail, json:async()=>page('later-like-'+revision) };
      if (id==='FElibrary') return { ok:true, json:async()=>({ contents:ids.map(card) }) };
      if (id.startsWith('VLPLsaved')) {
        if (hold) await hold;
        return {ok:!fail, json:async()=>page('member-'+id+'-'+revision)};
      }
      throw Error('unexpected route');
    } finally { count--; }
  };
  const refresh=()=>mod.refreshRecentAccountLibrary({});
  try {
    await refresh();
    assertListed('later-like-1');
    assertListed('member-VLPLsaved0-1');
    assert(!allowed('not-approved'));
    requests=[]; revision=2; now+=30000;
    await refresh();
    assert.deepStrictEqual(requests.sort(),['FElibrary','VLLL'],'no cold scan on ordinary polls');
    now+=300000; requests=[];
    await refresh();
    assertListed('later-like-2');
    assert(!allowed('later-like-1'),'a revoked older like must not survive forever');
    const rescans=requests.filter(k=>k.startsWith('VLPLsaved')).length;
    assert(rescans>0&&rescans<=3,'rotate through a bounded slice of unchanged cards');
    for(let i=0;i<2;i++){now+=30000;await refresh();}
    for (const id of ids) {
      assertListed('member-VL'+id+'-2');
      assert(!allowed('member-VL'+id+'-1'));
    }
    assert(peak<=4,'at most three lists plus likes in flight');
    revision=3;fail=true;now+=300000;
    await refresh();
    assertListed('later-like-2');
    assert(!allowed('later-like-3'),'never learn from a failed response');
    assertListed('member-VLPLsaved0-2');
    fail=false;now+=30000;
    await refresh();
    assertListed('later-like-3');
    assert(!allowed('later-like-2'));
    // An unresponsive list must not suppress new phone likes indefinitely.
    let release;
    hold = new Promise(resolve=>{release=resolve});
    ids.push('PLsaved-lag');
    const stuck=refresh();
    for(let i=0;i<6;i++)await later();
    now+=300000; revision=4;
    const duplicate=refresh();
    for(let i=0;i<8;i++)await later();
    assertListed('later-like-4');
    assert.strictEqual(duplicate,stuck,'membership scans should stay single-flight');
    state.loggedIn=false; state.ctx={};
    release();await stuck;
    assert(!state.playlist.has('member-VLPLsaved-lag-4'),'old context cannot publish after sign-out');
    console.log('PASS unchanged head, membership rotation, refresh bounds, retry, lag, sign-out');
  } finally { Date.now=originalNow; }
}

// The server may reuse a continuation string. A response issued before a
// completed refresh cannot use either that token or the old account's context.
async function races() {
  const now=Date.now, fetch=global.fetch, previousInterval=global.setInterval;
  let stamp=now(), version=1, hold, failed=false;
  const api='https://www.youtube.com/youtubei/v1/browse';
  const req=body=>global.fetch(api,{method:'POST',body:JSON.stringify(body)});
  const read=(id,tail)=>page(id,tail);
  const source=async(_,init)=>{
    const b=JSON.parse(init.body),id=b.browseId||b.continuation;
    let response;
    if (id==='VLLL') response=read('head-'+version,'more');
    else if (id==='FEchannels')response={contents:[]};
    else if (id==='FElibrary') response={contents:[card('PLrace')]};
    else if (id==='VLPLrace') response=read('list-head-'+version,'list-more');
    else if (id==='more'||id==='list-more') {
      const item=id+'-'+version;
      if(failed)return new Response('',{status:503});
      response=read(item);
    } else throw Error('unexpected route: '+id);
    if (hold && !b.context) await hold; // foreground request only, not background scans
    return new Response(JSON.stringify(response));
  };
  try {
    global.fetch=source;global.setInterval=()=>0;
    Object.assign(state,{ctx:{user:{authenticatedUser:'fixture1'}},ready:true,
      loggedIn:true,librarySync:null,likesJob:null,likedComplete:false});
    Date.now=()=>stamp;
    mod.install(); state.fetch0=source;
    await mod.refreshRecentAccountLibrary({});
    assertListed('more-1');assertListed('list-more-1');
    await req({browseId:'VLLL'});await req({browseId:'VLPLrace'});
    let release;
    hold=new Promise(resolve=>{release=resolve});
    const oldLiked=req({continuation:'more'}),oldSaved=req({continuation:'list-more'});
    await later();stamp+=300000;version=2;
    await mod.refreshRecentAccountLibrary({});
    assert(!allowed('more-1')&&!allowed('list-more-1'));
    release();await Promise.all([oldLiked,oldSaved]);
    assert(!allowed('more-1')&&!allowed('list-more-1'),'stale continuations must not restore removed grants');
    mod.processApiPayload(new URL(api), page('delayed'), {continuation:'list-more'});
    assert(!allowed('delayed'),'consumed background tokens cannot grant later access');
    hold=null;version=3;failed=true;stamp+=300000;
    await mod.refreshRecentAccountLibrary({});
    assertListed('head-3');assertListed('list-head-3');
    assertListed('more-2');assertListed('list-more-2');
    assert(!state.likedComplete&&!state.completePlaylists.has('VLLL'));
    assert(state.pendingSavedPlaylists.has('VLPLrace'));
    failed=false;stamp+=30000;
    await mod.refreshRecentAccountLibrary({});
    assert(!allowed('more-2')&&!allowed('list-more-2'));
    assertListed('more-3');assertListed('list-more-3');
    hold=new Promise(resolve=>{release=resolve});
    version=4;
    const staleFirst=req({browseId:'VLLL'}),staleSaved=req({browseId:'VLPLrace'});
    await later();state.ctx={user:{authenticatedUser:'fixture2'}};
    assert.strictEqual(state.loggedIn,true);
    release();await Promise.all([staleFirst,staleSaved]);
    assert(!state.liked.has('head-4')&&!state.playlist.has('list-head-4'),'late first pages must respect a signed-in account switch');
    // A real request can carry the account change without a sign-out page.
    // Do not tie admission to the changing identity of ordinary request objects.
    state.liked.add('old-account-only');
    await req({browseId:'VLLL',context:{user:{authenticatedUser:'fixture3'}}});
    assert(!state.liked.has('old-account-only'),'changing the signed-in context must reset prior permissions');
    state.loggedIn=false;state.ctx=null;
    console.log('PASS foreground races, partial tail retry, signed-in account rotation');
  } finally {Date.now=now;global.fetch=fetch;global.setInterval=previousInterval;}
}
main().then(races).catch(e=>{console.error(e);process.exitCode=1});
