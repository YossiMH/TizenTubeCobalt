const fs = require('fs');
const mod = require('./head_x_check.js');
function reset() { mod.state.liked.clear(); mod.state.subs.clear(); mod.state.v2c.clear(); mod.state.stripped = 0; mod.state.ready = false; }
function countVideos(x) { let n = 0; if (x && typeof x === 'object') { if (typeof x.videoId === 'string' || (x.videoDetails && x.videoDetails.videoId)) n++; for (const k in x) n += countVideos(x[k]); } return n; }
function collectVideoIds(x, out) { if (x && typeof x === 'object') { if (typeof x.videoId === 'string') out.push(x.videoId); if (x.videoDetails && x.videoDetails.videoId) out.push(x.videoDetails.videoId); for (const k in x) collectVideoIds(x[k], out); } return out; }
function collectChannelIds(x, out) { if (x && typeof x === 'object') { const a = [x.channelId, x.externalChannelId, x.browseId, x.browseEndpoint && x.browseEndpoint.browseId]; for (const c of a) if (typeof c === 'string' && /^UC[\w-]+$/.test(c)) out.push(c); for (const k in x) collectChannelIds(x[k], out); } return out; }
const search = JSON.parse(fs.readFileSync('.temp/live-search.json', 'utf8'));
const browse = JSON.parse(fs.readFileSync('.temp/live-browse.json', 'utf8'));
for (const [name, data] of [['search', search], ['browse', browse]]) {
  const total = countVideos(data);
  const uniqV = [...new Set(collectVideoIds(data, []))];
  const uniqC = [...new Set(collectChannelIds(data, []))];
  console.log('=== ' + name + ': total video nodes=' + total + ', unique videoIds=' + uniqV.length + ', unique channels=' + uniqC.length);
  reset(); mod.state.loggedIn = false;
  const so = JSON.parse(JSON.stringify(data)); mod.state.stripped = 0;
  const soOut = mod.filterTree(so);
  console.log('  signed-out: survivors=' + countVideos(soOut) + ' (stripped ' + mod.state.stripped + ')');
  reset(); mod.state.loggedIn = true;
  const allowedV = uniqV[0], allowedC = uniqC[0];
  if (allowedV) mod.state.liked.add(allowedV);
  if (allowedC) mod.state.subs.add(allowedC);
  const si = JSON.parse(JSON.stringify(data)); mod.state.stripped = 0;
  const siOut = mod.filterTree(si);
  const survIds = collectVideoIds(siOut, []);
  console.log('  signed-in allowed=[liked=' + allowedV + ', sub=' + allowedC + ']: survivors=' + countVideos(siOut) + ' (stripped ' + mod.state.stripped + ')');
  const bad = survIds.filter(v => v !== allowedV);
  if (bad.length) console.log('  !! survivors NOT in allowlist: ' + JSON.stringify(bad.slice(0,5)));
}
