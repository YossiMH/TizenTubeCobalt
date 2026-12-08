import zipfile, shutil, struct, binascii
from pathlib import Path

src = Path(r".\.temp\tizensub-ee9a.apk")
dst = Path(r".\.temp\tizensub-7fed-direct-unsigned.apk")
target = "lib/armeabi-v7a/libchrobalt.so"
old = b"ee9ade453"
new = b"7fed17fc9"

shutil.copyfile(src, dst)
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
    f.seek(data_off)
    data = f.read(file_size)
    old_count = data.count(old)
    new_count = data.count(new)
    assert old_count > 0 and new_count == 0, (old_count, new_count)
    data2 = data.replace(old, new)
    crc = binascii.crc32(data2) & 0xffffffff
    f.seek(data_off)
    f.write(data2)
    f.seek(header_offset + 14)
    f.write(struct.pack("<I", crc))

    f.seek(start_dir)
    patched_cd = 0
    while True:
        pos = f.tell()
        sig = f.read(4)
        if sig != b"PK\x01\x02":
            break
        rest = f.read(42)
        nlen, xlen, clen = struct.unpack("<HHH", rest[24:30])
        name = f.read(nlen)
        if name.decode("utf-8") == target:
            f.seek(pos + 16)
            f.write(struct.pack("<I", crc))
            f.seek(pos + 46 + nlen)
            patched_cd += 1
        f.seek(xlen + clen, 1)
    assert patched_cd == 1, patched_cd

with zipfile.ZipFile(dst, "r") as z:
    payload = z.read(target)
    assert payload.count(old) == 0
    assert payload.count(new) == old_count
    bad = z.testzip()
    assert bad is None, bad

print(f"patched={old_count} crc={crc:08x} output={dst}")
