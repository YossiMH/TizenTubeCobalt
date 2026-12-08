import json, urllib.request, websocket
targets=json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws=websocket.create_connection(targets[0]["webSocketDebuggerUrl"],timeout=5,http_proxy_host=None,suppress_origin=True)
expr=r"""JSON.stringify((()=>{const A=window.__ttAllowedOnly;const ts=[...document.querySelectorAll('ytlr-tile-renderer')].map(t=>{const r=t.getBoundingClientRect();return {y:Math.round(r.y),id:t.id,focus:String(t.className||'').includes('zylon-focus'),text:(t.innerText||t.textContent||'').slice(0,60)}});return {ready:!!(A&&A.state.ready),liked:A&&A.state.liked.size,subs:A&&A.state.subs.size,names:A&&A.state.allowedNames.size,errors:A&&A.state.errors,tiles:ts.length,minY:ts.length?Math.min.apply(null,ts.map(x=>x.y)):null,focused:(ts.find(x=>x.focus)||{}).id||null,first:ts.slice(0,3).map(x=>x.text)};})())"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"returnByValue":True}}))
r=json.loads(ws.recv())
print(r["result"]["result"].get("value"))
ws.close()
