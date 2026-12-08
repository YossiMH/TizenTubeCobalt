import zipfile, pathlib
src=pathlib.Path(r'.\.temp\tizensub-installed-current.apk')
dst=pathlib.Path(r'.\.temp\tizensub-current-unsigned.apk')
old9=b'ee9ade453'; new9=b'35844f6ac'
old7=b'ee9ade4'; new7=b'35844f6'
target='lib/armeabi-v7a/libchrobalt.so'
c9=c7=rm=0
with zipfile.ZipFile(src,'r') as zin, zipfile.ZipFile(dst,'w') as zout:
    for i in zin.infolist():
        u=i.filename.upper()
        if u.startswith('META-INF/') and (u.endswith(('.SF','.RSA','.DSA','.EC')) or u.endswith('MANIFEST.MF')):
            rm+=1
            continue
        d=zin.read(i.filename)
        if i.filename==target:
            c9=d.count(old9); d=d.replace(old9,new9)
            c7=d.count(old7); d=d.replace(old7,new7)
        zout.writestr(i,d)
print('old9',c9,'old7',c7,'sigfiles',rm,'bytes',dst.stat().st_size)
assert c9>=1 and c7>=1
