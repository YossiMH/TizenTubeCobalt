import json, urllib.request, websocket
targets = json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws = websocket.create_connection(targets[0]["webSocketDebuggerUrl"], timeout=10, http_proxy_host=None, suppress_origin=True)
expr = r"""
(async()=>{
 const S=window.__ttAllowedOnly&&__ttAllowedOnly.state;
 if(!S||!S.ctx||!S.key||!S.fetch0) return JSON.stringify({error:'state unavailable'});
 const h=Object.assign({},S.hdr||{});
 h['content-type']='application/json'; delete h['content-length']; delete h['content-encoding'];
 const u=new URL('/youtubei/v1/browse',location.origin); u.searchParams.set('key',S.key);
 const body={context:S.ctx,browseId:'UC7DM7591Xkt1M2D3fs_wAlg',params:'EgZ2aWRlb3PyBgQKAjoA'};
 const r=await S.fetch0(u.toString(),{method:'POST',credentials:'include',headers:h,body:JSON.stringify(body)});
 const j=await r.json();
 const out=[];
 function text(x){try{return (x.simpleText||((x.runs||[]).map(y=>y.text).join(''))||'')}catch(e){return ''}}
 function walk(x){
  if(!x||typeof x!=='object')return;
  const v=(typeof x.videoId==='string'&&x.videoId)||x.watchEndpoint&&x.watchEndpoint.videoId||x.navigationEndpoint&&x.navigationEndpoint.watchEndpoint&&x.navigationEndpoint.watchEndpoint.videoId;
  if(v&&/^[\w-]{11}$/.test(v)){
    let duration=text(x.lengthText);
    let title=text(x.headline)||text(x.title);
    let pct=null,pos=null;
    try{
      const ovs=x.thumbnailOverlays||[];
      for(const q of ovs){
        const rr=q.thumbnailOverlayResumePlaybackRenderer;
        if(rr){ pct=rr.percentDurationWatched??pct; pos=rr.resumePlaybackPosition??pos; }
      }
    }catch(e){}
    out.push({videoId:v,title,duration,isWatched:x.isWatched??null,percentDurationWatched:pct,resumePlaybackPosition:pos});
  }
  for(const k in x) walk(x[k]);
 }
 walk(j);
 const seen=new Set(),uniq=[];
 for(const x of out){if(!seen.has(x.videoId)){seen.add(x.videoId);uniq.push(x)}}
 return JSON.stringify({status:r.status,items:uniq.slice(0,40)});
})()
"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"awaitPromise":True,"returnByValue":True}}))
while True:
    r=json.loads(ws.recv())
    if r.get("id")==1:
        print(r["result"]["result"].get("value"))
        break
ws.close()
