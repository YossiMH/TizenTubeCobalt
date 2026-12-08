from pathlib import Path
p = Path(r".\x.js")
s = p.read_text(encoding="utf-8")
start = s.index("function channels(x,t){")
end = s.index("function guide", start)
new = """function channelName(o){try{var q=o&&o.metadata&&o.metadata.tileMetadataRenderer&&o.metadata.tileMetadataRenderer.title||o&&o.title||o&&o.onLongPressCommand&&o.onLongPressCommand.showMenuCommand&&o.onLongPressCommand.showMenuCommand.title;if(q&&typeof q.simpleText==='string')return q.simpleText.trim();if(q&&Array.isArray(q.runs))return q.runs.map(function(r){return r&&r.text||''}).join('').trim()}catch(e){}return''}
function channels(x,t){t=t||S.subs;walk(x,function(o,p){var k=p.length?String(p[p.length-1]):'',isTile=k=='tileRenderer'&&o.contentType=='TILE_CONTENT_TYPE_CHANNEL';if(!isTile&&!/^(?:channelRenderer|gridChannelRenderer|compactChannelRenderer|channelListItemRenderer)$/.test(k))return;var a=[o.channelId,o.externalChannelId,o.browseId,o.browseEndpoint&&o.browseEndpoint.browseId,o.navigationEndpoint&&o.navigationEndpoint.browseEndpoint&&o.navigationEndpoint.browseEndpoint.browseId,o.onSelectCommand&&o.onSelectCommand.browseEndpoint&&o.onSelectCommand.browseEndpoint.browseId];for(var i=0;i<a.length;i++){var c=uc(a[i]);if(c){t.add(c);var n=channelName(o);if(n)S.allowedNames.add(n.toLowerCase());break}}});return t}
"""
s = s[:start] + new + s[end:]
p.write_text(s, encoding="utf-8", newline="\n")

t = Path(r".\tools\tizentube_allowed_only_test.js")
q = t.read_text(encoding="utf-8")
old = "{ channelRenderer: { title: { simpleText: 'Fast Sub Channel' }, navigationEndpoint: { browseEndpoint: { browseId: 'UCfastSub' } } } }"
new_fixture = "{ tileRenderer: { contentType: 'TILE_CONTENT_TYPE_CHANNEL', contentId: 'UCfastSub', metadata: { tileMetadataRenderer: { title: { simpleText: 'Fast Sub Channel' } } }, onSelectCommand: { browseEndpoint: { browseId: 'UCfastSub' } } } }"
if old not in q:
    raise SystemExit("fixture target not found")
q = q.replace(old, new_fixture, 1)
t.write_text(q, encoding="utf-8", newline="\n")
print("patched")
