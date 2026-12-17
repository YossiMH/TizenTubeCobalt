'use strict';
// Extra evidence gate for actual Onn entry paths and ordered playback. No
// TV actions. Use alongside the base playback/shuffle receipt validator.
const VID=/^[\w-]{11}$/, LIST=/^[\w-]{2,100}$/, HEX=/^[0-9a-f]{64}$/;
const origins=Object.freeze({
  home_playlist_shelf:['home','playlist_card'],home_quick_play:['home','quick_play'],
  home_continue_list:['home','resume'],home_topic_or_music_mix:['home','play_mix'],
  search_playlist_tile:['search','playlist_card'],search_result_quick_play:['search','quick_play'],
  search_from_watch:['watch_search','playlist_card'],search_voice_or_filter:['filtered_search','playlist_card'],
  library_owned:['library_owned','playlist_card'],library_saved:['library_saved','playlist_card'],
  library_liked:['library_special','liked_videos'],library_watch_later:['library_special','watch_later'],
  subscription_feed_playlist:['subscriptions','playlist_card'],
  subscription_channel_playlists:['subscribed_channel','playlists_tab'],
  channel_featured_shelf:['channel','featured_card'],channel_all_playlists:['channel','playlists_tab'],
  channel_for_you_play_mix:['channel','play_mix'],
  watch_playlist_panel:['watch_panel','select_row'],watch_recommendation:['watch','playlist_card'],
  video_endscreen_playlist:['watch_end','playlist_card'],explicit_deep_link:['external_link','open_link'],
  genuine_cast_playlist:['paired_cast','cast_list'],dynamic_mix:['mix_page','play_mix'],
});
function check(ok,why){if(!ok)throw Error(why)}
function cleanPins(x){return x&&HEX.test(x.guard)&&HEX.test(x.helper)&&typeof x.revision==='string'&&x.revision.length>4;}
function pinsMatch(a,b){return cleanPins(a)&&cleanPins(b)&&['guard','helper','revision'].every(k=>a[k]===b[k]);}
function integer(n){return Number.isSafeInteger(n)&&n>=0;}
function mediaPair(pair,pin,list){
  check(Array.isArray(pair)&&pair.length===2,'two playback observations required');
  const [a,b]=pair;
  for(const row of pair){
    check(row.origin==='native_onn_cobalt'&&row.visible===true&&row.visibleVideoCount===1&&pinsMatch(row,pin)&&row.list===list&&typeof row.video==='string'&&VID.test(row.video),'wrong visible device, APK or playlist');
    const m=row.media||{};
    check(m.paused===false&&m.ended===false&&m.seeking===false&&m.ready>=2&&HEX.test(m.source_hash)&&Number.isFinite(m.position)&&m.position>=0,'not active playback');
  }
  const dt=b.wall_ms-a.wall_ms,dp=b.media.position-a.media.position;
  check(a.video===b.video&&a.media.source_hash===b.media.source_hash&&dt>=500&&dt<=12000&&dp>=.25&&dp<=2.1*dt/1000+.45,'elapsed media does not corroborate this occurrence');
  const s=a.occurrence,t=b.occurrence;
  if(s||t)check(s&&t&&s.source==='native_playlist_selection'&&t.source===s.source&&integer(s.index)&&s.index===t.index,'missing or changing native occurrence');
  return b;
}
function findIndex(sample,rows){
  const same=rows.filter(e=>e.video===sample.video&&e.allowed===true);
  check(same.length>0,'playing item is not observed eligible');
  if(sample.occurrence){const a=same.find(x=>x.index===sample.occurrence.index);check(a,'native occurrence is not present in the checked order');return a.index;}
  check(same.length===1,'duplicate video without exact native selected occurrence');
  return same[0].index;
}
function scope(o){
  const {entry,order,pins}=o,shape=origins[entry?.surface];
  check(shape&&entry.origin==='native_onn_cobalt'&&entry.visible===true&&pinsMatch(entry,pins),'entry control only documented or simulated');
  check(entry.page===shape[0]&&entry.control===shape[1]&&entry.controlFocused===true&&entry.actionObserved===true,'wrong source view or native activation');
  const list=entry.list;
  check(typeof list==='string'&&LIST.test(list)&&Number.isFinite(entry.wall_ms)&&order?.list===list&&order.origin==='native_onn_cobalt'&&pinsMatch(order,pins),'no list context or wrong order witness');
  check(['fixed','dynamic'].includes(order.kind)&&order.contiguous===true&&order.captured_ms<=entry.wall_ms&&entry.wall_ms-order.captured_ms<=120000,'order witness is stale or discontinuous');
  check(Array.isArray(order.rows)&&order.rows.length>=2&&order.rows.every((r,i)=>integer(r.index)&&typeof r.video==='string'&&VID.test(r.video)&&typeof r.allowed==='boolean'&&(!i||r.index===order.rows[i-1].index+1)),'invalid native list rows, missing excluded members, or order gap');
  check(order.rows.filter(r=>r.allowed).length>=2,'at least two eligible native rows required');
  // A generic Cast queue of videos is not a playlist start. Resume and links
  // must also retain their actual native list rather than just the clip ID.
  if(entry.surface==='genuine_cast_playlist')check(entry.transport==='paired_phone'&&entry.playingAsPlaylist===true,'phone queue lacks actual playlist transport');
  if(entry.surface==='watch_playlist_panel'&&entry.start_mode!=='shuffle_start')check(entry.start_mode==='explicit','focused watch-panel row must remain its chosen occurrence');
  if(entry.surface==='home_continue_list'&&entry.start_mode!=='shuffle_start')check(entry.start_mode==='resume','resume must remain the original chosen occurrence');
  return {list,rows:order.rows};
}
function checkEntry(o){
  const {entry,order,pins}=o,{list,rows}=scope(o);
  const started=mediaPair(o.start,pins,list), i=findIndex(started,rows);
  check(o.start[0].wall_ms>entry.wall_ms,'start samples precede the observed activation');
  if(entry.start_mode==='default'){
    check(order.hasHead===true,'default start needs observed eligible beginning');
    check(i===rows.find(r=>r.allowed).index,'default start did not play first eligible actual row');
  }else if(['explicit','resume'].includes(entry.start_mode)){
    check(i===entry.selectedIndex&&started.video===entry.selectedVideo,'start did not honor selected native row');
  }else{
    check(entry.start_mode==='shuffle_start'&&entry.shuffleActionObserved===true,'missing same-surface shuffle launch');
    const q=started.queue;
    check(q&&q.list===list&&q.current===started.video&&Array.isArray(q.remaining)&&q.remaining.length>0&&q.remaining.every(v=>typeof v==='string'&&VID.test(v))&&!q.remaining.includes(started.video)&&new Set(q.remaining).size===q.remaining.length,'no current shuffled list queue');
  }
  return {surface:entry.surface,start_mode:entry.start_mode,kind:order.kind,list,actual_index:i,result:'native entry and playing occurrence',not_proven:['next','toggle','natural_end','other entry surfaces']};
}
function checkOrderedNext(o){
  const {entry,order,pins}=o,{list,rows}=scope(o);
  checkEntry(o);
  const a=mediaPair(o.before,pins,list),b=mediaPair(o.after,pins,list),i=findIndex(a,rows),j=findIndex(b,rows);
  const opened=o.start[1];
  check(a.wall_ms>opened.wall_ms||a.wall_ms===opened.wall_ms&&a.video===opened.video&&a.media.source_hash===opened.media.source_hash&&a.media.position===opened.media.position,'next scenario starts before the witnessed entry or conflicts with its snapshot');
  const next=rows.find(r=>r.allowed&&r.index>i);
  check(next&&next.index===j&&next.video===b.video,'incorrect actual next eligible native row');
  // Dynamic recommendations certify only this bounded observed queue, not all
  // future items. Require the currently playing row to be in a fresh snapshot.
  if(order.kind==='dynamic')check(a.wall_ms-order.captured_ms<=120000,'dynamic next witness expired');
  const tr=o.transition;
  check(tr&&tr.origin==='native_onn_cobalt'&&pinsMatch(tr,pins)&&tr.list===list&&tr.video===a.video&&a.wall_ms<=tr.wall_ms&&tr.wall_ms<o.after[0].wall_ms,'missing attributable transition witness');
  check(!a.queue&&!b.queue,'ordinary-order witness cannot run through shuffle');
  if(tr.kind==='manual_next')check(tr.control==='Next'&&tr.focused===true&&tr.inputObserved===true,'not a real Next action');
  else check(tr.kind==='natural_end'&&tr.trusted===true&&tr.directObserved===true&&tr.inputObserved===false,'no directly observed natural end');
  if(a.video===b.video){
    check(a.occurrence&&b.occurrence&&a.occurrence.index!==b.occurrence.index&&b.media.position<a.media.position&&tr.occurrenceIndex===a.occurrence.index,'same clip replay lacks new actual occurrence evidence');
  }else check(a.media.source_hash!==b.media.source_hash,'new video not attached');
  return {surface:entry.surface,list,result:tr.kind,from:i,to:j,kind:order.kind,other_modes_or_routes_proven:false};
}
function summarizeInventory(observations){
  check(Array.isArray(observations),'need explicit inventory evidence');
  const evidence=new Map(),scoped_absences=[];
  for(const o of observations){const shape=origins[o?.surface];
    check(shape&&o.origin==='native_onn_cobalt'&&cleanPins(o)&&Number.isFinite(o.wall_ms)&&o.visible===true&&o.page===shape[0],'unknown/synthetic inventory source');
    check(['seen','not_offered_in_view','not_reachable_with_existing_account'].includes(o.state)&&typeof o.contextLabel==='string'&&o.contextLabel.length>1,'inventory result lacks scope');
    if(o.state==='seen')check(o.control===shape[1],'observed a different control');
    if(o.state!=='seen')scoped_absences.push({surface:o.surface,view:o.contextLabel,state:o.state});
    if(!evidence.has(o.surface)||evidence.get(o.surface)!=='seen')evidence.set(o.surface,o.state);
  }
  return {seen:Object.keys(origins).filter(k=>evidence.get(k)==='seen'),conditional_unseen:Object.keys(origins).filter(k=>evidence.has(k)&&evidence.get(k)!=='seen'),unmeasured:Object.keys(origins).filter(k=>!evidence.has(k)),scoped_absences,physical_coverage_complete:false};
}
module.exports={origins,checkEntry,checkOrderedNext,summarizeInventory};
