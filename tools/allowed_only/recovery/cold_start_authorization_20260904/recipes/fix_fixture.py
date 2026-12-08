from pathlib import Path
p=Path(r".\tools\tizentube_allowed_only_test.js")
s=p.read_text(encoding="utf-8")
s=s.replace("{ getAttribute: () => null, innerText: 'Sesame Street - Elmo World' },",
            "{ getAttribute: () => null, innerText: 'Elmo World\\nSesame Street\\n7M views' },")
s=s.replace("assert.strictEqual(tiles[0].innerText, 'Elmo World\\\\nSesame Street\\\\n7M views',",
            "assert.strictEqual(tiles[0].innerText, 'Elmo World\\nSesame Street\\n7M views',")
p.write_text(s,encoding="utf-8")
