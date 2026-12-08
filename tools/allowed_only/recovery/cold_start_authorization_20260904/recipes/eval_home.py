import json, urllib.request, websocket
targets = json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws = websocket.create_connection(targets[0]["webSocketDebuggerUrl"], timeout=5, http_proxy_host=None, suppress_origin=True)
expr = r"""JSON.stringify((()=>{const A=window.__ttAllowedOnly; const tiles=[...document.querySelectorAll('ytlr-tile-renderer')].map((t,i)=>{const r=t.getBoundingClientRect();return {i,text:(t.innerText||t.textContent||'').slice(0,160),role:t.getAttribute('role'),id:t.id,rect:[Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)],focus:String(t.className||'').includes('zylon-focus')}}); return {ready:A&&A.state.ready,liked:A&&A.state.liked.size,subs:A&&A.state.subs.size,allowedNames:A&&A.state.allowedNames.size,errors:A&&A.state.errors,stripped:A&&A.state.stripped,status:A&&A.statusText(),tiles,body:(document.body&&document.body.innerText||'').slice(0,5000)};})())"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"returnByValue":True}}))
r=json.loads(ws.recv())
print(r["result"]["result"].get("value"))
ws.close()
