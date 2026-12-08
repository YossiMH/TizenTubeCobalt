import json, urllib.request, websocket
targets = json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws = websocket.create_connection(targets[0]["webSocketDebuggerUrl"], timeout=5, http_proxy_host=None, suppress_origin=True)
expr = """JSON.stringify({
  url: location.href,
  ready: !!(window.__ttAllowedOnly && __ttAllowedOnly.state.ready),
  loggedIn: window.__ttAllowedOnly && __ttAllowedOnly.state.loggedIn,
  liked: window.__ttAllowedOnly ? [...__ttAllowedOnly.state.liked].length : null,
  subs: window.__ttAllowedOnly ? [...__ttAllowedOnly.state.subs].length : null,
  hasSesame: window.__ttAllowedOnly ? __ttAllowedOnly.state.subs.has('UC7DM7591Xkt1M2D3fs_wAlg') : null,
  hasBigBirdMap: window.__ttAllowedOnly ? __ttAllowedOnly.state.v2c.get('sample00001') : null
})"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"returnByValue":True}}))
r = json.loads(ws.recv())
print(r["result"]["result"].get("value"))
ws.close()

