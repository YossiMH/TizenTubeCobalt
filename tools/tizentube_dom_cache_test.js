'use strict';
const assert = require('assert');
const mod = require('../x.js');
const S = mod.state;
// Model a dense watch page receiving 60 unrelated text updates. Exercise the
// production observer and public API, not a hand-written copy of the filter.
// Count parser calls, not time, to keep this deterministic on slower runners.
const realURL=global.URL;
let parses=0;
global.URL=class extends realURL {
  constructor(value,...args) {
    if (String(value).startsWith('/watch?v='))++parses;
    super(value,...args);
  }
};
const id = n => 'Allowed' + String(n).padStart(4,'0');
let checks=0, reads=0, queries=0;
class Elem {
  constructor(tag, attrs, text) {
    this.tagName=tag.toUpperCase(); this.attrs=Object.assign({},attrs);this.nodeType=1;
    this.innerText=this.textContent=text||'';
    this.parentNode=null; this.children=[];
  }
  getAttribute(k) {
    if(k==='data-video-id')checks++;
    if(k==='href')reads++;
    return this.attrs[k]||null;
  }
  add(child) { this.children.push(child);child.parentNode=this;return child }
  removeChild(child) {
    const i=this.children.indexOf(child);
    assert(i>=0);
    this.children.splice(i,1);child.parentNode=null;
  }
  querySelectorAll(selectors) {
    queries++;
    const out=[];
    const wanted=selectors.split(/,\s*/);
    function walk(e) {
      for(const c of e.children) {
        if(wanted.some(s=>{
          const [tag,attr]=s.replace(']','').split('[');
          return (!tag||tag.toUpperCase()===c.tagName)&&(!attr||attr in c.attrs);
        }))out.push(c);
        walk(c);
      }
    }
    walk(this);return out;
  }
}
const root = new Elem('body');
global.document = {body:root,querySelectorAll:s=>root.querySelectorAll(s)};
global.history = {pushState(){}};
global.location = new URL('https://test.invalid/watch');
let observer,config;
global.MutationObserver=class{
  constructor(f){observer=f}
  observe(target,options){config=options; assert.strictEqual(target,root);}
};
S.loggedIn=S.ready=true;S.allowedNames.add('Trusted');
for(let n=0;n<320;n++)S.liked.add(id(n));
function add(i,tag='ytlr-tile-renderer'){
  const e=root.add(new Elem(tag));
  e.add(new Elem('a',{href:'/watch?v='+id(i)},'Trusted'));
  return e;
}
const clock=root.add(new Elem('span'));
function pulse(){
  observer([{type:'childList',target:clock,addedNodes:[{nodeType:3}],removedNodes:[{nodeType:3}]}]);
}
for(let i=0;i<320;i++)add(i,i%2?'ytlr-watch-next-renderer':'ytlr-tile-renderer');
mod.installRouteObserver();
assert.strictEqual(root.children.length,321);
let times=[];
for(let i=-5;i<60;i++){
  if(i===0)parses=checks=reads=queries=0;
  const start=performance.now();pulse();if(i>=0)times.push(performance.now()-start);
}
times.sort((a,b)=>a-b);
console.log({checks,reads,queries,parses,p50:times[30],p95:times[57]});
assert.strictEqual(parses,0,'previously parsed, unchanged link was URL-parsed again');
assert(reads>=320*60,'recheck the link itself every sweep');
assert(config.attributes && config.attributeFilter.includes('href'),'watch attribute-only swaps');
const rejected=add(900),allowed=add(8),ad=add(8,'ytlr-ad-slot-renderer');
observer([{type:'childList',target:root,addedNodes:[rejected,allowed,ad],removedNodes:[]}]);
assert(!rejected.parentNode&&allowed.parentNode&&!ad.parentNode);
S.liked.delete(id(8));pulse();assert(!allowed.parentNode);
const card=add(2);
observer([{type:'childList',target:root,addedNodes:[card],removedNodes:[]}]);
assert(card.parentNode);
card.children[0].attrs.href='/watch?v='+id(800);
observer([{type:'attributes',target:card.children[0],attributeName:'href'}]);
assert(!card.parentNode);
const switcher=add(1);
assert.strictEqual(mod.elementVideoId(switcher),id(1));
switcher.attrs['data-video-id']=id(900);
assert.strictEqual(mod.elementVideoId(switcher),id(900),'explicit tile ID beats cached child link');
delete switcher.attrs['data-video-id'];
switcher.children[0].attrs.href='#fragment';
location.href='https://test.invalid/watch?v='+id(5);
assert.strictEqual(mod.elementVideoId(switcher),id(5));
location.href='https://test.invalid/watch?v='+id(6);
assert.strictEqual(mod.elementVideoId(switcher),id(6),'relative links use the live document URL');
const other=add(2);
other.children.unshift(new Elem('a',{href:'/help'}));
assert.strictEqual(mod.elementVideoId(other),id(2),'unrelated first link does not mask a later video');
console.log('watch observer revalidates links, membership, ad state and navigation without reparsing unchanged URLs');

// Older embedded runtimes rejecting attributeFilter must retain the original
// insertion observer instead of leaving watch pages unguarded.
global.history={pushState(){}};
let observed=[];
global.MutationObserver=class{
  constructor(f){observer=f}
  observe(target,options) {
    assert.strictEqual(target,root);observed.push(options);
    if (options.attributeFilter) throw new TypeError('unsupported option');
  }
};
assert.strictEqual(mod.installRouteObserver(),'on');
assert.strictEqual(observed.length,2);
assert.deepStrictEqual(observed[1],{childList:true,subtree:true});
const legacy=add(330);
assert(legacy.parentNode);
observer([{type:'childList',target:root,addedNodes:[legacy],removedNodes:[]}]);
assert(!legacy.parentNode,'legacy fallback still removes forbidden additions');

// Cobalt navigates through the TV hash router. A link to the next tile
// identifies the tile, never the currently playing video underneath it.
location.href='https://test.invalid/tv#/watch?v='+id(24);
const likedTile=add(17), savedTile=add(500,'ytlr-watch-next-renderer');
S.playlist.add(id(500));
likedTile.children[0].attrs.href='#/watch?v='+id(17);
savedTile.children[0].attrs.href='https://test.invalid/tv#/watch/'+id(500);
pulse();
assert(likedTile.parentNode,'a phone like with a TV hash link was discarded');
assert(savedTile.parentNode,'a saved-list member with a TV path link was discarded');
assert.strictEqual(mod.elementVideoId(likedTile),id(17));
assert.strictEqual(mod.elementVideoId(savedTile),id(500));
S.playlist.delete(id(500));
pulse();
assert(!savedTile.parentNode,'permission may not survive reuse of the parsed link');
location.href='https://test.invalid/watch?v='+id(17);
likedTile.children[0].attrs.href='#/watch?list=anything&v='+id(837);
assert.strictEqual(mod.elementVideoId(likedTile),id(837),'a fragment cannot inherit the current video');
pulse();
assert(!likedTile.parentNode,'a nonmember on a recycled tile must disappear');
const badLink = href=>mod.elementVideoId(new Elem('a',{href}));
assert.strictEqual(badLink('#/watch?v='+id(4)+'&v='+id(5)),null);
assert.strictEqual(badLink('#/watch?v='),null);
assert.strictEqual(badLink('#/browse?c=VLPLlibrary&v='+id(2)),null);
assert.strictEqual(badLink('/watch?v='+id(3)+'#/watch?v='+id(5)),null);
assert.strictEqual(badLink('/tv#/watch?v='+id(2)+'&list=ignored'),id(2));
console.log('TV hash-linked likes and saved items respect the tile target and current membership');
