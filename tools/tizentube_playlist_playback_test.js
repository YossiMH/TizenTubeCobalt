'use strict';
// Playlist behavior contract through the TV command dispatcher.
// Fixtures use public-shape synthetic IDs and never contact a device/account.
// Actual Android playback receipts belong to the separate live integration suite.
const assert = require('node:assert/strict');
const path = require('node:path');
const source = process.argv[2] ? path.resolve(process.argv[2]) : require.resolve('../x.js');
const mod = require(source);
const list = 'PLSynthetic_01';
const otherList = 'PLSynthetic_02';
const ids = ['fixture0001','fixture0002','fixture0003','fixture0004'];
const blocked = 'blocked0001';
const context = {client:{clientName:'TVHTML5'}};
const names = ['header-identity','in-player-toggle','scope-safety','native-next','native-next-boundaries','native-player-control','mounted-cobalt-native-player-control','direct-video-media-events','terminal-timeupdate-before-autonav','terminal-duplicate-after-queue-exhaustion','retired-media-ended','older-retired-media-ended','retired-media-late-playing','toggle-after-native-next-before-media','enable-on-playing-video'];
if (!process.argv[3]) {
  const spawn = require('node:child_process').spawnSync;
  for (const name of names) {
    const result = spawn(process.execPath, [__filename, source, name], {stdio:'inherit'});
    if (result.status !== 0) process.exit(result.status || 1);
  }
  process.exit(0);
}
const handlers = new Map();
const commands = [];
let holdWatchRoute=false, primaryMedia=null,mountedActions=[]; const winHandlers=new Map();
const oldTimers = [global.setTimeout,global.setInterval];
global.setTimeout=(...args)=>oldTimers[0](...args).unref();
global.setInterval=(...args)=>oldTimers[1](...args).unref();
const dispatcher = {
  resolveCommand(cmd) {
    commands.push(cmd);
    const e=cmd.watchEndpoint;
    if(e?.videoId&&!holdWatchRoute) setRoute(e.videoId,e.playlistId||'');
    return true;
  },
};
globalThis.location = new URL('https://www.youtube.com/tv#/browse?c=VL'+list);
globalThis._yttv={one:{instance:dispatcher}};
globalThis.document={
  hidden:false,readyState:'complete',body:null,documentElement:null,
  querySelectorAll(sel){return sel==='video'&&primaryMedia?[primaryMedia]:sel==='ytlr-player-actions-container'?mountedActions:[]},querySelector(){return null},
  addEventListener(name,fn){handlers.set(name,[...(handlers.get(name)||[]),fn])},
};
globalThis.addEventListener=(name,fn)=>winHandlers.set(name,[...(winHandlers.get(name)||[]),fn]);
globalThis.fetch=async()=>{throw new Error('fixture must not issue network traffic');};
const S = mod.state;
Object.assign(S,{ready:true,loggedIn:true,lastLoggedIn:true,ctx:context});
for(const id of ids) S.liked.add(id);
S.shuffleControls.add('VL'+list);
S.completePlaylists.add('VL'+list);
S.playlistMembers.set('VL'+list,new Set([ids[0],blocked,...ids.slice(1)]));
function setRoute(id,p){location.hash='#/watch?v='+id+(p?'&list='+p:'');}
function emit(name,event){for(const f of handlers.get(name)||[])f(event);}
function readyMedia(id,notify=true){
  const listeners=new Map();
  const v={tagName:'VIDEO',isConnected:true,readyState:4,paused:false,ended:false,currentSrc:'https://media.invalid/'+id,
    getBoundingClientRect(){return {width:960,height:540}},
    addEventListener(name,fn){listeners.set(name,[...(listeners.get(name)||[]),fn]);},
    report(name,e){for(const f of listeners.get(name)||[])f(e);}
  };
  primaryMedia=v;if(notify)emit('playing',{target:v,isTrusted:true,timeStamp:100});return v;
}
function ended(media){media.ended=true;const r={target:media,isTrusted:true,stopImmediatePropagation(){this.stopped=true;}};emit('ended',r);return r;}
function current(){return commands.at(-1)?.watchEndpoint;}
function nativeControl(action){return dispatcher.resolveCommand({signalAction:{customAction:{action}}});}
const nativeNext=()=>dispatcher.resolveCommand({signalAction:{signal:'PLAYER_PLAY_NEXT'}});
function hashSettled(){for(const f of winHandlers.get('hashchange')||[]) f();}
async function begin() {
  location.hash='#/browse?c=VL'+list;
  Math.random=()=>0;
  assert.equal(await mod.startPlaylistShuffle('VL'+list),true);
  assert(ids.includes(current().videoId),'launch must pick an allowed current-playlist member');
}
const tests={
  'header-identity':async()=>{
    await begin();
    assert.equal(current().playlistId,list,'a shuffled start must use the selected native playlist ID, not a bare video');
    assert.equal(current().index,undefined,'never guess the native list index from filtered order');
    const prev=current().videoId;
    ended(readyMedia(prev));
    assert.notEqual(current().videoId,prev,'natural end advances to another allowed member');
    assert.equal(current().playlistId,list,'natural end keeps native playlist context');
  },
  'in-player-toggle':async()=>{
    setRoute(ids[1],list);
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    await new Promise(setImmediate);
    assert(S.shuffleQueue&&S.shuffleQueue.current===ids[1],'must enable from the current member without replay');
    assert.equal(commands.filter(c=>c.watchEndpoint).length,0,'enable must not navigate or switch the clip');
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    await new Promise(setImmediate);
    assert(!S.shuffleQueue,'disable hands normal ordering back');
    assert.equal(commands.filter(c=>c.watchEndpoint).length,0,'disable must not navigate or switch the clip');
    assert.equal(location.hash,'#/watch?v='+ids[1]+'&list='+list);
  },
  'scope-safety':async()=>{
    setRoute(blocked,list);
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    await new Promise(setImmediate);
    assert(!S.shuffleQueue);
    setRoute(ids[1],list);
    S.morningStartupLease={deadline_ms:Date.now()+30000,deadline_elapsed:performance.now()+30000};
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    await new Promise(setImmediate);
    assert(!S.shuffleQueue,'morning startup must win');
    S.morningStartupLease=null;
    S.schoolBannerLease={deadline_ms:Date.now()+30000,deadline_elapsed:performance.now()+30000,active:true};
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    await new Promise(setImmediate);
    assert(!S.shuffleQueue,'school reminder must win');
    S.schoolBannerLease=null;
    setRoute(ids[1],list);
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    setRoute(ids[2],otherList);
    await new Promise(setImmediate);
    assert(!S.shuffleQueue,'late readiness cannot cross a route/list change');
    setRoute(ids[1],list);
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    await new Promise(setImmediate);
    assert(!S.shuffleQueue,'second request cancels an in-flight opt-in');
    assert.equal(commands.filter(c=>c.watchEndpoint).length,0);
  },
  'native-next':async()=>{
    await begin();
    const prev=current().videoId;
    const beforeMedia=readyMedia(prev);
    holdWatchRoute=true;
    const before=commands.length;
    nativeNext();
    assert(ids.includes(current().videoId)&&current().videoId!==prev);
    assert.equal(current().playlistId,list);
    const chosen=current().videoId;
    nativeNext();
    ended(beforeMedia);
    assert.equal(commands.length,before+1,'one dispatch while the old video is still visible');
    holdWatchRoute=false;
    setRoute(chosen,list);
    hashSettled();
    nativeNext();
    assert(ids.includes(current().videoId)&&current().videoId!==chosen&&current().videoId!==prev);
  },
  'native-next-boundaries':async()=>{
    setRoute(ids[1],list);
    const nextSignal={signalAction:{signal:'PLAYER_PLAY_NEXT'}};
    nativeNext();
    assert.deepEqual(commands.at(-1),nextSignal,'normal mode uses native Next');
    await begin();
    const arbitrary={watchEndpoint:{videoId:ids[0],playlistId:list}};
    dispatcher.resolveCommand(arbitrary);
    assert.deepEqual(commands.at(-1),arbitrary,'an explicit tile remains a tile, even within the playlist');
    hashSettled();
    await begin();
    const seen=new Set([current().videoId]);
    for(let i=1;i<ids.length;i++){
      nativeNext();
      assert(ids.includes(current().videoId)&&!seen.has(current().videoId),'no disallowed or repeated member');
      seen.add(current().videoId);
    }
    nativeNext();
    assert.deepEqual(commands.at(-1),{browseEndpoint:{browseId:'VL'+list}},'queue exhaustion returns to the actual list');
    assert.equal(S.shuffleQueue,null);
    await begin();
    S.schoolBannerLease={deadline_ms:Date.now()+30000,deadline_elapsed:performance.now()+30000,active:true};
    nativeNext();
    assert.deepEqual(commands.at(-1),nextSignal,'school-mode native handling stays outside shuffle control');
  },
  'native-player-control':async()=>{
    function PlayerActions() {
      this.props={data:{engagementActions:[{type:'TRANSPORT_CONTROLS_BUTTON_TYPE_FEATURED_ACTION',native:true}]}};
      this.getEngagement=function(){return this.props.data.engagementActions;};
    }
    function AmbiguousActions() {
      this.props={data:{engagementActions:[{type:'TRANSPORT_CONTROLS_BUTTON_TYPE_FEATURED_ACTION'}]}};
      this.foo=function(){return this.props.data.engagementActions;};
    }
    const widget=()=>new globalThis._yttv.playerActions();
    globalThis._yttv.playerActions=PlayerActions;
    globalThis._yttv.ambiguous=AmbiguousActions;
    setRoute(ids[1],list);
    hashSettled();
    assert.equal(globalThis._yttv.playerActions,PlayerActions,'an ambiguous global renderer must stay untouched');
    delete globalThis._yttv.ambiguous;
    globalThis._yttv={...globalThis._yttv};
    hashSettled();
    assert.notEqual(globalThis._yttv.playerActions,PlayerActions,'exercise the actual constructor discovery');
    const v=widget();
    assert(v instanceof PlayerActions);
    const controls=v.getEngagement();
    assert.equal(controls.length,2);
    assert.deepEqual(controls[0],{type:'TRANSPORT_CONTROLS_BUTTON_TYPE_FEATURED_ACTION',native:true});
    assert.equal(v.props.data.engagementActions.length,1,'never mutate native controls');
    assert.equal(controls[1].button.buttonRenderer.accessibilityData.accessibilityData.label,'Turn shuffle on');
    dispatcher.resolveCommand(controls[1].button.buttonRenderer.navigationEndpoint);
    await new Promise(setImmediate);
    assert.equal(v.getEngagement()[1].button.buttonRenderer.text.simpleText,'Turn shuffle off');
    dispatcher.resolveCommand(v.getEngagement()[1].button.buttonRenderer.navigationEndpoint);
    await new Promise(setImmediate);
    assert.equal(v.getEngagement()[1].button.buttonRenderer.text.simpleText,'Turn shuffle on');
    setRoute(ids[1],'');
    assert.equal(v.getEngagement().length,1,'never expose a playlist toggle for a standalone video');
    setRoute(ids[1],list);
    S.schoolBannerLease={deadline_ms:Date.now()+30000,deadline_elapsed:performance.now()+30000,active:true};
    assert.equal(v.getEngagement().length,1,'the school reminder must take priority');
  },
  'mounted-cobalt-native-player-control':async()=>{
    function liveShape(){
      const b=(rows,offline)=>offline?[]:rows.slice();
      return new class {
        constructor(){
          this.props={data:{skipNextButton:{text:{simpleText:'Next'},command:{signalAction:{signal:'PLAYER_PLAY_NEXT'}}},
            engagementActions:[{type:'TRANSPORT_CONTROLS_BUTTON_TYPE_COMMENTS',button:{buttonRenderer:{}}},
              {type:'TRANSPORT_CONTROLS_BUTTON_TYPE_ADD_TO_PLAYLIST',button:{buttonRenderer:{}}}]}};
          this.ea=()=>b(this.props.data.engagementActions,!!this.props.liveStreamOfflineSlateRenderer);
          this.za=class { constructor(props){this.props=props} read(){return this.props.data.engagementActions} };
        }
      };
    }
    const actual=liveShape();
    mountedActions=[{isConnected:true,__instance:actual},{isConnected:true,__instance:liveShape()}];
    setRoute(ids[1],list);readyMedia(ids[1]);hashSettled();
    assert.equal(actual.ea().length,2,'never wire two ambiguous competing player instances');
    mountedActions.pop();hashSettled();
    const native=actual.ea();assert.equal(native.length,3,'actual mounted instance gets the Shuffle button without an exported constructor');
    assert.equal(actual.props.data.engagementActions.length,2,'do not mutate the original native action data');
    const command=native[2].button.buttonRenderer.command;
    assert.deepEqual(command,{signalAction:{customAction:{action:'TT_APPROVED_SHUFFLE_TOGGLE'}}});
    assert.equal(native[2].button.buttonRenderer.navigationEndpoint,undefined,'use deployed TV button command shape');
    assert.equal(native[2].button.buttonRenderer.text.simpleText,'Turn shuffle on');
    dispatcher.resolveCommand(command);await new Promise(setImmediate);
    assert.equal(S.shuffleQueue?.current,ids[1]);
    assert.equal(actual.ea()[2].button.buttonRenderer.text.simpleText,'Turn shuffle off');
    dispatcher.resolveCommand(command);await new Promise(setImmediate);
    assert.equal(S.shuffleQueue,null);
    assert.equal(actual.ea()[2].button.buttonRenderer.text.simpleText,'Turn shuffle on');
    assert.equal(commands.filter(c=>c.watchEndpoint).length,0,'toggle does not reset current playback');
    S.schoolBannerLease={deadline_ms:Date.now()+30000,deadline_elapsed:performance.now()+30000,active:true};
    assert.equal(actual.ea().length,2,'school-mode bypasses Shuffle presentation');
  },
  'direct-video-media-events':async()=>{
    await begin();
    const currentId=current().videoId;
    const v=readyMedia(currentId,false);
    hashSettled();  // Selected video is mounted and undergoes the existing view hook.
    v.report('playing',{target:v,timeStamp:100,isTrusted:true});
    assert.equal(S.shuffleQueue.activeMedia?.id,currentId,'native trusted playing directly on actual element is enough');
    const count=commands.length;
    v.ended=true;
    const synthetic={target:v,timeStamp:101,isTrusted:false,stopImmediatePropagation(){throw Error('synthetic direct media event intercepted')}};
    v.report('ended',synthetic);
    assert.equal(commands.length,count,'synthetic directly delivered ended must not advance');
    const finished={target:v,timeStamp:160,isTrusted:true,stopImmediatePropagation(){this.stopped=true}};
    v.report('ended',finished);
    assert.equal(commands.length,count+1,'native direct ended without document callback advances once');
    assert.equal(finished.stopped,true);
    emit('ended',finished);
    assert.equal(commands.length,count+1,'same outward event reaching document cannot advance twice');
  },
  'terminal-timeupdate-before-autonav':async()=>{
    await begin();
    const currentId=current().videoId,v=readyMedia(currentId);
    hashSettled();
    const count=commands.length;
    v.duration=60;v.currentTime=59.99;v.seeking=false;
    function time(trusted=true){const e={target:v,timeStamp:140,isTrusted:trusted,stopImmediatePropagation(){this.stopped=true}};v.report('timeupdate',e);return e;}
    assert(!time().stopped);assert.equal(commands.length,count,'near end is not any proof of a finish');
    v.currentTime=60;v.ended=true;v.seeking=true;
    assert(!time().stopped);assert.equal(commands.length,count,'active seek is not finish');
    v.seeking=false;
    assert(!time(false).stopped);assert.equal(commands.length,count,'untrusted update cannot move owned queue');
    const completion=time();
    assert.equal(commands.length,count+1,'trusted terminal media state takes the actual shuffle successor before native fallback');
    assert(completion.stopped);
    v.report('ended',{target:v,timeStamp:150,isTrusted:true,stopImmediatePropagation(){}});
    assert.equal(commands.length,count+1,'the following normal ended event cannot duplicate completion');
  },
  'terminal-duplicate-after-queue-exhaustion':async()=>{
    async function exhaust(){
      await begin();
      for(let i=1;i<ids.length;i++)nativeNext();
      const clip=current().videoId,v=readyMedia(clip);
      hashSettled();
      v.duration=61;v.currentTime=61;v.ended=true;v.seeking=false;
      const count=commands.length;
      const e={target:v,timeStamp:180,isTrusted:true,stopImmediatePropagation(){this.stopped=true}};
      v.report('timeupdate',e);
      assert(e.stopped&&S.shuffleQueue===null);
      assert.deepEqual(commands.at(-1),{browseEndpoint:{browseId:'VL'+list}});
      assert.equal(commands.length,count+1);
      location.hash='#/browse?c=VL'+list;hashSettled();
      return {v,clip,count:commands.length};
    }
    const endEvent=v=>({target:v,timeStamp:200,isTrusted:true,stopImmediatePropagation(){this.stopped=true}});
    const x=await exhaust();
    x.v.seeking=true;
    x.v.report('seeking',{target:x.v,type:'seeking',isTrusted:false});
    x.v.seeking=false;
    const late=endEvent(x.v);x.v.report('ended',late);
    assert(late.stopped,'already consumed last clip must not hand off on a late real ended');
    emit('ended',late);
    assert.equal(commands.length,x.count,'all late deliveries leave playlist browse unchanged');
    const different=await exhaust();
    const replacement=ids.find(id=>id!==different.clip);
    setRoute(replacement,list);hashSettled();
    different.v.currentSrc='https://media.invalid/'+replacement;
    const next=endEvent(different.v); different.v.report('ended',next);
    assert(!next.stopped,'a genuinely different source on the same element still belongs to native stock');
    const restart=await exhaust();
    setRoute(restart.clip,list);hashSettled();
    restart.v.ended=false; restart.v.currentTime=3; restart.v.seeking=true;
    restart.v.report('seeking',{target:restart.v,type:'seeking',isTrusted:true});
    restart.v.seeking=false;restart.v.ended=true;restart.v.currentTime=61;
    const restartEnd=endEvent(restart.v); restart.v.report('ended',restartEnd);
    assert(!restartEnd.stopped,'same source with a genuine seek/restart is a new stock playback generation');
    assert.equal(commands.length,restart.count);
    const replay=await exhaust();
    setRoute(replay.clip,list);hashSettled();
    replay.v.ended=false;replay.v.currentTime=0.26;
    replay.v.report('playing',{target:replay.v,type:'playing',isTrusted:true,timeStamp:220});
    replay.v.ended=true;replay.v.currentTime=61;
    const replayEnd=endEvent(replay.v);replay.v.report('ended',replayEnd);
    assert(!replayEnd.stopped,'trusted same-source playback from the beginning is not the prior completion');
    assert.equal(commands.length,replay.count);
    await begin();
    for(let i=1;i<ids.length;i++)nativeNext();
    const manual=readyMedia(current().videoId);
    hashSettled();
    nativeNext();
    assert.deepEqual(commands.at(-1),{browseEndpoint:{browseId:'VL'+list}});
    location.hash='#/browse?c=VL'+list;hashSettled();
    manual.duration=61;manual.currentTime=12;
    manual.report('playing',{target:manual,type:'playing',isTrusted:true,timeStamp:200});
    manual.ended=true;manual.currentTime=61;
    const manualLate=endEvent(manual);manual.report('ended',manualLate);
    assert(manualLate.stopped,'the final clip was explicitly left via native Next, so its delayed ending must not autoplay');
  },
  'retired-media-ended':async()=>{
    await begin();
    const previous=readyMedia(current().videoId);
    nativeNext();
    hashSettled();
    const active=readyMedia(current().videoId);
    const after=commands.length;
    ended(previous);
    assert.equal(commands.length,after,'after the new route and actual media settle, old VIDEO ended still must not advance');
    active.ended=true;
    emit('ended',{target:active,isTrusted:false,timeStamp:120,stopImmediatePropagation(){}});
    emit('ended',{target:active,isTrusted:true,timeStamp:98,stopImmediatePropagation(){}});
    assert.equal(commands.length,after,'synthetic end does not issue a playlist command');
    const result=ended(active);
    assert.equal(commands.length,after+1,'the genuine current VIDEO ended still performs one next');
    assert(result.stopped,'the owned current event must not also invoke native autoplay');
  },
  'older-retired-media-ended':async()=>{
    await begin();
    const oldest=readyMedia(current().videoId);
    nativeNext();hashSettled();
    const previous=readyMedia(current().videoId);
    nativeNext();hashSettled();
    const playing=readyMedia(current().videoId);
    const after=commands.length;
    assert(ended(oldest).stopped,'after two rapid Next actions, the oldest element must not invoke native autoplay');
    assert(ended(previous).stopped,'the immediately prior element must also be absorbed');
    assert.equal(commands.length,after,'neither retired element issues its own watch command');
    assert(ended(playing).stopped,'the currently owned real ending still advances');
    assert.equal(commands.length,after+1);
  },
  'retired-media-late-playing':async()=>{
    await begin();
    const old=readyMedia(current().videoId);
    nativeNext();hashSettled();
    const following=current().videoId, before=commands.length;
    // Hash now acknowledges the planned watch; old video may still rebuffer/emit `playing`.
    emit('playing',{target:old,isTrusted:true,timeStamp:110});
    assert.equal(S.shuffleQueue.activeMedia,null,'late trusted old-source playing cannot own the route that merely acknowledged');
    assert(ended(old).stopped,'the old source must not progress or enter native autoplay');
    assert.equal(commands.length,before);
    old.currentSrc='https://media.invalid/'+following;
    old.ended=false;
    emit('playing',{target:old,isTrusted:true,timeStamp:120});
    assert.equal(S.shuffleQueue.activeMedia.id,following,'reused element can prove the new source');
    assert(ended(old).stopped);
    assert.equal(commands.length,before+1,'new owned source must not lose its actual successor');
  },
  'toggle-after-native-next-before-media':async()=>{
    setRoute(ids[0],list);
    const old=readyMedia(ids[0]);
    nativeNext();                           // This still belongs to native normal playback.
    assert.equal(commands.at(-1).signalAction.signal,'PLAYER_PLAY_NEXT');
    setRoute(ids[1],list);hashSettled();      // Native hash commits before replacement media.
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    await new Promise(setImmediate);
    assert(S.shuffleQueue&&S.shuffleQueue.current===ids[1],'toggle still enables shuffle for the requested playlist');
    assert(!S.shuffleQueue.activeMedia,'old normal-mode media is not the new clip before its source attaches');
    emit('playing',{target:old,isTrusted:true,timeStamp:110});
    assert(!S.shuffleQueue.activeMedia,'known old normal-mode media cannot acquire the new clip through late playing');
    const before=commands.length;
    assert(ended(old).stopped,'known old normal-mode source is quarantined in the new shuffled queue');
    assert.equal(commands.length,before);
    old.currentSrc='https://media.invalid/'+ids[1];
    old.ended=false;
    emit('playing',{target:old,isTrusted:true,timeStamp:120});
    assert.equal(S.shuffleQueue.activeMedia.id,ids[1]);
    assert(ended(old).stopped);
    assert.equal(commands.length,before+1);
  },
  'enable-on-playing-video':async()=>{
    setRoute(ids[1],list);
    const v=readyMedia(ids[1]); // Established playback: no subsequent playing event.
    nativeControl('TT_APPROVED_SHUFFLE_TOGGLE');
    await new Promise(setImmediate);
    const next=S.shuffleQueue?.ids[0];
    assert(next&&next!==ids[1]);
    assert.equal(commands.filter(c=>c.watchEndpoint).length,0);
    ended(v);
    assert.equal(current().videoId,next,'an already playing video can end naturally after toggle on');
  },
};
async function main() {
  const t=process.argv[3] || 'header-identity';
  assert(names.includes(t));
  mod.install();
  await tests[t]();
  console.log(t+': passed');
}
main().catch(e=>{console.error(e);process.exitCode=1;});
