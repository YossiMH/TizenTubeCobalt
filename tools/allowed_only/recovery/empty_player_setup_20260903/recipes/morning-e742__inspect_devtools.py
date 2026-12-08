import json, websocket
with open(r".\.temp-morning-e742\devtools.json", encoding="utf-8") as f:
    target = json.load(f)[0]
ws = websocket.create_connection(target["webSocketDebuggerUrl"], timeout=5, suppress_origin=True)
expr = r"""JSON.stringify({
  ready: __ttAllowedOnly.state.ready,
  booting: __ttAllowedOnly.state.booting,
  subs: __ttAllowedOnly.state.subs.size,
  errors: __ttAllowedOnly.state.errors.slice(-8),
  mapped: __ttAllowedOnly.state.v2c.get("sample00001") || null,
  allowed: __ttAllowedOnly.allowed("sample00001"),
  href: location.href,
  media: Array.from(document.querySelectorAll("video,audio")).map(m => ({
    paused:m.paused,currentTime:m.currentTime,duration:m.duration,
    readyState:m.readyState,networkState:m.networkState,currentSrc:m.currentSrc
  }))
})"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"returnByValue":True,"awaitPromise":True}}))
print(ws.recv())
ws.close()
