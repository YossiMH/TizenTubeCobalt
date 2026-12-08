const fs = require('fs');
const mod = require('./x.js');
function reset() { mod.state.liked.clear(); mod.state.subs.clear(); mod.state.v2c.clear(); mod.state.stripped = 0; mod.state.ready = false; }
function walk(x, fn) { if (x && typeof x === 'object') { fn(x); for (const k in x) walk(x[k], fn); } }
function channelOf(o) {
  let cid = null;
  walk(o, z => {
    if (cid) return;
    for (const k of ['channelId','externalChannelId','browseId']) if (typeof z[k] === 'string' && /^UC[\w-]+$/.test(z[k])) { cid = z[k]; return; }
    if (z.browseEndpoint && typeof z.browseEndpoint.browseId === 'string' && /^UC[\w-]+$/.test(z.browseEndpoint.browseId)) cid = z.browseEndpoint.browseId;
  });
  return cid;
}
const search = JSON.parse(fs.readFileSync('.temp/live-search.json', 'utf8'));
reset(); mod.state.loggedIn = true; mod.state.liked.add('W_8YliFlYmw'); mod.state.subs.add('UC4tAgeVdaNB5vD_mBoxg50w');
const out = mod.filterTree(JSON.parse(JSON.stringify(search)));
const rows = [];
walk(out, o => { if (o && typeof o.videoId === 'string') rows.push(o.videoId + ' -> ' + channelOf(o)); });
const uniq = [...new Set(rows)];
console.log('signed-in survivors (' + uniq.length + '):');
uniq.forEach(r => console.log('  ' + r));
const leaks = uniq.filter(r => { const c = r.split(' -> ')[1]; return !(mod.state.subs.has(c) || r.indexOf('W_8YliFlYmw') === 0); });
console.log('LEAKS (survivor whose channel is not subscribed and not liked): ' + leaks.length);
leaks.forEach(l => console.log('  LEAK ' + l));
