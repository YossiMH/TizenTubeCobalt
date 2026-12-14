'use strict';
// A regular phone save should show up on an already-open TV playlist, even if
// TV startup is still reading older saved playlists. No real account is used.
const assert = require('node:assert/strict');
const app = require('../x.js'), S = app.state;
const title = 'VLPLpublic';
const member = 'SavedClip01', unrelated = 'NotOnList01';
const context = {client:{clientName:'TVHTML5'}};
const hooks = {}, nativeCommands = [], paints = [], requests = [];
const original = {now:Date.now, fetch:global.fetch, timeout:global.setTimeout};
let now=Date.now(), phoneSaved=false, slow=new Map, open=0, peak=0, settled=false, holdCards=null;

function listen(kind,fn){(hooks[kind]??=[]).push(fn);}
function move(hash){location.hash=hash;for(const fn of hooks.hashchange||[])fn({type:'hashchange'});}
function response(body){return new Response(JSON.stringify(body),{headers:{'content-type':'application/json'}});}
function playlistRows(ids){return {contents:ids.map(videoId=>({playlistVideoRenderer:{videoId}}))};}
function cards(ids){return {contents:ids.map(saved=>({playlistRenderer:{playlistId:saved.slice(2)}}))};}
function gate(){
  let release;
  const hold=new Promise(r=>{release=r;});
  return {hold,release};
}
function browse(body){return fetch(new URL('/youtubei/v1/browse',location).href,
  {method:'POST',body:JSON.stringify({context,...body})}).then(r=>r.json());}
function shown(x){return x.contents.map(row=>row.videoId);}
async function transport(url,init){
  assert.equal(new URL(url).origin,'https://tv.invalid');
  const id=JSON.parse(init.body).browseId;
  if(id===title)return response({contents:[{videoId:member},{videoId:unrelated}]});
  if(id==='VLLL')return response(playlistRows([]));
  if(id!=='FElibrary'&&id!=='VLPLnewlySaved'&&!slow.has(id))throw Error('unexpected account request');
  requests.push(id);
  open++;peak=Math.max(peak,open);
  try{
    if(id==='FElibrary'){
      if(holdCards){
        const late=holdCards;
        holdCards=null;late.started=true;
        await late.hold;
        return response(cards(['VLPLretiredScan']));
      }
      return response(cards([...slow.keys(),...(phoneSaved?['VLPLnewlySaved']:[])]));
    }
    if(id==='VLPLnewlySaved')return response(playlistRows([member]));
    await slow.get(id).hold;
    return response(playlistRows([]));
  }finally{open--;}
}
function native(command){
  nativeCommands.push(command);
  assert.deepEqual(command,{browseEndpoint:{browseId:title}});
  paints.push(browse(command.browseEndpoint).then(shown));
}
async function drain(){for(let i=0;i<14;i++)await new Promise(r=>setImmediate(r));}
function tick(elapsed=1500){now+=elapsed;app.statusTick();}
async function scenario(oldLists){
  // Remove state from the previous case using production refresh paths only.
  phoneSaved=false;slow=new Map;now+=60000;
  await app.refreshRecentAccountLibrary({});
  assert.equal(app.allowed(member),false);
  requests.length=nativeCommands.length=paints.length=peak=0;
  settled=false;
  for(let i=1;i<=oldLists;i++){
    slow.set('VLPLslow'+i,gate());
  }
  move('#/browse?c=home');
  const working=app.refreshRecentAccountLibrary({});
  working.then(()=>{settled=true});
  try{
    await drain();
    assert.equal(open,oldLists,'seed the real saved-list workers with unfinished reads');
    move('#/browse?c='+title);
    const indexReadsBefore=requests.filter(x=>x==='FElibrary').length;
    assert.deepEqual(shown(await browse({browseId:title})),[],'first paint remains fast and closed');
    assert.equal(requests.filter(x=>x==='FElibrary').length,indexReadsBefore);
    phoneSaved=true;
    tick(31000);await drain();
    if(oldLists===3){
      assert.equal(requests.filter(x=>x==='FElibrary').length,indexReadsBefore,'never start a fourth saved-list request');
      slow.get('VLPLslow1').release();
      await drain();
    }
    tick();await drain();
    assert.equal(settled,false,'the old scan must still be running during the new visible result');
    assert.deepEqual(await Promise.all(paints),[[member]],
      'an unrelated unfinished playlist prevented the new saved member from appearing');
    assert.equal(requests.filter(x=>x==='FElibrary').length,indexReadsBefore+1,'one metadata refresh');
    assert.equal(requests.filter(x=>x==='VLPLnewlySaved').length,1,'one new membership read');
    for(let i=0;i<5;i++){tick();await drain();}
    assert.equal(nativeCommands.length,1);
    assert.ok(peak<=3,'no fourth saved-list transport request');
    assert.equal(app.allowed(unrelated),false,'guest/denied content cannot appear');
  }finally{
    for(const job of slow.values())job.release();
    await working;
  }
}

async function retiredCards(refreshing){
  // Exercise the actual account-cache reset by signing out then back in with
  // the same synthetic configuration object. Never touch a real account.
  phoneSaved=false;slow=new Map;now+=61000;
  move('#/browse?c=home');
  await app.refreshRecentAccountLibrary({});
  const late=gate(), pending=refreshing?gate():null;
  if(pending)slow.set('VLPLslow1',pending);else holdCards=late;
  const old=app.refreshRecentAccountLibrary({});
  try{
    if(refreshing){
      await drain();
      assert.equal(open,1,'start an older list before the periodic cards request');
      holdCards=late;tick(31000);
    }
    await drain();
    assert.equal(late.started,true,'set up the exact stale cards request');
    let loggedIn=false;
    global.ytcfg={get:k=>k==='LOGGED_IN'?loggedIn:k==='INNERTUBE_CONTEXT'?context:undefined};
    app.configure();
    assert.equal(S.loggedIn,false);
    loggedIn=true;app.configure();app.configure();
    assert.equal(S.ctx,context,'the login deliberately reuses the identical context');
    // This fixture supplies the completed new boot; the signed-in library read
    // that authorizes the new row still runs through the production path.
    S.ready=true;phoneSaved=true;slow=new Map;
    await app.refreshRecentAccountLibrary({});
    move('#/browse?c='+title);
    assert.deepEqual(shown(await browse({browseId:title})),[member]);
    late.release();await drain();
    assert.deepEqual(shown(await browse({browseId:title})),[member],
      'the retired cards response pruned a row from the current signed-in list');
    assert.equal(S.savedPlaylists.has('VLPLretiredScan'),false,
      'the retired cards response repopulated an unowned list');
  }finally{
    late.release();if(pending)pending.release();
    holdCards=null;await old;delete global.ytcfg;
  }
}

(async()=>{
  global.setTimeout=(fn,ms,...args)=>original.timeout(fn,ms,...args).unref();
  global.fetch=transport;
  global.document={hidden:false,activeElement:null,addEventListener:listen,querySelectorAll:()=>[],querySelector:()=>null};
  global.location=new URL('https://tv.invalid/tv#/browse?c=home');
  global.addEventListener=listen;
  global._yttv={one:{instance:{resolveCommand:native}}};
  Object.assign(S,{ready:true,loggedIn:true,lastLoggedIn:true,ctx:context});
  Date.now=()=>now;
  app.install();clearInterval(S.statusWatcher);
  try{
    await scenario(1);
    await scenario(3);
    await retiredCards(false);
    await retiredCards(true);
    console.log('PASS: same-view saved clips, three logical workers, and retired initial/periodic scans');
  }finally{
    Date.now=original.now;global.fetch=original.fetch;global.setTimeout=original.timeout;
  }
})().catch(e=>{console.error(e);process.exitCode=1});
