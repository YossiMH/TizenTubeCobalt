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
main().catch(e=>{console.error(e);process.exitCode=1});
