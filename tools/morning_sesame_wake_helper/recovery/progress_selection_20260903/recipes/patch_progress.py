from pathlib import Path
p=Path("x.js")
s=p.read_text(encoding="utf-8")
s=s.replace("var REASON='Only videos you liked or videos from channels you subscribe to are available.';",
"""var REASON='Only videos you liked or videos from channels you subscribe to are available.';
var MORNING_CHANNEL='UC7DM7591Xkt1M2D3fs_wAlg',MORNING_PARAMS='EgZ2aWRlb3PyBgQKAjoA';""")
needle="async function accountLibraries(env){"
insert="""function resumePercent(x){var r=null;walk(x,function(o){if(r!==null)return;var q=o&&o.thumbnailOverlayResumePlaybackRenderer,n=q&&Number(q.percentDurationWatched);if(Number.isFinite(n))r=Math.max(0,Math.min(100,n))});return r}
function collectMorningProgress(x,t){t=t||{};walk(x,function(o,p){var k=p.length?String(p[p.length-1]):'';if(k!=='tileRenderer'||o.contentType!=='TILE_CONTENT_TYPE_VIDEO')return;var v=vid(o);if(!v||Object.prototype.hasOwnProperty.call(t,v))return;var n=resumePercent(o);t[v]=n===null?0:n});return t}
async function publishMorningProgress(env){env=env||{};var m={};try{await optionalPages('browse',{browseId:MORNING_CHANNEL,params:MORNING_PARAMS},function(x){collectMorningProgress(x,m)},4,env.apiBase);var ks=Object.keys(m),f=S.fetch0||(typeof w.fetch=='function'?w.fetch.bind(w):null);if(ks.length&&f)await f('http://localhost:8012/apps/YouTube',{method:'POST',mode:'no-cors',headers:{'content-type':'application/x-www-form-urlencoded'},body:'yumi=morning-sesame&ms_progress='+encodeURIComponent(JSON.stringify(m))})}catch(e){if(typeof console!='undefined'&&console.log)console.log('[allowed-only] morning progress unavailable '+e)}return m}
"""
if needle not in s: raise SystemExit("accountLibraries marker missing")
s=s.replace(needle,insert+needle,1)
old="accountLibraries(env)]).catch(function(){});"
new="accountLibraries(env),publishMorningProgress(env)]).catch(function(){});"
if old not in s: raise SystemExit("boot marker missing")
s=s.replace(old,new,1)
old="collectChannelNames:collectChannelNames,tileShouldStay:tileShouldStay,sweepDom:sweepDom}"
new="collectChannelNames:collectChannelNames,tileShouldStay:tileShouldStay,sweepDom:sweepDom,collectMorningProgress:collectMorningProgress,publishMorningProgress:publishMorningProgress}"
if old not in s: raise SystemExit("export marker missing")
s=s.replace(old,new,1)
p.write_text(s,encoding="utf-8")
