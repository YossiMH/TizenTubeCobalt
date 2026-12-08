import json, websocket
target=json.load(open(r".\.temp-morning-e742\devtools.json",encoding="utf-8"))[0]
ws=websocket.create_connection(target["webSocketDebuggerUrl"],timeout=5,suppress_origin=True)
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":"location.reload(); 'reloading'","returnByValue":True}}))
print(ws.recv())
ws.close()
