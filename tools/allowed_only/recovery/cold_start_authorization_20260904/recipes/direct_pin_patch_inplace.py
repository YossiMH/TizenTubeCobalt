import zipfile, os, struct, binascii, mmap
from pathlib import Path

root = Path(r".\.temp")
src = root / "tizensub-ee9a-aligned.apk"
dst = root / "tizensub-7fed.apk"
partial = root / "tizensub-7fed-direct-unsigned.apk"
for p in (partial, root / "tizensub-7fed.apk.idsig"):
    try:
        p.unlink()
    except FileNotFoundError:
        pass
if src.exists():
    if dst.exists():
        dst.unlink()
    os.replace(src, dst)
elif not dst.exists():
    raise FileNotFoundError(dst)

target = "lib/armeabi-v7a/libchrobalt.so"
old = b"ee9ade453"
new = b"7fed17fc9"

with zipfile.ZipFile(dst, "r") as z:
    info = z.getinfo(target)
    start_dir = z.start_dir
    assert info.compress_type == zipfile.ZIP_STORED, info.compress_type
    header_offset = info.header_offset
    file_size = info.file_size

with open(dst, "r+b") as f:
    f.seek(header_offset)
    lh = f.read(30)
    assert lh[:4] == b"PK\x03\x04"
    nlen, xlen = struct.unpack("<HH", lh[26:30])
    data_off = header_offset + 30 + nlen + xlen
    mm = mmap.mmap(f.fileno(), 0)
    lo, hi = data_off, data_off + file_size
    hits = []
    pos = lo
    while True:
        pos = mm.find(old, pos, hi)
        if pos < 0:
            break
        hits.append(pos)
        pos += len(old)
    assert hits, "old pin not found"
    assert mm.find(new, lo, hi) < 0, "new pin already present"
    for pos in hits:
        mm[pos:pos+len(old)] = new
    view = memoryview(mm)[lo:hi]
    crc = binascii.crc32(view) & 0xffffffff
    view.release()
    mm[header_offset+14:header_offset+18] = struct.pack("<I", crc)

    pos = start_dir
    patched_cd = 0
    while mm[pos:pos+4] == b"PK\x01\x02":
        rest = mm[pos+4:pos+46]
        nlen, xlen, clen = struct.unpack("<HHH", rest[24:30])
        name = bytes(mm[pos+46:pos+46+nlen]).decode("utf-8")
        if name == target:
            mm[pos+16:pos+20] = struct.pack("<I", crc)
            patched_cd += 1
        pos += 46 + nlen + xlen + clen
    assert patched_cd == 1, patched_cd
    mm.flush()
    mm.close()

print(f"patched_hits={len(hits)} crc={crc:08x} file={dst}")
