import zipfile
from pathlib import Path

src = Path(r".\.temp-final-a867-arm\TizenTube-Liked-Subs-arm.apk")
outdir = Path(r".\.temp-morning-ec5")
outdir.mkdir(exist_ok=True)
dst = outdir / "unsigned.apk"
old9 = b"a867a52a3"
new9 = b"ec5b9e205"
old7 = b"a867a52"
new7 = b"ec5b9e2"
target = "lib/armeabi-v7a/libchrobalt.so"
c9 = c7 = 0
with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", allowZip64=True) as zout:
    for info in zin.infolist():
        name = info.filename
        if name.startswith("META-INF/") and (
            name.endswith(".RSA") or name.endswith(".SF") or name.endswith("MANIFEST.MF")
        ):
            continue
        data = zin.read(name)
        if name == target:
            c9 = data.count(old9)
            data = data.replace(old9, new9)
            c7 = data.count(old7)
            data = data.replace(old7, new7)
        zout.writestr(info, data)
print("patched9", c9, "patched7_remaining", c7, "out", dst, "bytes", dst.stat().st_size)
