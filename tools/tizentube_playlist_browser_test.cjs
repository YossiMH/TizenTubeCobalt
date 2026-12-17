'use strict';
// Real isolated Chromium DOM/keyboard/media, fixture TV browse/dispatch shapes.
// No Android, YouTube, account, network other than private loopback, or real playlist.
const assert=require('node:assert/strict'), fs=require('node:fs'),path=require('node:path');
const cp=require('node:child_process'),http=require('node:http');
const [baseline,overlay,clip,chrome,stage,option]=process.argv.slice(2);
const raceOnly=option==='--retired-media-only', lateOnly=option==='--late-playing-only', toggleGapOnly=option==='--toggle-gap-only';
assert(option===undefined||raceOnly||lateOnly||toggleGapOnly,'unknown browser fixture option');
for(const p of [baseline,overlay,clip,chrome,stage])assert(p);
const sources={base:fs.readFileSync(baseline,'utf8'),candidate:fs.readFileSync(overlay,'utf8')};
const video=fs.readFileSync(clip);
const playlist='PLFixtureMedia';
const tracks=['fixture0201','fixture0202','fixture0203','fixture0204','fixture0205'];
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function boot(mode, app, list, ids){
 const base=location.origin;
 let media=document.querySelector('video'); const panel=document.querySelector('#panel');
 const pass=[],native=[],events=[],faults=[],dispatch=[]; let seekCount=0;
 const W={performance,console:{log(){},warn(){}}, setTimeout:setTimeout.bind(window),clearTimeout:clearTimeout.bind(window)};
 const loaded={exports:{}};
 new Function('window','module',app)(W,loaded);
 const api=loaded.exports,S=api.state;
 W.document=document; W.HTMLMediaElement=HTMLMediaElement; W.location=location;
 W.addEventListener=addEventListener.bind(window);
 W.fetch=()=>{throw Error('permission fixture may not fetch');};
 W._yttv={};
 S.ready=S.loggedIn=S.lastLoggedIn=true;
 S.ctx={client:{clientName:'TVHTML5'},user:{authenticatedUser:'local'}};
 for(const id of ids)S.liked.add(id);
 S.completePlaylists.add('VL'+list);
 S.playlistMembers.set('VL'+list,new Set(ids));
 S.shuffleControls.add('VL'+list);
 Math.random=()=>0;
 let source=null, endCount=0, owner=null, lastMedia=null, splitOnNext=false, holdOld=false, deferNext=false, deferred=null; const retired=[],readyEvents=[];
 function nav(hash){location.hash=hash;}
 function current(){
   const q=new URLSearchParams(location.hash.split('?')[1]||'');
   return {hash:location.hash,id:q.get('v'),list:q.get('list')};
 }
 function playClip(w){
   if(!ids.includes(w.videoId)){faults.push('ineligible command');return;}
   nav('#/watch?v='+w.videoId+(w.playlistId?'&list='+w.playlistId:''));
    if(deferNext){deferNext=false;deferred=w;return;}
   if(splitOnNext){
     splitOnNext=false;
     media.style.display='none';retired.push(media);
      if(holdOld)media.pause();else media.playbackRate=4;
     media=document.createElement('video');media.muted=true;media.playsInline=true;
     panel.before(media);wireMedia(media);
   }
   media.src=base+'/clip.webm?clip='+w.videoId;media.load();
   media.playbackRate=1.0;media.play().catch(e=>faults.push('native.play:'+e.name));
 }
 function normalNext(){
   const q=current(),i=ids.indexOf(q.id);
   if(q.list===list&&i>=0&&i+1<ids.length)playClip({videoId:ids[i+1],playlistId:list});
 }
 document.addEventListener('playing',e=>{
   if(e.target.tagName==='VIDEO'&&e.target.currentSrc)readyEvents.push({trusted:e.isTrusted,route:current().id,
       source:new URL(e.target.currentSrc).searchParams.get('clip'),foreground:e.target===media});
 },true);
 document.addEventListener('seeking',e=>{if(e.target===media)seekCount++;},true);
 document.addEventListener('ended',e=>{
   if(e.target.tagName!=='VIDEO')return;
   const ev=e.target;
   endCount++; events.push({kind:'ended',isTrusted:e.isTrusted,route:current(),retired:ev!==media,source:ev.currentSrc?new URL(ev.currentSrc).searchParams.get('clip'):null});
 },true);
 function wireMedia(m){
   m.addEventListener('loadedmetadata',e=>{
     if(m===media)lastMedia={id:current().id,src:new URL(m.currentSrc).searchParams.get('clip'),trusted:e.isTrusted};
   });
   m.addEventListener('ended',()=>normalNext());
 }
 wireMedia(media);
 W._yttv.dispatcher={instance:{resolveCommand(command){
   const w=command.watchEndpoint,b=command.browseEndpoint, sig=command.signalAction;
   if(w){native.push({kind:'watch',id:w.videoId,list:w.playlistId||null}); playClip(w);}
   else if(b){
    native.push({kind:'browse',id:b.browseId||null});
    if(b.browseId==='VL'+list){media.pause();nav('#/browse?c=VL'+list);}
   }
   else if(sig?.signal==='PLAYER_PLAY_NEXT'){native.push({kind:'native-next'});normalNext();}
   return true;
 }}};
 function PlayerActions(){
   this.props={data:{engagementActions:[
    {type:'TRANSPORT_CONTROLS_BUTTON_TYPE_FEATURED_ACTION',button:{buttonRenderer:{
      text:{simpleText:'Next video'},navigationEndpoint:{signalAction:{signal:'PLAYER_PLAY_NEXT'}}}}}
   ]}};
   this.getEngagement=function(){return this.props.data.engagementActions;};
 }
 W._yttv.PlayerActions=PlayerActions;
 function dispatchApi(cmd){return W._yttv.dispatcher.instance.resolveCommand(cmd);}
 function addButton(key,label,act,bind){
   const b=document.createElement('button');b.type='button';b.id=key;b.textContent=label;
   b.addEventListener('click',async e=>{
     dispatch.push({key,byKeyboard:e.detail===0,trusted:e.isTrusted,from:current()});
     try{await act(e);if(bind)await new Promise(r=>setTimeout(r,90));render();}
     catch(x){faults.push(String(x.message||x));}
   });
   panel.append(b);
 }
 function render(){
   const r=current(),visibleKey=r.hash+":"+Boolean(S.shuffleQueue); if(visibleKey===lastRenderKey&&panel.children.length)return; lastRenderKey=visibleKey; panel.replaceChildren();
   if(r.hash.startsWith('#/entry')){
    addButton('result',source+' exact-list fixture',()=>dispatchApi({browseEndpoint:{browseId:'VL'+list}}));
   }else if(r.hash.startsWith('#/browse')){
    addButton('normal','Play',()=>dispatchApi({watchEndpoint:{videoId:ids[0],playlistId:list}}));
    addButton('shuffle','Shuffle',()=>dispatchApi({signalAction:{customAction:{action:'TT_APPROVED_SHUFFLE'}}}),true);
   }else if(r.hash.startsWith('#/watch')){
    if(!owner || !(owner instanceof W._yttv.PlayerActions) || ownerCtor!==W._yttv.PlayerActions){
     owner=new W._yttv.PlayerActions();ownerCtor=W._yttv.PlayerActions;
    }
    for(const o of owner.getEngagement()){
     const b=o.button.buttonRenderer;
     addButton(o.type.includes('SHUFFLE')?'toggle':'next',b.text.simpleText,()=>dispatchApi(b.navigationEndpoint),true);
    }
   }
 }
 let ownerCtor=null,lastRenderKey=null;
 api.install();
 addEventListener('hashchange',()=>render());
 window.H={
   route(surface){
     source=surface;owner=null;ownerCtor=null;media.pause();nav('#/entry?fixture='+encodeURIComponent(surface));
     render();
   },
   focus(name){const e=document.getElementById(name);if(!e)return false;e.focus();return document.activeElement===e;},
   rate(v){media.playbackRate=v;return media.playbackRate;},
   split(hold=false){splitOnNext=true;holdOld=hold;return retired.length;},
    release(i){const v=retired[i];if(!v)throw Error('no retired media');v.playbackRate=12;v.play().catch(e=>faults.push('retired.play:'+e.name));},
   defer(){deferNext=true;},
    rebuffer(){media.pause();media.playbackRate=4;media.play().catch(e=>faults.push('rebuffer:'+e.name));return true;},
    attach(){const p=deferred;if(!p)return false;deferred=null;playClip(p);return true;},
    schedulerTick(){render();},
   sample(){
     const s=current();
     return {mode,...s,readyEvents,retiredEnds:events.filter(e=>e.retired),front:document.visibilityState==='visible',focus:document.activeElement.id,
       controls:[...panel.querySelectorAll('button')].map(b=>[b.id,b.textContent]),
       media:{t:media.currentTime,ready:media.readyState,paused:media.paused,duration:media.duration,source:media.currentSrc?new URL(media.currentSrc).searchParams.get('clip'):null},
       lastMedia,lastEnd:events.at(-1)||null,endCount,seekCount,errors:[...faults],
       queue:S.shuffleQueue?{list:S.shuffleQueue.playlistId||null,current:S.shuffleQueue.current,remaining:S.shuffleQueue.ids.slice()}:null,
       lastClick:dispatch.at(-1)||null,lastNative:native.at(-1)||null,nativeCount:native.length,dispatchCount:dispatch.length};
   }
 };
 window.H.route('home');
}
const page=(mode)=>'<!doctype html><meta charset=utf-8><meta http-equiv=Content-Security-Policy content="default-src \'none\'; script-src \'unsafe-inline\' \'unsafe-eval\'; style-src \'unsafe-inline\'; media-src \'self\'"><title>Playlist fixture</title><style>body{font:22px sans-serif;background:#121212;color:white}button{margin:.4em;padding:.5em}button:focus{outline:4px solid gold}video{display:block;width:160px;height:90px}</style><video muted playsinline></video><main id=panel></main><script>('+String(boot)+')('+[mode,sources[mode],playlist,tracks].map(o=>JSON.stringify(o).replaceAll('</','<\\/')).join(',')+');</script>';
const server=http.createServer((req,res)=>{
  const u=new URL(req.url,'http://127.0.0.1');
  if(u.pathname==='/clip.webm'){
   res.writeHead(200,{'Content-Type':'video/webm','Content-Length':video.length,'Cache-Control':'no-store'});res.end(video);
  }else if(u.pathname==='/'&&(u.searchParams.get('mode') in sources)){
   res.writeHead(200,{'Content-Type':'text/html;charset=utf-8','Cache-Control':'no-store'});res.end(page(u.searchParams.get('mode')));
  }else res.writeHead(404).end();
});
let socket, child;
async function connect(){
 const profile=fs.mkdtempSync(path.join(stage,'fresh-browser-profile-'));
 const prefs=['--headless=new','--disable-background-networking','--disable-extensions','--no-first-run','--no-default-browser-check','--disable-sync','--mute-audio','--autoplay-policy=no-user-gesture-required','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'];
 child=cp.spawn(chrome,prefs,{windowsHide:true,stdio:['ignore','ignore','pipe']});
 let why=''; child.stderr.on('data',b=>why+=b.toString()); const f=path.join(profile,'DevToolsActivePort');
 for(let i=0;i<90&&!fs.existsSync(f);i++){
  await sleep(100);if(child.exitCode!==null)throw Error('isolated Chrome exited '+child.exitCode+': '+why.slice(0,950));
 }
 const port=fs.readFileSync(f,'utf8').split(/\r?\n/)[0];assert.match(port,/^\d+$/);
 const tabs=await fetch('http://127.0.0.1:'+port+'/json/list',{signal:AbortSignal.timeout(3000)}).then(r=>r.json());
 const u=new URL(tabs.find(t=>t.type==='page'&&t.url==='about:blank').webSocketDebuggerUrl);
 assert.equal(u.hostname,'127.0.0.1');
 socket=new WebSocket(u.href);
 await new Promise((ok,no)=>{socket.addEventListener('open',ok,{once:true});socket.addEventListener('error',no,{once:true});});
 let i=0;const pending=new Map();
 socket.addEventListener('message',e=>{const o=JSON.parse(e.data),p=pending.get(o.id);if(!p)return;pending.delete(o.id);clearTimeout(p.timer);o.error?p.no(Error(o.error.message)):p.ok(o.result);});
 return (method,params={})=>new Promise((ok,no)=>{const id=++i,timer=setTimeout(()=>{pending.delete(id);no(Error('CDP timeout '+method));},20000);pending.set(id,{ok,no,timer});socket.send(JSON.stringify({id,method,params}));});
}
const rows=[];
(async()=>{
 await new Promise((ok,no)=>server.listen(0,'127.0.0.1',ok).once('error',no));
 const c=await connect(), origin='http://127.0.0.1:'+server.address().port;
 const ev=async expression=>{
  const r=await c('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:false});
  if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||'fixture completion exception');
  return r.result.value;
 };
 const ss=()=>ev('window.H?.sample()||null');
 async function wait(fn,label,timeout=8000) {
  let last=null,until=Date.now()+timeout;
  while(Date.now()<until){last=await ss();if(last?.errors?.length)throw Error(JSON.stringify(last.errors));if(last&&fn(last))return last;await sleep(65);}
  throw Error(label+' : '+JSON.stringify(last));
 }
 async function open(mode){
  await c('Page.bringToFront'); await c('Emulation.setFocusEmulationEnabled',{enabled:true});
  // Request ordinary navigation while the command can still acknowledge from
  // this page; do not block on CDP's page-loader acknowledgement racing unload.
  assert.equal(await ev('setTimeout(()=>location.replace('+JSON.stringify(origin+'/?mode='+mode)+'),75); true'),true);
  await wait(s=>s.mode===mode&&s.hash.startsWith('#/entry'),'ready '+mode);
 }
 async function key(id){
  const start=await ss(), prev=start.dispatchCount;
  assert.equal(await ev('window.H.focus('+JSON.stringify(id)+')'),true,id+' focus');
  const e={windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,key:'Enter',code:'Enter'};
  await c('Input.dispatchKeyEvent',{...e,type:'keyDown',text:'\r',unmodifiedText:'\r'});
  await c('Input.dispatchKeyEvent',{...e,type:'keyUp'});
  const done=await wait(s=>s.dispatchCount>prev,'real keyboard click '+id);
  assert.equal(done.lastClick.key,id);assert.equal(done.lastClick.trusted,true);assert.equal(done.lastClick.byKeyboard,true);
  return done;
 }
 async function route(surface){
  await ev('window.H.route('+JSON.stringify(surface)+')');
  await wait(s=>s.hash.includes(encodeURIComponent(surface)),'entry '+surface);
  await key('result');
  await wait(s=>s.hash==='#/browse?c=VL'+playlist,'browse owner');
 }
 async function moving(filter,label){
  const a=await wait(s=>filter(s)&&!s.media.paused&&s.media.ready>=2&&s.id===s.media.source&&s.front,label);
  const b=await wait(s=>filter(s)&&s.id===a.id&&s.media.source===a.id&&s.front&&s.media.t-a.media.t>=.12,label+' advances');
  return [a,b];
 }
 if(!raceOnly&&!lateOnly&&!toggleGapOnly){
 await open('base');
 await route('search');
 await key('shuffle');
 const neg=await moving(s=>tracks.includes(s.id),'baseline local clip');
 assert.equal(neg[1].list,null,'old baseline should lose known list context');
 assert(!neg[1].controls.some(([n])=>n==='toggle'),'old baseline has no transport toggle');
 rows.push({mode:'baseline',case:'confirmed red on owner loss and missing UI',evidence:neg[1]});
 await open('candidate');
 const surfaces=['home','search','library','subscriptions-channel-playlists','channel-shelf','watch-upnext-playlist','direct-entry'];
 async function natural(next,label,at){
  const before=await ss();
  await ev('window.H.rate(4)');
  const [,n]=await moving(s=>s.list===playlist&&s.id===next&&s.endCount>before.endCount,label);
  assert.equal(n.lastEnd.isTrusted,true);assert.equal(n.lastEnd.route.id,at);
  return n;
 }
 for(const surface of surfaces){
  await route(surface);
  await key('normal');
  const [first,identified]=await moving(s=>s.id===tracks[0]&&s.list===playlist,surface+' normal');
  const fromEnd=await natural(tracks[1],surface+' normal natural end',first.id);
  await key('next');
  const [,manual]=await moving(s=>s.id===tracks[2]&&s.list===playlist,surface+' normal key Next');
  rows.push({mode:'fixture-entry',surface,scenario:'normal_start',list:playlist,first:identified.id,natural:fromEnd.id,next:manual.id,firstDelta:identified.media.t-first.media.t});

  await route(surface);
  await key('shuffle');
  const [,initial]=await moving(s=>s.list===playlist&&s.queue&&s.id===s.queue.current,surface+' shuffle begins');
  assert.notEqual(initial.id,tracks[0]);
  const other=await natural(initial.queue.remaining[0],surface+' shuffle natural end',initial.id);
  const expected=other.queue.remaining[0];
  await key('next');
  const [,after]=await moving(s=>s.list===playlist&&s.id===expected,surface+' shuffled keyboard next');
  rows.push({mode:'fixture-entry',surface,scenario:'shuffled_start',list:playlist,first:initial.id,natural:other.id,next:after.id,endedEvent:other.lastEnd});

  await route(surface);
  await key('normal');
  const [,v1]=await moving(s=>s.list===playlist&&s.id===tracks[0],surface+' toggle precondition');
  await wait(s=>s.controls.some(([n,t])=>n==='toggle'&&t==='Turn shuffle on'),surface+' focusable toggle');
  await key('toggle');
  await wait(s=>s.queue?.current===tracks[0]&&s.controls.some(([n,t])=>n==='toggle'&&t==='Turn shuffle off'),surface+' toggle on');
  const [,v2]=await moving(s=>s.id===v1.id&&s.list===playlist&&s.media.t>=v1.media.t,surface+' preserve playback when toggled on');
  assert.equal(v2.seekCount,v1.seekCount,surface+' enabling shuffle must not seek');
  const ahead=v2.queue.remaining[0];
  await key('next');
  const [,v3]=await moving(s=>s.id===ahead&&s.list===playlist,surface+' take shuffled next');
  const i=tracks.indexOf(v3.id);assert(i>=0&&i+1<tracks.length);
  await key('toggle');
  await wait(s=>s.queue===null&&s.controls.some(([n,t])=>n==='toggle'&&t==='Turn shuffle on'),surface+' toggle off');
  const [,v4]=await moving(s=>s.id===v3.id&&s.list===playlist&&s.media.t>=v3.media.t,surface+' preserve playback when toggled off');
  assert.equal(v4.seekCount,v3.seekCount,surface+' disabling shuffle must not seek');
  await key('next');
  const [,v5]=await moving(s=>s.id===tracks[i+1]&&s.list===playlist,surface+' return to native order');
  rows.push({mode:'fixture-entry',surface,scenario:'toggle_while_playing',list:playlist,beforeOn:v1.media.t,afterOn:v2.media.t,shuffled:v3.id,beforeOff:v3.media.t,afterOff:v4.media.t,seekDeltaOn:v2.seekCount-v1.seekCount,seekDeltaOff:v4.seekCount-v3.seekCount,ordinaryNext:v5.id});
 }
 }else await open('candidate');
 if(!lateOnly&&!toggleGapOnly){
 await route('retired-media-control');
 await key('shuffle');
 const [,v0]=await moving(s=>s.list===playlist&&s.queue,'starting retired-media race');
 const successor=v0.queue.remaining[0], priorEnds=v0.endCount;
 await ev('window.H.split()');
 await key('next');
 const [,v1]=await moving(s=>s.id===successor&&s.list===playlist,'new element legitimately owns current watch');
 // Slow the current finite clip without freezing it; only the retired one should reach a real ending.
 await ev('window.H.rate(.25)');
 const oldEnded=await wait(s=>s.endCount>priorEnds&&s.lastEnd?.retired,'old video actually finishes after new route settles',14000);
 assert.equal(oldEnded.lastEnd.isTrusted,true,'retired native media end must be genuine');
 assert.equal(oldEnded.lastEnd.source,v0.id,'the old media source generated the event, not the new route');
 await sleep(180);
 const proof=await ss();
 assert.equal(proof.id,v1.id,'retired VIDEO genuinely ended but must not skip the new watch');
 assert.equal(proof.media.source,v1.id);
 assert.equal(proof.nativeCount,v1.nativeCount,'no extra native watch or browse dispatch from retired playback');
 rows.push({mode:'candidate',scenario:'retired_video_element',expectedCurrent:successor,observedCurrent:proof.id,retiredEnd:oldEnded.lastEnd});
 await route('older-retired-media-control');
 await key('shuffle');
 const [,a0]=await moving(s=>s.list===playlist&&s.queue,'first of three actual clips');
 const retainedIndex=await ev('window.H.split(true)');
 await key('next');
 const [,a1]=await moving(s=>s.id===a0.queue.remaining[0]&&s.list===playlist,'second of three actual clips');
 const nextRetainedIndex=await ev('window.H.split(true)');
 await key('next');
 const [,a2]=await moving(s=>s.id===a1.queue.remaining[0]&&s.list===playlist,'third owns actual playback');
 await ev('window.H.rate(.25)');
 const earlier=a2.retiredEnds.length;
 await ev('window.H.release('+retainedIndex+')');
 const early=await wait(s=>s.retiredEnds.length>earlier,'the oldest VIDEO genuinely finishes later',14000);
 assert.equal(early.retiredEnds.at(-1).isTrusted,true);
 assert.equal(early.retiredEnds.at(-1).source,a0.id);
 await sleep(180);
 const at=await ss();
 assert.equal(at.id,a2.id,'VIDEO two clips back must not skip the current watch through native autoplay');
 await ev('window.H.release('+nextRetainedIndex+')');
 const second=await wait(s=>s.retiredEnds.length>earlier+1,'second retired VIDEO really finishes later',14000);
 assert.equal(second.retiredEnds.at(-1).source,a1.id);
 assert.equal(second.retiredEnds.at(-1).isTrusted,true);
 assert.equal(second.id,a2.id);
 assert.equal(second.media.source,a2.id);
 assert.equal(second.nativeCount,a2.nativeCount,'neither retired VIDEO dispatched any native action');
 rows.push({mode:'candidate',scenario:'older_retired_video_element',current:a2.id,retiredEnds:second.retiredEnds.slice(earlier)});
 }
 if(!toggleGapOnly&&!raceOnly){
 await route('late-playing-control');
 await key('shuffle');
 const [,preload]=await moving(s=>s.list===playlist&&s.queue,'real old playback prior to next');
 const selected=preload.queue.remaining[0];
 await ev('window.H.defer()');
 await key('next');
 const gap=await wait(s=>s.id===selected&&s.media.source===preload.id,'new watch hash acknowledged with old video still visible');
 await ev('window.H.rebuffer()');
 const pulse=await wait(s=>s.readyEvents.length>gap.readyEvents.length,'actual old media rebuffer playing');
 const latePulse=pulse.readyEvents.at(-1);
 assert.deepEqual(latePulse,{trusted:true,route:selected,source:preload.id,foreground:true});
 const oldFinished=await wait(s=>s.endCount>gap.endCount&&s.lastEnd.source===preload.id,'real old end before new source attaches',14000);
 assert.equal(oldFinished.lastEnd.isTrusted,true);
 await sleep(200);
 const noSkip=await ss();
 assert.equal(noSkip.id,selected,'a trusted late old playing must not relabel the old source and skip the successor');
 assert.equal(noSkip.nativeCount,gap.nativeCount,'no additional native dispatch from the delayed playing/end pair');
 assert.equal(await ev('window.H.attach()'),true);
 const [,resumed]=await moving(s=>s.id===selected&&s.list===playlist,'new source on reused VIDEO legitimately plays');
 const next=await naturalLate(resumed.queue.remaining[0],selected);
 rows.push({mode:'candidate',scenario:'late_old_playing_before_new_source',latePlaying:latePulse,oldEnd:oldFinished.lastEnd,
   selected:resumed.id,next:next.id,newPosition:resumed.media.t});
 }
 if(!lateOnly&&!raceOnly){
 await route('normal-next-toggle-gap');
 await key('normal');
 const [,base]=await moving(s=>s.list===playlist&&s.id===tracks[0]&&!s.queue,'normal mode actually played the predecessor');
 await ev('window.H.defer()');
 await key('next');
 const gap=await wait(s=>s.id===tracks[1]&&s.media.source===base.id&&!s.queue,'native normal Next acknowledges the following watch before attaching its new media');
 await key('toggle');
 const enabled=await wait(s=>s.queue?.current===tracks[1]&&s.media.source===base.id&&s.controls.some(([n,t])=>n==='toggle'&&t==='Turn shuffle off'),'enable shuffle while positively known normal predecessor is still visible');
 assert(enabled.controls.some(([n,t])=>n==='toggle'&&t==='Turn shuffle off'));
 assert.equal(enabled.seekCount,gap.seekCount,'toggle must not seek or replace old playback while waiting');
 await ev('window.H.rebuffer()');
 const pulse=await wait(s=>s.readyEvents.length>gap.readyEvents.length,'actual known old media again reports playing');
 assert.deepEqual(pulse.readyEvents.at(-1),{trusted:true,route:tracks[1],source:base.id,foreground:true});
 const retired=await wait(s=>s.endCount>gap.endCount&&s.lastEnd.source===base.id,'real predecessor reached its ending',14000);
 assert(retired.lastEnd.isTrusted);
 await sleep(200);
 const held=await ss();
 assert.equal(held.id,tracks[1],'enabling after native Next must not consume the unloaded clip');
 assert.equal(held.nativeCount,enabled.nativeCount,'no extra action before the correct source attachment');
 assert.equal(await ev('window.H.attach()'),true);
 const [,newClip]=await moving(s=>s.id===tracks[1]&&s.list===playlist&&s.queue?.current===tracks[1],'actual selected clip starts without a mode reset');
 const successor=await naturalLate(newClip.queue.remaining[0],newClip.id);
 rows.push({mode:'candidate',scenario:'normal_next_toggle_during_attach_gap',oldPlay:pulse.readyEvents.at(-1),oldEnd:retired.lastEnd,
   selected:newClip.id,successor:successor.id,provedStarted:newClip.media.t,seekDelta:enabled.seekCount-gap.seekCount});
 }
 async function naturalLate(id,at){
   const base=await ss();await ev('window.H.rate(4)');
   const [,n]=await moving(s=>s.list===playlist&&s.id===id&&s.endCount>base.endCount,'legitimate reused element completed its actual selected clip');
   assert(n.lastEnd.isTrusted&&n.lastEnd.source===at&&n.lastEnd.retired===false);return n;
 }
 fs.writeFileSync(path.join(stage,'real-media-playlist-receipt.json'),JSON.stringify(rows,null,2)+'\n');
 console.log(JSON.stringify({scope:'local Chromium real input and media; fixture TV renderer/routes, not production Onn',reported:rows.length,rows},null,2));
 await c('Browser.close').catch(()=>{});
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{
 if(socket?.readyState===WebSocket.OPEN)socket.close();
 if(child&&child.exitCode===null)child.kill();
 server.close();
});
