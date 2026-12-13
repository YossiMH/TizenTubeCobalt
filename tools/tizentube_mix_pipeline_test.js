'use strict';
// Exercise the actual page hooks as a group. Each process has its own globals.
// All clients use a fake transport. No account, live requests, or playback.
const assert = require('node:assert/strict');
const mod = require('../x.js');
const S = mod.state;
const nativeJson = {parse:JSON.parse, stringify:JSON.stringify};
// Unref only the page's scheduled observer probes; they must not keep the
// isolated process alive after all synchronous XHR assertions have run.
const later=global.setTimeout;
global.setTimeout=(fn,ms,...rest)=>later(fn,ms,...rest).unref();
const video='MockPlay001', other='MockBlocked';
const base = 'https://www.youtube.com/youtubei/v1/';
const render = () => ({
  videoDetails:{videoId:video,title:'Allowed'},
  playabilityStatus:{status:'OK'},streamingData:{formats:[{itag:18}]},
  adPlacements:[{adPlacementRenderer:{slot:1}}],playerAds:[1],adSlots:[1]
});
function fixture(path) {
  return new URL(path).pathname.endsWith('/player') ? render() : {
    playlistId:'RDMIX',videoId:video,contents:[
      {playerResponse:render()},
      {tileRenderer:{contentType:'TILE_CONTENT_TYPE_VIDEO',contentId:other}},
      {adSlotRenderer:{}},
      {videoId:video}
    ]};
}
let calls=0;
class Xhr {
  open(method,url){this.href=url}
  setRequestHeader(){}
  send(raw){assert.equal(nativeJson.parse(raw).videoId,video);calls++;this.raw=fixture(this.href)}
  get responseText() {return nativeJson.stringify(this.raw)}
  get response(){return this.responseType==='json'?this.raw:nativeJson.stringify(this.raw)}
}
function body(){
  return JSON.stringify({videoId:video,playlistId:'RDMIX',playbackContext:{
    contentPlaybackContext:{signatureTimestamp:12}
  }});
}
function check(path,x,filtered) {
  const p=path==='player'?x:x.contents[0].playerResponse;
  assert.equal(p.videoDetails.videoId,video);
  assert.equal(p.playabilityStatus.status,'OK');
  assert.deepEqual(p.streamingData.formats,[{itag:18}]);
  for(const key of ['adPlacements','playerAds','adSlots']){
    if(filtered&&key==='playerAds')assert.equal(p[key],false,path+' '+key);
    else assert.equal(p[key].length,filtered?0:1,path+' '+key);
  }
  if(path!=='player'){
    assert.equal(x.playlistId,'RDMIX');
    assert(!nativeJson.stringify(x).includes(other),'nonmember still blocked: '+path);
    assert.equal(x.contents.some(c=>!!c.adSlotRenderer),!filtered);
  }
}
async function run(){
  global.document={hidden:true,querySelectorAll(){return []},querySelector(){return null},addEventListener(){}};
  global.location=new URL('https://www.youtube.com/tv#/browse?c=UCexample');
  global.XMLHttpRequest=Xhr;
  global.fetch=async(url,opt)=>{
    assert(url.startsWith(base),'no other URLs');
    assert.equal(nativeJson.parse(opt.body).videoId,video);
    calls++;return new Response(nativeJson.stringify(fixture(url)),{headers:{'content-type':'application/json'}});
  };
  Object.assign(S,{ready:true,loggedIn:true,lastLoggedIn:true});
  S.liked.add(video);
  mod.install();
  const x = new XMLHttpRequest();
  try {
    for (const on of [true,false,true]) {
      mod.setFeature('adblock',on?'on':'off');
      const data=nativeJson.parse(body()).playbackContext.contentPlaybackContext;
      assert.equal(data.isInlinePlaybackNoAd,on?true:undefined);
      for(const path of ['player','next','queue','get_mobile_playback','get_watch']){
        const u=base+path+(path==='get_watch'?'?x=1':'');
        const response=await fetch(u,{method:'POST',body:body()});
        assert.equal(response.status,200);
        check(path,nativeJson.parse(await response.text()),on);
        for(const mode of ['json','text']){
          x.open('POST',u);x.responseType=mode;x.send(body());
          if(mode==='json')check(path,x.response,on);
          else { check(path,nativeJson.parse(x.responseText),on);check(path,nativeJson.parse(x.response),on); }
        }
      }
    }
    assert.equal(calls,45);
    assert(!mod.allowed(other));
    const untouched=await fetch(base+'get_watcher_preferences',{method:'POST',body:body()});
    assert.deepEqual(nativeJson.parse(await untouched.text()),fixture(base+'get_watcher_preferences'));
    console.log('Play Mix: 45 synthetic fetch/XHR transactions passed');
  } finally {
    clearInterval(S.statusWatcher);
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
