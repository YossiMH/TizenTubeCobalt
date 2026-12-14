'use strict';
// The user has already searched or opened a playlist on the TV. A phone
// like/save only matters if that same view can actually show the new entries.
const assert = require('node:assert/strict');
const app = require('../x.js'), S = app.state;
const liked='PhoneLike01', member='SavedClip01', denied='NotOnList01';
const list='VLPLpublic', search='#/search?query=blue+bird', playlist='#/browse?c='+list;
const ctx={client:{clientName:'TVHTML5'}}, page=videos=>({contents:videos.map(videoId=>({videoId}))});
const incoming=[], buttons=[], reads=[], events={};
const real={now:Date.now,fetch:global.fetch,later:setTimeout};
let rejectCommand=false,media=[],stamp=Date.now(), blockedRequest, captured, selections=[], revision='before';
function listen(type,fn){(events[type]??=[]).push(fn)}
function send(type){for (const fn of events[type]||[])fn({type});}
function route(hash){location.hash=hash;send('hashchange');}
function reply(data){return new Response(JSON.stringify(data),{headers:{'content-type':'application/json'}});}
const searchBody={query:'blue bird'}, listBody={browseId:list};
const dispatch=body=>fetch(new URL('/youtubei/v1/'+(body.query?'search':'browse'),location).href,
    {method:'POST',body:JSON.stringify({context:ctx,...body})}).then(r=>r.json());
async function transport(url,init={}){
  const body=init.body?JSON.parse(init.body):searchBody,id=body.browseId;
  if(body.query||id===list||id==='VLPLother'||body.continuation){
    if(blockedRequest)await blockedRequest;
    return reply(page([liked,member,denied]));
  }
  reads.push(id);
  const members=xs=>({contents:xs.map(videoId=>({playlistVideoRenderer:{videoId}}))});
  if(id==='VLLL')return reply(members(revision==='after'?[liked]:[]));
  if(id==='FElibrary')return reply({contents:revision==='after'?[{playlistRenderer:{playlistId:'PLsaved'}}]:[]});
  if(id==='VLPLsaved')return reply(members([member]));
  throw Error('unexpected transport request');
}
function native(command){
  buttons.push(command);
  if(rejectCommand)return Promise.reject(Error('native resolver declined'));
  const data=command.searchEndpoint||command.browseEndpoint;
  assert(data,'never dispatch a watch action');
  incoming.push(dispatch(data).then(d=>{selections=d.contents.map(v=>v.videoId);}));
}
function elapse(){stamp+=1500;app.statusTick()}
async function drain(){for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));}
async function reset(){
  revision='before';stamp+=60000;
  await app.refreshRecentAccountLibrary({});
  assert(!app.allowed(liked)&&!app.allowed(member)&&!app.allowed(denied));
  reads.length=buttons.length=incoming.length=0;selections=[];
}
async function visible(hash,body,background){
  await reset();route(hash);
  const first=await dispatch(body);
  assert.deepEqual(first.contents,[]);
  assert.equal(reads.length,0,'first paint must not wait for a second request');
  if(background)await dispatch(background);
  revision='after';elapse();await drain();elapse();await Promise.all(incoming);
  assert.deepEqual(selections,[liked,member],'freshly approved rows missing from the open page');
  assert.deepEqual(buttons,[hash===search?{searchEndpoint:body}:{browseEndpoint:body}]);
  assert(!app.allowed(denied));
  for(let i=0;i<6;i++)elapse();
  assert.equal(buttons.length,1,'no repeated commands');
  assert.equal(reads.filter(x=>x==='VLLL').length,1);
}
async function interrupted(change,body=searchBody){
  await reset();route(search);await dispatch(body);change();
  revision='after';await app.refreshRecentAccountLibrary({});
  elapse();await drain();assert.equal(buttons.length,0,'do not disturb the user');
  document.hidden=false;document.activeElement=null;S.settingsEl=null;media=[];
}
async function main(){
  global.setTimeout=(fn,ms,...args)=>real.later(fn,ms,...args).unref();
  global.fetch=transport;
  global.document={hidden:false,addEventListener:listen,querySelectorAll:s=>s==='video,audio'?media:[],querySelector:()=>null};
  global.location=new URL('https://tv.invalid/tv#/browse?c=home');global.addEventListener=listen;
  global._yttv={one:{instance:{resolveCommand:native}}};
  Object.assign(S,{ready:true,loggedIn:true,lastLoggedIn:true,ctx});
  Date.now=()=>stamp;
  app.install();clearInterval(S.statusWatcher);
  try{
    await visible(search,searchBody);
    await visible(playlist,listBody);
    await visible(playlist,listBody,{continuation:'next'});
    await visible(playlist,listBody,{browseId:'VLPLother'});
    await visible(search,searchBody,{query:'other'});
    await visible(search,searchBody,{query:'blue bird',continuation:'more'});
    await interrupted(()=>send('keydown'));
    await interrupted(()=>send('pointerdown'));
    await interrupted(()=>send('wheel'));
    await interrupted(()=>{document.hidden=true;send('visibilitychange');document.hidden=false;});
    await interrupted(()=>route('#/browse?c=home'));
    await interrupted(()=>{route('#/browse?c=home');route(search)});
    await interrupted(()=>{S.ctx={client:ctx.client}});
    await interrupted(()=>{document.activeElement={tagName:'INPUT'};});
    await interrupted(()=>{document.activeElement={tagName:'BUTTON'};});
    await interrupted(()=>{S.settingsEl={};});
    await interrupted(()=>{media=[{paused:false,ended:false}];});
    await interrupted(()=>{}, {query:'other'});
    await interrupted(()=>{}, {query:'blue bird',params:'filtered'});
    await interrupted(()=>{}, {query:'blue bird',continuation:'page2'});
    await reset();route(search);
    blockedRequest=new Promise(r=>{captured=r});
    const stale=dispatch(searchBody);await drain();send('keydown');captured();
    await stale;blockedRequest=null;
    revision='after';await app.refreshRecentAccountLibrary({});elapse();
    assert.equal(buttons.length,0,'a late response must not re-arm a discarded page');
    await reset();route(search);
    let resume;
    const request={url:location.origin+'/youtubei/v1/search',clone:()=>({text:()=>new Promise(r=>{resume=r})})};
    const response=fetch(request);await drain();send('keydown');
    resume(JSON.stringify(searchBody));await response;
    revision='after';await app.refreshRecentAccountLibrary({});elapse();
    assert.equal(buttons.length,0,'decoding a request body must not resurrect an abandoned view');
    await reset();route(search);await dispatch(searchBody);
    rejectCommand=true;revision='after';await app.refreshRecentAccountLibrary({});elapse();await drain();
    assert.equal(buttons.length,1,'test must exercise async rejection');
    for(let i=0;i<5;i++)elapse();
    assert.equal(buttons.length,1,'failed repaint must not retry');
    console.log('PASS: same-page phone like/save, playlist, unchanged lists and user/activity cancellation');
  }finally{Date.now=real.now;global.fetch=real.fetch;global.setTimeout=real.later;}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
