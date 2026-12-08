from pathlib import Path
p=Path(r".\x.js")
s=p.read_text(encoding="utf-8")
old="function tileShouldStay(text,names){if(!text)return false;var t=text.toLowerCase();for(var n of names){if(t.indexOf(n)>=0)return true}return false}"
new="function tileShouldStay(text,names){if(!text)return false;var lines=String(text).split(/\\r?\\n/).map(function(v){return v.trim().toLowerCase()}).filter(Boolean);for(var i=0;i<lines.length;i++)if(names.has(lines[i]))return true;return false}"
assert old in s
s=s.replace(old,new,1)
old2="post('browse',{browseId:'FEchannels'},env.apiBase).then(function(x){channels(x);collectChannelNames(x);so=true})"
new2="post('browse',{browseId:'FEchannels'},env.apiBase).then(function(x){channels(x);so=true})"
assert old2 in s
s=s.replace(old2,new2,1)
old3="var t=(e.innerText||e.textContent||'').toLowerCase(),stay=false;S.allowedNames.forEach(function(v){if(t.indexOf(v)>=0)stay=true});if(S.loggedIn!==false&&!force&&stay)return;"
new3="var t=e.innerText||e.textContent||'',stay=A.tileShouldStay?A.tileShouldStay(t,S.allowedNames):false;if(S.loggedIn!==false&&!force&&stay)return;"
assert old3 in s
s=s.replace(old3,new3,1)
p.write_text(s,encoding="utf-8")
t=Path(r".\tools\tizentube_allowed_only_test.js")
q=t.read_text(encoding="utf-8")
q=q.replace("assert.strictEqual(mod.tileShouldStay('Sesame Street - Elmo World', mod.state.allowedNames), true,\n  'a tile whose text contains an allowed channel name must stay');","""assert.strictEqual(mod.tileShouldStay('Elmo World\\nSesame Street\\n7M views', mod.state.allowedNames), true,
  'a tile with an exact visible channel-name line must stay');
assert.strictEqual(mod.tileShouldStay('Sesame Street documentary\\nRandom Channel\\n7M views', mod.state.allowedNames), false,
  'a subscribed channel name appearing only inside a title must not authorize the tile');""")
t.write_text(q,encoding="utf-8")
