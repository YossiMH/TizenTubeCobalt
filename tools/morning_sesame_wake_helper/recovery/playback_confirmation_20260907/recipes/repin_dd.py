import zipfile, pathlib
src=pathlib.Path(r'.temp\tizensub-current.apk')
dst=pathlib.Path(r'.temp\tizensub-ddd62-unsigned.apk')
old=b'35844f6ac'; new=b'ddd62dfbe'; target='lib/armeabi-v7a/libchrobalt.so'; c=0
with zipfile.ZipFile(src,'r') as zin, zipfile.ZipFile(dst,'w') as zout:
  for i in zin.infolist():
    u=i.filename.upper()
    if u.startswith('META-INF/') and (u.endswith(('.SF','.RSA','.DSA','.EC')) or u.endswith('MANIFEST.MF')): continue
    d=zin.read(i.filename)
    if i.filename==target: c=d.count(old); d=d.replace(old,new)
    zout.writestr(i,d)
print('pin_replacements',c); assert c==1
