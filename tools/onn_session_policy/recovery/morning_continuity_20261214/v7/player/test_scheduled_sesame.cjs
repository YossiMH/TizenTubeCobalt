'use strict';
const a=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const {URL,URLSearchParams}=globalThis;
const base=fs.readFileSync(require.resolve('../player/clock_candidate'),'utf-8');
const candidate=fs.readFileSync(require.resolve('./clock_candidate'),'utf-8');
const V='SesameID001', O='SesameID002', X='UnknownX001', A='AllowedA001', P='PLxKlPmCFYxy9y498dCB1tIddaxZz3OQCA';
const run='6a50bc39-178e-4616-8a58-cc18348b2173';
const t0=Date.parse('2026-12-15T15:00:00Z');
let count=0;
function eq(x,y,msg){a.equal(x,y,msg);count++;}
function test(source){
  let now=t0+80000,id=0;
  const tasks=new Map(), win={performance:{now:()=>now-t0},console:{log(){}},
    setTimeout(f,n){const i=++id;tasks.set(i,{f,at:now+n});return i},
    clearTimeout(i){tasks.delete(i)}};
  function advance(n){now+=n;for(const [i,t] of tasks){if(t.at<=now){tasks.delete(i); t.f()}}}
  const mockDate={now:()=>now};
  const context={window:win,module:{exports:{}},Date:mockDate,URL,URLSearchParams,Intl};
  vm.runInNewContext(source,context); 
  const api=context.module.exports,s=api.state;
  function Media(){
    this.tagName='VIDEO';this.currentSrc='blob:scoped-fixture';this.src=this.currentSrc;
    this.currentTime=0;this.duration=3600;this.ended=false;this.paused=true;this.calls=0;
  }
  Media.prototype.pause=function(){this.paused=true};
  Media.prototype.play=function(){this.paused=false;this.calls++;return Promise.resolve()};
  const m=new Media();
  win.HTMLMediaElement=Media;win.document={hidden:false,querySelectorAll(){return [m]}};
  win.location={prefix:'https://www.youtube.com/tv',hash:'#/watch?v='+V,
    get href(){return this.prefix+this.hash}};
  api.installMediaGuard();
  s.ready=s.loggedIn=true;s.ctx={user:{authenticatedUser:'synthetic'}};
  const identity=JSON.stringify([[],s.ctx.user]);
  s.morningHistoryAccountIdentity=identity;
  s.morningHistoryRequest={run_id:run,started_at_ms:t0,deadline_ms:t0+135000,
    completed:true,completedIdentity:identity};
  s.morningProgress={__youtube_history:{schema:1,source:'youtube_playlist',playlist_id:P,
    captured_at_ms:t0+7000,signed_in:true,complete:true,covered_ids:[V,O],progress:{[V]:0,[O]:68}}};
  s.v2c.set(X,'UCuntrusted');s.v2c.set(V,'UCsesame');s.v2c.set(O,'UCsesame');s.liked.add(A);
  const proof=(override={})=>({schema:1,source:'signed-morning-guard',phase:'starting',run_id:run,
    video_id:V,started_at_ms:t0,deadline_ms:t0+135000,sampled_ms:now,expires_ms:now+11500,...override});
  const route=(v)=>{win.location.hash='#/watch?v='+v};
  const stream=(v)=>({streamingData:{formats:[{itag:2}]},playabilityStatus:{status:'OK'},
    videoDetails:{videoId:v,channelId:'UCsesame'}});
  return {api,s,m,win,advance,proof,route,stream,clock:()=>now};
}
(async function(){
  const old=test(base);
  eq(old.api.allowed(V),false);
  eq(old.api.blockPlayerResponse(old.stream(V)).playabilityStatus.status,'ERROR');
  await a.rejects(old.m.play(),/Only videos/);count++;
  eq(old.m.calls,0);
  const t=test(candidate);
  const {api,m,s,advance,proof,route,stream,clock}=t;
  function set(v){return api.setScheduledSesameLease(v)}
  eq(api.allowed(V),false);
  for(const type of ['remote','physical','unknown','cast','assistant','app-intent'])
    eq(set(proof({source:type})),false,type);
  eq(set(proof({phone_identity:'injected'})),false);
  eq(set(proof({video_id:O})),false,'signed playlist but fails progress');
  eq(set(proof({video_id:X})),false,'not in signed history');
  eq(set(proof({run_id:'11111111-1111-1111-1111-111111111111'})),false);
  eq(set(proof({sampled_ms:clock()-6000})),false);
  eq(set(proof({expires_ms:clock()-1})),false);
  eq(set(proof({phase:'playing'})),false,'no active bootstrap');
  eq(set(proof({deadline_ms:clock()+300001})),false);
  eq(set(proof()),true);
  eq(api.allowed(V),false,'ordinary eligibility remains unchanged');
  eq(api.allowed(A),true);
  eq(api.blockPlayerResponse(stream(V)).playabilityStatus.status,'OK');
  eq(api.blockPlayerResponse(stream(O)).playabilityStatus.status,'ERROR');
  eq(api.filterTree([{videoId:V},{videoId:A}]).length,1,'no Search/playlist mutation');
  let watch=api.processApiPayload(new URL('https://www.youtube.com/youtubei/v1/get_watch'),[stream(V),stream(O)],{videoId:V});
  eq(watch.length,1); eq(watch[0].videoDetails.videoId,V);
  watch=api.processApiPayload(new URL('https://www.youtube.com/youtubei/v1/get_watch'),[stream(V)],{videoId:O});
  eq(watch.length,0,'mismatched get_watch request gets no entitlement');
  route(O);
  eq(api.blockPlayerResponse(stream(V)).playabilityStatus.status,'ERROR');
  eq(api.mediaDecision(O),'closed');
  await a.rejects(m.play(),/Only videos/);count++;
  eq(m.calls,0);
  route(V); await m.play();
  eq(m.paused,false); eq(m.calls,1);
  eq(s.morningTrackedVideo,V,'native media callback registers the exact episode');
  advance(500);
  eq(set(proof({video_id:X})),false);
  eq(set(proof({phase:'playing'})),true); 
  eq(set(proof({sampled_ms:clock()-1})),false);
  advance(50);
  eq(set(proof()),false,'stale phase cannot replay startup');
  eq(set(null),true,'terminal relinquishes the exact grant');
  eq(m.paused,true);
  eq(set(proof({phase:'playing'})),false,'same retired epoch cannot be recreated');
  eq(api.blockPlayerResponse(stream(V)).playabilityStatus.status,'ERROR');
  eq(api.allowed(A),true);
  const expiry=test(candidate);
  eq(expiry.api.setScheduledSesameLease(expiry.proof()),true);
  await expiry.m.play();expiry.advance(11500);
  eq(expiry.m.paused,true,'missing Guard renewal closes on time without script input');
  eq(expiry.api.mediaDecision(V),'closed');
  const account=test(candidate);
  eq(account.api.setScheduledSesameLease(account.proof()),true);
  account.s.ctx={user:{authenticatedUser:'different'}};
  eq(account.api.blockPlayerResponse(account.stream(V)).playabilityStatus.status,'ERROR');
  const bad=test(candidate);
  bad.s.morningProgress.__youtube_history.complete=false;
  eq(bad.api.setScheduledSesameLease(bad.proof()),false);
  console.log('Scheduled Sesame baseline and exact scoped player assertions: '+count+' passed');
})().catch(e=>{console.error(e);process.exitCode=1});
