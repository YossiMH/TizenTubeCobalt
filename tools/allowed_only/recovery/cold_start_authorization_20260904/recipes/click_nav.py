import json,urllib.request,websocket,sys
label=sys.argv[1]
targets=json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws=websocket.create_connection(targets[0]["webSocketDebuggerUrl"],timeout=5,http_proxy_host=None,suppress_origin=True)
expr=f"""(()=>{{const e=[...document.querySelectorAll('ytlr-guide-entry-renderer')].find(x=>x.getAttribute('aria-label')==={json.dumps(label)});if(!e)return 'no-'+{json.dumps(label)};e.click();return 'clicked '+{json.dumps(label)}+' '+location.hash;}})()"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"returnByValue":True}}))
print(json.loads(ws.recv())["result"]["result"].get("value"))
ws.close()
