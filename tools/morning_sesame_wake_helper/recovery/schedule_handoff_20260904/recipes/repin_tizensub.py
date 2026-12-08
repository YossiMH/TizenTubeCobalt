import zipfile, sys, os
from pathlib import Path
src=Path(r'.\\.temp\\tizensub-installed-ee9a.apk')
dst=Path(r'.\\.temp\\tizensub-ca4b-unsigned.apk')
old9=b'ee9ade453'; new9=b'ca4b6355a'
old7=b'ee9ade4'; new7=b'ca4b635'
target='lib/armeabi-v7a/libchrobalt.so'
removed=0; c9=c7=0
with zipfile.ZipFile(src,'r') as zin, zipfile.ZipFile(dst,'w') as zout:
    for i in zin.infolist():
        u=i.filename.upper()
        if u.startswith('META-INF/') and (u.endswith(('.SF','.RSA','.DSA','.EC')) or u.endswith('MANIFEST.MF')):
            removed+=1; continue
        d=zin.read(i.filename)
        if i.filename==target:
            c9=d.count(old9); d=d.replace(old9,new9)
            c7=d.count(old7); d=d.replace(old7,new7)
        zout.writestr(i,d)
print(f'patched old9={c9} old7={c7} signatures_removed={removed} out={dst}')
if c9<1 or c7<1: raise SystemExit('expected pins not found')
