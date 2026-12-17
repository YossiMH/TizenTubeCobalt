'use strict';
// Evidence-shaped fixtures only. They do not speak to or qualify a device.
const assert=require('node:assert/strict');
const matrix=require('./tizentube_native_playlist_entry_matrix.js');
const clone=x=>JSON.parse(JSON.stringify(x));
const pins={guard:'1'.repeat(64),helper:'2'.repeat(64),revision:'fixture-only'};
const list='PLSyntheticPlaylist',a='fixture0001',b='fixture0002',c='fixture0003';
const approved=['search_playlist_tile','watch_playlist_panel','home_continue_list','genuine_cast_playlist','channel_for_you_play_mix'];
function pair(video,at,sec,src,i,q){
  const occurrence=i===undefined?undefined:{source:'native_playlist_selection',index:i};
  return [0,1].map(j=>({...pins,origin:'native_onn_cobalt',visible:true,visibleVideoCount:1,list,video,wall_ms:at+750*j,occurrence,
    queue:q,media:{paused:false,seeking:false,ended:false,ready:4,position:sec+.75*j,source_hash:src.repeat(64)}}));
}
function caseFor(surface='search_playlist_tile',mode='default'){
  const [page,control]=matrix.origins[surface];
  return {pins, entry:{...pins,surface,page,control,origin:'native_onn_cobalt',visible:true,controlFocused:true,actionObserved:true,wall_ms:100,list,
    start_mode:mode,transport:'paired_phone',playingAsPlaylist:true,shuffleActionObserved:true,selectedIndex:2,selectedVideo:b},
  order:{...pins,origin:'native_onn_cobalt',list,kind:surface==='channel_for_you_play_mix'?'dynamic':'fixed',contiguous:true,hasHead:true,captured_ms:80,
    rows:[{video:a,index:0,allowed:true},{video:c,index:1,allowed:false},{video:b,index:2,allowed:true},{video:a,index:3,allowed:true}]},
  start:mode==='default'?pair(a,200,3,'a',0):pair(b,200,3,'b',2,mode==='shuffle_start'?{list,current:b,remaining:[a]}:null)};
}
function next(o,{repeat=false,natural=false}={}){
  const beforeVideo=repeat?a:o.start[0].video,afterVideo=repeat?a:b;
  const from=repeat?0:o.start[0].occurrence.index,to=repeat?2:2;
  if(repeat) o.order.rows[2].video=a;
  return {...o,before:pair(beforeVideo,50000,48,'a',from),after:pair(afterVideo,52000,1,repeat?'a':'b',to),
    transition:{...pins,origin:'native_onn_cobalt',list,video:beforeVideo,occurrenceIndex:from,wall_ms:51800,
    kind:natural?'natural_end':'manual_next',control:'Next',focused:true,inputObserved:!natural,trusted:natural,directObserved:natural}};
}
const pass=[];
for(const [s,mode,expected] of [[approved[0],'default',0],[approved[1],'explicit',2],[approved[2],'resume',2],[approved[3],'default',0],[approved[4],'default',0],[approved[0],'shuffle_start',2]]){
 const v=matrix.checkEntry(caseFor(s,mode));
 assert.equal(v.actual_index,expected);
 assert.equal(v.surface,s);assert(v.not_proven.includes('natural_end'));pass.push([s,mode]);
}
const basic=caseFor(),ordinary=next(basic),repeated=next(caseFor(),{repeat:true,natural:true});
assert.equal(matrix.checkOrderedNext(ordinary).to,2);pass.push('ordered boundary skips blocked row but retains its real index');
assert.equal(matrix.checkOrderedNext(repeated).result,'natural_end');pass.push('same video at a different witnessed native occurrence with media reset');
const inventory=[
 {...pins,origin:'native_onn_cobalt',visible:true,wall_ms:300,surface:'channel_for_you_play_mix',page:'channel',state:'not_offered_in_view',contextLabel:'one channel without it'},
 {...pins,origin:'native_onn_cobalt',visible:true,wall_ms:301,surface:'channel_for_you_play_mix',page:'channel',control:'play_mix',state:'seen',contextLabel:'one channel with it'},
 {...pins,origin:'native_onn_cobalt',visible:true,wall_ms:302,surface:'channel_for_you_play_mix',page:'channel',state:'not_offered_in_view',contextLabel:'another channel without it'},
 {...pins,origin:'native_onn_cobalt',visible:true,wall_ms:303,surface:'home_quick_play',page:'home',state:'not_reachable_with_existing_account',contextLabel:'tested account Home view'},
];
const summary=matrix.summarizeInventory(inventory);assert.deepEqual(summary.seen,['channel_for_you_play_mix']);
assert.deepEqual(summary.conditional_unseen,['home_quick_play']);assert(summary.unmeasured.includes('library_saved'));assert.equal(summary.physical_coverage_complete,false);pass.push('conditional inventory never invents actual coverage or overrides a positive');
const negatives=[
 ['wrong entry surface',basic,matrix.checkEntry,p=>{p.entry.page='home';}],
 ['synthetic entry',basic,matrix.checkEntry,p=>{p.entry.origin='node_fixture';}],
 ['stale APK',basic,matrix.checkEntry,p=>{p.start[0].guard='3'.repeat(64);}],
 ['missing activation',basic,matrix.checkEntry,p=>{p.entry.actionObserved=false;}],
 ['missing exact playlist',basic,matrix.checkEntry,p=>{delete p.entry.list;delete p.order.list;p.start.forEach(x=>delete x.list);} ],
 ['missing head',basic,matrix.checkEntry,p=>{p.order.hasHead=false;}],
 ['native order gap',basic,matrix.checkEntry,p=>{p.order.rows.splice(1,1);} ],
 ['default picked later duplicate',basic,matrix.checkEntry,p=>{p.start.forEach(x=>{x.occurrence.index=3;});}],
 ['duplicate without occurrence',basic,matrix.checkEntry,p=>{p.start.forEach(x=>delete x.occurrence);} ],
 ['different native occurrence across the two samples',basic,matrix.checkEntry,p=>{p.start[1].occurrence.index=3;} ],
 ['wrong explicit row',caseFor(approved[1],'explicit'),matrix.checkEntry,p=>{p.entry.selectedIndex=0;}],
 ['cast queuing not native playlist',caseFor(approved[3]),matrix.checkEntry,p=>{p.entry.playingAsPlaylist=false;}],
 ['still not playing',basic,matrix.checkEntry,p=>{p.start[1].media.position=p.start[0].media.position;}],
 ['stale active dynamic ordering',next(caseFor(approved[4])),matrix.checkOrderedNext,p=>{p.before.forEach(x=>{x.wall_ms+=180000;});}],
 ['next came before entry',ordinary,matrix.checkOrderedNext,p=>{p.before.forEach(x=>{x.wall_ms-=49800;});}],
 ['wrong actual successor',ordinary,matrix.checkOrderedNext,p=>{p.after=pair(a,52000,1,'d',3);} ],
 ['manual key unrelated to Next',ordinary,matrix.checkOrderedNext,p=>{p.transition.control='Back';}],
 ['manual terminal masqueraded as natural',repeated,matrix.checkOrderedNext,p=>{p.transition.inputObserved=true;} ],
 ['cannot trust duplicate with same occurrence',repeated,matrix.checkOrderedNext,p=>{p.after.forEach(x=>{x.occurrence.index=0;});}],
 ['different new clip still has old source',ordinary,matrix.checkOrderedNext,p=>{p.after.forEach(x=>{x.media.source_hash=p.before[0].media.source_hash;});}],
 ['new occurrence did not reset',repeated,matrix.checkOrderedNext,p=>{p.after.forEach((x,j)=>{x.media.position=49+j*.75;});}],
 ['shuffle active in ordinary evidence',ordinary,matrix.checkOrderedNext,p=>{p.before[1].queue={list,current:a,remaining:[b]};}],
];
for(const [name,n,f,m] of negatives){const p=clone(n);m(p);assert.throws(()=>f(p),undefined,name);}
console.log(JSON.stringify({status:'PASS',coverage:'synthetic evidence contract; no device',positives:pass.length,negatives:negatives.map(x=>x[0]),candidate_entry_routes:Object.keys(matrix.origins).length},null,2));
