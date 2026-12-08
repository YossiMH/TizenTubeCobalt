import json, urllib.request, websocket
targets=json.load(urllib.request.urlopen("http://127.0.0.1:9229/json/list"))
ws=websocket.create_connection(targets[0]["webSocketDebuggerUrl"],timeout=8,http_proxy_host=None,suppress_origin=True)
expr=r"""(async()=>{const A=window.__ttAllowedOnly,S=A.state;const h=Object.assign({},S.hdr);h['content-type']='application/json';delete h['content-length'];const u='/youtubei/v1/browse'+(S.key?'?key='+encodeURIComponent(S.key):'');const r=await S.fetch0(u,{method:'POST',credentials:'include',headers:h,body:JSON.stringify({context:S.ctx,browseId:'FEchannels'})});const x=await r.json();const out=[];function walk(n,p){if(!n||typeof n!=='object'||out.length>=12)return;if(Array.isArray(n)){for(let i=0;i<n.length;i++)walk(n[i],p.concat(i));return;}for(const k of Object.keys(n)){const o=n[k];if(/^(channelRenderer|gridChannelRenderer|compactChannelRenderer|channelListItemRenderer)$/.test(k)||(k==='tileRenderer'&&o&&o.contentType==='TILE_CONTENT_TYPE_CHANNEL')){out.push({key:k,path:p.concat(k).join('.'),obj:o});if(out.length>=12)return;}walk(o,p.concat(k));if(out.length>=12)return;}}walk(x,[]);return JSON.stringify({status:r.status,count:out.length,samples:out});})()"""
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":expr,"awaitPromise":True,"returnByValue":True}}))
r=json.loads(ws.recv())
print(r["result"]["result"].get("value"))
ws.close()
