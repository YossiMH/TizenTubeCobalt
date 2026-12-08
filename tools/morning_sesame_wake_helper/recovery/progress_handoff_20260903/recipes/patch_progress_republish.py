from pathlib import Path
p=Path("x.js")
s=p.read_text(encoding="utf-8")
s=s.replace("allowedNames:new Set};","allowedNames:new Set,morningProgress:null};",1)
old="""async function publishMorningProgress(env){env=env||{};var m={};try{await optionalPages('browse',{browseId:MORNING_CHANNEL,params:MORNING_PARAMS},function(x){collectMorningProgress(x,m)},4,env.apiBase);var ks=Object.keys(m),f=S.fetch0||(typeof w.fetch=='function'?w.fetch.bind(w):null);if(ks.length&&f)await f('http://localhost:8012/apps/YouTube',{method:'POST',mode:'no-cors',headers:{'content-type':'application/x-www-form-urlencoded'},body:'yumi=morning-sesame&ms_progress='+encodeURIComponent(JSON.stringify(m))})}catch(e){if(typeof console!='undefined'&&console.log)console.log('[allowed-only] morning progress unavailable '+e)}return m}"""
new="""async function writeMorningProgress(m){var f=S.fetch0||(typeof w.fetch=='function'?w.fetch.bind(w):null);if(!f||!m||!Object.keys(m).length)return false;try{await f('http://localhost:8012/apps/YouTube',{method:'POST',mode:'no-cors',headers:{'content-type':'application/x-www-form-urlencoded'},body:'yumi=morning-sesame&ms_progress='+encodeURIComponent(JSON.stringify(m))});return true}catch(e){return false}}
async function publishMorningProgress(env){env=env||{};var m={};try{await optionalPages('browse',{browseId:MORNING_CHANNEL,params:MORNING_PARAMS},function(x){collectMorningProgress(x,m)},4,env.apiBase);if(Object.keys(m).length){S.morningProgress=m;await writeMorningProgress(m);if(typeof w.setTimeout=='function')[4000,8000,12000,16000,20000,24000,28000,32000,36000,40000].forEach(function(ms){w.setTimeout(function(){writeMorningProgress(S.morningProgress)},ms)})}}catch(e){if(typeof console!='undefined'&&console.log)console.log('[allowed-only] morning progress unavailable '+e)}return m}"""
if old not in s: raise SystemExit("publish marker missing")
s=s.replace(old,new,1)
s=s.replace("S.allowedNames.clear();S.errors=[]","S.allowedNames.clear();S.morningProgress=null;S.errors=[]",1)
s=s.replace("publishMorningProgress:publishMorningProgress}","publishMorningProgress:publishMorningProgress,writeMorningProgress:writeMorningProgress}",1)
p.write_text(s,encoding="utf-8")
