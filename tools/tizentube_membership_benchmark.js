'use strict';
// Informational only: compare two players on the same machine. This times
// extraction, not network loading, DOM updates or TV input-to-screen latency.
const A=require(process.argv[2] ? require('path').resolve(process.argv[2]) : '../x.js'), assert =require('assert');
const items=Array.from({length:320},(_,i)=>({tileRenderer:{contentType:'TILE_CONTENT_TYPE_VIDEO',contentId:'id'+i,metadata:{tileMetadataRenderer:{title:{runs:[{text:'example'}]},lines:[{runs:[{text:'duration'}]}]}},onSelectCommand:{watchEndpoint:{videoId:'id'+i}}}}));
const x={contents:{tvBrowseRenderer:{content:{tvSurfaceContentRenderer:{content:{twoColumnRenderer:{rightColumn:{playlistVideoListRenderer:{contents:items}}}}}}}}};
const sample=()=>{const a=performance.now();assert.equal(A.collectPlaylistVideoIds(x,new Set).size,320);return performance.now()-a};
for(let i=0;i<8;i++)sample();const t=Array.from({length:60},sample).sort((a,b)=>a-b);console.log('synthetic membership scan 320 TV cards p50',t[30].toFixed(3),'p95',t[56].toFixed(3),'ms');
