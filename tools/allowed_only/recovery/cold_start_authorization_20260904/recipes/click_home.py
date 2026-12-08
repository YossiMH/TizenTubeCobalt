import json,urllib.request,websocket,time
targets=json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws=websocket.create_connection(targets[0]["webSocketDebuggerUrl"],timeout=5,http_proxy_host=None,suppress_origin=True)
expr=r"""(()=>{const e=document.querySelector('ytlr-guide-entry-renderer[aria-label="Home"]'); if(!e)return 'no-home'; e.click(); return 'clicked '+location.hash;})()"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"returnByValue":True}}))
print(json.loads(ws.recv())["result"]["result"].get("value"))
ws.close()
