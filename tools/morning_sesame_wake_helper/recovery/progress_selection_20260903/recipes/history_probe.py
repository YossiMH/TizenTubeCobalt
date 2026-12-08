import json, urllib.request, websocket
trgts=json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws=websocket.create_connection(trgts[0]["webSocketDebuggerUrl"],timeout=10,http_proxy_host=None,suppress_origin=True)
expr=r"""
(async()=>{
 const S=__ttAllowedOnly.state,h=Object.assign({},S.hdr);h['content-type']='application/json';delete h['content-length'];delete h['content-encoding'];
 const u=new URL('/youtubei/v1/browse',location.origin);u.searchParams.set('key',S.key);
 const r=await S.fetch0(u,{method:'POST',credentials:'include',headers:h,body:JSON.stringify({contex:S.ctx,browseId:'FEhistory'})});
 const j=await r.json();const t=JSON.stringify(j);const i=t.indexOf('sample00001');return {status:r.status,found:i>=0,slice:i>=0?t.slice(Math.max(0,i-2500),i+5000):''};
})()
"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"awaitPromise":True,"returnByValue":True}}))
while True:
 r=json.loads(ws.recv())
 if r.get("id")==1:
  print(json.dumps(r["result"]["result"].get("value"),indent=2));break
ws.close()
