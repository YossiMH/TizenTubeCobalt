import json, urllib.request, websocket
trgts=json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws=websocket.create_connection(trgts[0]["webSocketDebuggerUrl"],timeout=10,http_proxy_host=None,suppress_origin=True)
expr=r"""
(async()=>{
 try{
  const body='ms_progress='+encodeURIComponent(JSON.stringify({sample00002:10,test:0}))+'&yumi=morning-sesame';
  await fetch('http://localhost:8012/apps/YouTube',{method:'POST',mode:'no-cors',headers:{'content-type':'application/x-www-form-urlencoded'},body});
  return 'ok';
 }catch(e){return 'err '+e.stack}
})()
"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"awaitPromise":True,"returnByValue":True}}))
while True:
 r =json.loads(ws.recv())
 if r.get("id")==1:
  print(json.dumps(r,indent=2)); break
ws.close()
