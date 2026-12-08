from pathlib import Path
p=Path("x.js")
s=p.read_text(encoding="utf-8")
old="var S={liked:new Set,subs:new Set,playlist:new Set,music:new Set,purchased:new Set,accountVideos:new Set,v2c:new Map,ctx:null,key:null,hdr:{},ready:false,p:null,fetch0:null,installed:false,errors:[],retries:0,loggedIn:null,lastLoggedIn:null,stripped:0,booting:false,mediaGate:'pending',statusEl:null,statusWatcher:null,xhrArmed:false,arm:null,armFail:0,allowedNames:new Set};"
new=old+"\nvar R={busy:false,pending:null,hash:null,installed:false};"
if old not in s: raise SystemExit("state anchor missing")
s=s.replace(old,new,1)
anchor="function ensure(){if(S.ready)return Promise.resolve(S);if(S.p)return S.p;cfg();if(!S.ctx)return Promise.resolve(null);S.p=bootWithRetry({}).then(function(r){renderStatus();if(typeof console!='undefined'&&console.log)console.log('[allowed-only] boot '+(r.ok?'ready':'unavailable, self-healing')+' ('+S.liked.size+' liked, '+S.subs.size+' subscribed)');if(!r.ok)heal({});return S});return S.p}"
insert=anchor+"""
async function verifyDirectVideo(v){if(!v)return false;if(S.ready&&ok(v))return true;try{cfg();if(S.ctx)ensure();for(var i=0;i<180&&!S.ready;i++){await sleep(1000);cfg();if(S.ctx)ensure()}if(!S.ready||S.loggedIn===false)return false;if(ok(v))return true;var x=await post('player',{videoId:v}),d=x&&x.videoDetails||{},id=d.videoId,c=uc(d.channelId)||uc(d.externalChannelId);if(id!==v||!c)return false;S.v2c.set(v,c);return ok(v,c)}catch(e){S.errors.push('direct '+e);return false}}
function gateDirectRoute(){try{if(R.busy||!w.location)return;var v=routeVideoId();if(!v||ok(v))return;R.busy=true;R.pending=v;R.hash=w.location.hash||('#/watch?v='+v);w.location.hash='#/';verifyDirectVideo(v).then(function(allowed){var same=R.pending===v,h=R.hash;R.busy=false;if(same){R.pending=null;R.hash=null}if(allowed&&same&&h)w.location.hash=h;else if(same&&typeof console!='undefined'&&console.log)console.log('[allowed-only] direct route blocked '+v)})}catch(e){R.busy=false}}
function installRouteGate(){if(R.installed)return;R.installed=true;if(w.addEventListener)w.addEventListener('hashchange',function(){if(w.setTimeout)w.setTimeout(gateDirectRoute,0);else gateDirectRoute()});if(w.setTimeout)w.setTimeout(gateDirectRoute,0)}
"""
if anchor not in s: raise SystemExit("ensure anchor missing")
s=s.replace(anchor,insert,1)
old_install="function guard(){if(!S.installed)return;try{if(typeof w.XMLHttpRequest=='function'){var q=w.XMLHttpRequest.prototype;if(q&&!q.__ttWrap){delete q.__ao;try{installXhr()}catch(e){S.armFail++}}else if(!S.xhrArmed&&S.arm){S.arm()}}if(typeof w.fetch=='function'&&(!w.fetch.__tt||!S.fetch0)){installFetch()}if(w.HTMLMediaElement)installMediaGuard()}catch(e){}}function install(){if(S.installed)return;S.installed=true;bridge();installFetch();installXhr();installMediaGuard();cfg();renderStatus();watchStatus();guard();if(typeof console!='undefined'&&console.log)console.log('[allowed-only] filter active');if(S.ctx)ensure()}"
new_install=old_install.replace("installMediaGuard();cfg();","installMediaGuard();installRouteGate();cfg();")
if old_install not in s: raise SystemExit("install anchor missing")
s=s.replace(old_install,new_install,1)
old_export="installMediaGuard:installMediaGuard,retryDelaySchedule:retryDelaySchedule"
new_export="installMediaGuard:installMediaGuard,verifyDirectVideo:verifyDirectVideo,gateDirectRoute:gateDirectRoute,installRouteGate:installRouteGate,retryDelaySchedule:retryDelaySchedule"
if old_export not in s: raise SystemExit("export anchor missing")
s=s.replace(old_export,new_export,1)
p.write_text(s,encoding="utf-8")
