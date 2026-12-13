'use strict';
// Real Shuffle entry point, simulated TV transport and clock; no account or network.
const assert = require('assert');
const mod = require('../x.js'), S = mod.state;
const first = 'VLPLslow', cached = 'VLPLcached', other = 'VLPLother';
const approved = 'abcdefghijk', blocked = 'zzzzzzzzzzz';
const calls = [], timers = new Set();
const tick = () => new Promise(resolve => setImmediate(resolve));
const route = id => { globalThis.location.hash = '#/browse?c=' + id; };
const defer = () => { let resolve; const promise = new Promise(r => { resolve = r; }); return {promise, resolve}; };
const page = id => ({contents:{tvBrowseRenderer:{content:{tvSurfaceContentRenderer:{content:{
  twoColumnRenderer:{rightColumn:{playlistVideoListRenderer:{
    playlistId:id.slice(2), contents:[approved,blocked].map(videoId => ({playlistVideoRenderer:{videoId}}))
  }}}
}}}}}});
const reply = id => ({ok:true, json:async()=>page(id)});
function expire() {
  const active = Array.from(timers);
  assert(active.length && active.every(t => t.ms === 12000), 'missing deadline for playlist read');
  for (const t of active) if (timers.delete(t)) t.fn();
}
const saved = {setTimeout,clearTimeout,AbortController:globalThis.AbortController,
  location:globalThis.location,_yttv:globalThis._yttv};
async function run() {
  globalThis.setTimeout = (fn,ms)=>{const t={fn,ms};timers.add(t);return t;};
  globalThis.clearTimeout = t=>timers.delete(t);
  globalThis.location={origin:'https://www.youtube.com'};
  globalThis._yttv={one:{instance:{resolveCommand(cmd){calls.push(cmd.watchEndpoint.videoId);}}}};
  Object.assign(S,{ready:true,loggedIn:true,ctx:{client:{clientName:'TVHTML5'}}});
  for (const id of [first,cached,other]) S.shuffleControls.add(id);
  S.liked.add(approved);
  S.completePlaylists.add(cached);S.playlistMembers.set(cached,new Set([approved,blocked]));

  // A tap on a known list can play now, even while a previous list has no response.
  let n=0;
  const old=defer();
  S.fetch0=() => { n++;return old.promise; };
  route(first);
  const pending=mod.startPlaylistShuffle(first);
  assert.strictEqual(await mod.startPlaylistShuffle(first),false,'duplicate press');
  assert.strictEqual(n,1);
  route(cached);
  assert.strictEqual(await mod.startPlaylistShuffle(cached),true,'cached shuffle must not wait on another page');
  assert.deepStrictEqual(calls,[approved]);
  route(first);
  const late=page(first);
  late.continuations=[{nextContinuationData:{continuation:'never-read'}}];
  old.resolve({ok:true,json:async()=>late});
  assert.strictEqual(await pending,false);
  assert.strictEqual(n,1,'retired ticket may not page after navigating back');
  assert.deepStrictEqual(calls,[approved]);
  assert.strictEqual(timers.size,0);

  // Hanging after headers must be bounded too. Older TVs might not honor abort.
  for (const abort of [saved.AbortController,undefined]) {
    globalThis.AbortController=abort;
    const body=defer();let signal;
    S.fetch0=async (_,init)=>{signal=init.signal;return {ok:true,json:()=>body.promise};};
    const stalled=mod.startPlaylistShuffle(first);
    await tick();expire();
    assert.strictEqual(await stalled,false);
    if (abort) assert.strictEqual(signal.aborted,true);
    assert.strictEqual(S.shuffleLoading,null);
    S.fetch0=async()=>reply(first);
    const before=calls.length;
    assert.strictEqual(await mod.startPlaylistShuffle(first),true,'must allow same-page retry');
    body.resolve(page(first));await tick();
    assert.deepStrictEqual(calls.slice(before),[approved]);
  }

  // Repeated non-cancellable reads stop at two. Cached playback is independent.
  const slow=defer();let reads=0;
  S.fetch0=async () => {reads++;return slow.promise;};
  for(const id of [first,other,first]) {
    route(id);
    const job=mod.startPlaylistShuffle(id);
    if (timers.size) expire();
    assert.strictEqual(await job,false);
  }
  assert.strictEqual(reads,2);
  route(cached);assert.strictEqual(await mod.startPlaylistShuffle(cached),true);
  slow.resolve(reply(first));await tick();
  assert(calls.every(v=>v===approved));
  assert.strictEqual(timers.size,0);
  console.log('Shuffle: cached navigation, stale reads, duplicate presses, body deadlines, retry and bounded legacy reads passed.');
}
run().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>Object.assign(globalThis,saved));
