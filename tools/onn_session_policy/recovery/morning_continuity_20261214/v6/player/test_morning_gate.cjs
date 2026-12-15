
const assert = require('node:assert/strict');
const g = require('./clock_candidate');
const savedNow=Date.now;
let now=Date.parse('2026-12-15T15:00:00Z');
Date.now=()=>now;
let n=0;
function eq(a,b){ ++n; assert.equal(a,b); }
const permit='SesameID001', other='OtherVid001';
try{
 eq(g.morningClockBlocksVideo(other,now),false); // Existing installs are unchanged.
 eq(g.enrollInstalledMorningClock('received-cast'),false);
 eq(g.enrollInstalledMorningClock('installed-guard-morning-v1'),true);
 eq(g.morningClockBlocksVideo(other,now-1),true);
 eq(g.morningClockBlocksVideo(other,Date.parse('2026-12-15T08:00:00Z')),true);
 eq(g.morningClockBlocksVideo(other,Date.parse('2026-12-15T07:59:59.999Z')),false);
 eq(g.morningClockBlocksVideo(permit,now),true); // Even no episode and no controller.
 eq(g.morningClockBlocksVideo(other,now),true);
 let payload={schema:1,day:'2026-12-15',sampled_ms:now,expires_ms:now+75000,
              paired_remote_override:false,video_id:permit};
 eq(g.setMorningClockProjection({...payload,caller_source:'cast',paired_remote_override:'true'}),false);
 eq(g.setMorningClockProjection({...payload,expires_ms:Date.parse('2026-12-15T17:30:01Z')}),false);
 eq(g.setMorningClockProjection({...payload,expires_ms:Date.parse('2026-12-15T17:30:00.001Z')}),false);
 eq(g.setMorningClockProjection({...payload,day:'2026-12-14'}),false);
 eq(g.setMorningClockProjection({...payload,sampled_ms:now-5001}),false);
 eq(g.setMorningClockProjection(payload),true);
 eq(g.morningClockBlocksVideo(permit,now),false);
 eq(g.morningClockBlocksVideo(other,now),true);
 eq(g.allowed(other),false); // Not even a timed allow projection alters the ordinary whitelist.
 now+=75_001;
 eq(g.morningClockBlocksVideo(permit,now),true); // Real expire defaults closed on controller loss.
 payload={...payload,sampled_ms:now,expires_ms:now+60_000,paired_remote_override:true,video_id:''};
 eq(g.setMorningClockProjection(payload),true);
 eq(g.morningClockBlocksVideo(other,now),false);
 eq(g.allowed(other),false); // Returning to ordinary rules isn't trusting a Cast.
 eq(g.morningClockBlocksVideo(other,Date.parse('2026-12-15T17:29:59.999Z')),true);
 eq(g.morningClockBlocksVideo(other,Date.parse('2026-12-15T17:30:00Z')),false);
 eq(g.morningClockBlocksVideo(other,Date.parse('2026-07-14T16:29:59.999Z')),true);
 eq(g.morningClockBlocksVideo(other,Date.parse('2026-07-14T16:30:00Z')),false);
 const fs=require('node:fs'),vm=require('node:vm');
 const src=fs.readFileSync(require.resolve('./clock_candidate'),'utf-8');
 const persistent=new Map();
 const localStorage={getItem:(key)=>persistent.get(key),setItem:(key,value)=>persistent.set(key,value)};
 let ctx={module:{exports:{}},Date,performance,Intl,localStorage};
 vm.runInNewContext(src,ctx);
 eq(ctx.module.exports.morningClockBlocksVideo(other,now),false); // Test stage installs passive.
 eq(ctx.module.exports.enrollInstalledMorningClock('installed-guard-morning-v1'),true);
 ctx={module:{exports:{}},Date,performance,Intl,localStorage};
 vm.runInNewContext(src,ctx);
 eq(ctx.module.exports.morningClockBlocksVideo(other,now),true); // renderer replacement, no CDP.
 eq(g.setMorningMaintenanceNotice({schema:1,enrolled:true,sampled_ms:now,maintenance_notice:true}),true);
 eq(g.statusText(),'Testing morning playback. The remote may be temporarily limited.');
 eq(g.allowed(other),false);
 now+=7000;
 eq(g.statusText()==='Testing morning playback. The remote may be temporarily limited.',false);
 console.log('Injected morning player gate assertions passed: '+n);
}finally{ Date.now=savedNow; }
