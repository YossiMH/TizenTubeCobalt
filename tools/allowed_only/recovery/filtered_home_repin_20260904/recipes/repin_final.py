import zipfile
from pathlib import Path

src = Path(r".\.temp\tizensub-installed-ee9a.apk")
dst = Path(r".\.temp\tizensub-35844f6-unsigned.apk")
old9 = b"ee9ade453"
old7 = b"ee9ade4"
new9 = b"35844f6ac"
new7 = b"35844f6"

def strip_sig(name):
    u = name.upper()
    if not u.startswith("META-INF/"):
        return False
    leaf = u.rsplit("/", 1)[-1]
    return leaf == "MANIFEST.MF" or leaf.endswith((".SF", ".RSA", ".DSA", ".EC"))

counts = [0, 0]
with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w") as zout:
    for info in zin.infolist():
        if strip_sig(info.filename):
            continue
        data = zin.read(info.filename)
        if info.filename.endswith("/libchrobalt.so"):
            counts[0] += data.count(old9)
            counts[1] += data.count(old7)
            data = data.replace(old9, new9).replace(old7, new7)
        zout.writestr(info, data)

if counts != [1, 1]:
    raise SystemExit(f"unexpected old-pin counts {counts}")

with zipfile.ZipFile(dst, "r") as z:
    n = [x for x in z.namelist() if x.endswith("/libchrobalt.so")][0]
    d = z.read(n)
    assert d.count(new9) == 1 and d.count(new7) == 1
    assert d.count(old9) == 0 and d.count(old7) == 0

print(dst)
print("repin counts", counts)
