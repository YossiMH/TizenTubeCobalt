import json,urllib.request,websocket
targets=json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws=websocket.create_connection(targets[0]["webSocketDebuggerUrl"],timeout=5,http_proxy_host=None,suppress_origin=True)
expr=r"""JSON.stringify([...document.querySelectorAll('*')].filter(e=>(e.textContent||'').trim()==='Home').slice(0,10).map(e=>{let a=e;let arr=[];for(let i=0;i<5&&a;i++,a=a.parentElement)arr.push({tag:a.tagName,id:a.id,cls:String(a.className||''),role:a.getAttribute&&a.getAttribute('role'),href:a.getAttribute&&a.getAttribute('href'),tabindex:a.getAttribute&&a.getAttribute('tabindex'),html:a.outerHTML&&a.outerHTML.slice(0,800)});return arr;}))"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"returnByValue":True}}))
print(json.loads(ws.recv())["result"]["result"].get("value"))
ws.close()
