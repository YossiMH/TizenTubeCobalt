import json, urllib.request, websocket
targets=json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws=websocket.create_connection(targets[0]["webSocketDebuggerUrl"],timeout=10,http_proxy_host=None,suppress_origin=True)
expr=r"""
(async()=>{
 const S=__ttAllowedOnly.state,h=Object.assign({},S.hdr);h['content-type']='application/json';delete h['content-length'];delete h['content-encoding'];
 const u=new URL('/youtubei/v1/browse',location.origin);u.searchParams.set('key',S.key);
 const r=await S.fetch0(u,{method:'POST',credentials:'include',headers:h,body:JSON.stringify({context:S.ctx,browseId:'UC7DM7591Xkt1M2D3fs_wAlg',params:'EgZ2aWRlb3PyBgQKAjoA'})});
 const j=await r.json(); const t=JSON.stringify(j); const i=t.indexOf('sample00001'); return t.slice(Math.max(0,i-3500),i+7000);
})()
"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"awaitPromise":True,"returnByValue":True}}))
while True:
 r=json.loads(ws.recv())
 if r.get("id")==1:
  print(r["result"]["result"].get("value")); break
ws.close()


