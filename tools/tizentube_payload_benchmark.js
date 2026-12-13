'use strict';
// Exercise the real payload path including allowed-only, ad cleanup, display
// names, playlist control and bounded DeArrow dispatch, entirely offline.
// Does NOT time network, remote input, browser DOM/layout, or device frames.
const {strict:assert}=require('node:assert');
const A=require(process.argv[2] ? require('path').resolve(process.argv[2]) : '../x.js');
const S=A.state;
global.document={querySelectorAll:()=>[]};
global.fetch=S.fetch0=()=>new Promise(()=>{});
global.location={hash:'#/browse?c=VLPLtest'};
S.ready=true;S.loggedIn=true;
const ids=Array.from({length:320},(_,i)=>('A'+String(i).padStart(10,'0')));
const playlist=ids.map((id,i)=>({tileRenderer:{
  contentId:id,contentType:'TILE_CONTENT_TYPE_VIDEO',
  metadata:{tileMetadataRenderer:{title:{runs:[{text:'example '+i}]},lines:[{runs:[{text:'sample'}]}]}},
  channelId:'UCaaaaaaaaaaaaaaaaaaaaaa',title:{simpleText:'owner '+i},
  onSelectCommand:{watchEndpoint:{videoId:id}},
  menu:{items:[{icon:{type:'selector'},text:{runs:[{text:'menu item'}]}}]}
}}));
const json=JSON.stringify({contents:{tvBrowseRenderer:{content:{tvSurfaceContentRenderer:{content:{
  twoColumnRenderer:{leftColumn:{entityMetadataRenderer:{buttons:[]}},rightColumn:{
    playlistVideoListRenderer:{playlistId:'PLtest',contents:playlist}
  }}
}}}}}});
for(let i=0;i<ids.length;i+=2)S.liked.add(ids[i]);
const request={browseId:'VLPLtest'};
const sample=()=>{
  S.dearrowQueue.clear();S.dearrowActive.clear();S.allowedNames.clear();
  const t0=performance.now(),src=JSON.parse(json);
  const tree=A.processApiPayload({pathname:'/youtubei/v1/browse'},src,request);
  const serialized=JSON.stringify(tree);
  const dt=performance.now()-t0;
  const page=tree.contents.tvBrowseRenderer.content.tvSurfaceContentRenderer.content.twoColumnRenderer;
  assert.deepEqual(page.rightColumn.playlistVideoListRenderer.contents.map(t=>t.tileRenderer.contentId),ids.filter((v,i)=>!(i%2)));
  assert.equal(page.leftColumn.entityMetadataRenderer.buttons.filter(b=>b.buttonRenderer?.icon?.iconType==='SHUFFLE').length,1);
  assert.equal(S.allowedNames.size,160);assert(!serialized.includes(ids[1]));
  assert.equal(S.dearrowActive.size,4);assert.equal(S.dearrowQueue.size,76);
  for(const v of [...S.dearrowActive,...S.dearrowQueue])assert(S.liked.has(v));
  return dt;
};
for(let i=0;i<12;i++)sample();
const t=Array.from({length:75},sample).sort((a,b)=>a-b);
console.log('offline 320 TV cards → 160 eligible; parse through serialize p50',t[37].toFixed(3),'p95',t[71].toFixed(3),'ms');
