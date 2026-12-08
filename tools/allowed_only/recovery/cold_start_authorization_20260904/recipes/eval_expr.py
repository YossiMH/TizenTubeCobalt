import json,urllib.request,websocket,sys
expr=sys.argv[1]
targets=json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws=websocket.create_connection(targets[0]["webSocketDebuggerUrl"],timeout=5,http_proxy_host=None,suppress_origin=True)
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"awaitPromise":True,"returnByValue":True}}))
r=json.loads(ws.recv())
print(json.dumps(r.get("result",{}).get("result",{}),ensure_ascii=False))
ws.close()
