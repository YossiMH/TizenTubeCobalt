import zipfile, os
PINS = [b'29aea15de', b'29aea15', b'cdn.jsdelivr.net/npm/@foxreis', b'cdn.jsdelivr.net/gh/YossiMH/TizenTubeCobalt@']
APKS = ['.temp/tv-installed.apk','.temp2/installed-base.apk','.temp/release-build/dist/TizenTube-Liked-Subs-arm.apk','.temp2/TizenTube-Liked-Subs-arm.apk','.temp/release-build/dist/TizenTube-Liked-Subs-arm64.apk','.temp2/TizenTube-Liked-Subs-arm64.apk']
NATIVE = b'https://cdn.jsdelivr.net/npm/@foxreis/tizentube/dist/userScript.js'
for apk in APKS:
    if not os.path.exists(apk):
        print('MISSING', apk); continue
    z = zipfile.ZipFile(apk)
    libs = [n for n in z.namelist() if n.endswith('libchrobalt.so')]
    print('===', apk, os.path.getsize(apk))
    blob = z.read('.temp/xx') if False else None
    # identity strings anywhere in apk
    allb = b''
    for n in z.namelist():
        if n.endswith('.dex'):
            try: allb += z.read(n)
            except Exception: pass
    print('   pkg yarnio.gh.yossim:', b'io.gh.yossim.tizentube.cobalt' in allb, '| reisxd:', b'io.gh.reisxd.tizentube.cobalt' in allb)
    print('   label TizenSub+:', b'TizenSub+' in allb, '| TizenTube:', b'TizenTube' in allb)
    for n in libs:
        d = z.read(n)
        i_nat = d.find(NATIVE)
        i_gh = d.find(b'cdn.jsdelivr.net/gh/YossiMH/TizenTubeCobalt@')
        slot = d[i_nat:i_nat+66] if i_nat>=0 else None
        slot2 = d[i_gh:i_gh+66] if i_gh>=0 else None
        created = d.find(b'createScriptURL')
        print('   native-slot upstream found:', i_nat)
        if slot is not None: print('      NATIVE-BYTE =>', slot)
        print('   gh-pin found:', i_gh)
        if slot2 is not None: print('      GH-BYTE =>', slot2)
        print('   loader createScriptURL:', created)
