from pathlib import Path

path = Path(r".\tools\patch_allowed_only_apk.py")
s = path.read_text(encoding="utf-8")

insert = r'''
ANDROID_ATTR_SUPPORTS_PIP = 0x010104F7
ANDROID_ATTR_SHOW_WHEN_LOCKED = 0x01010569
AXML_TYPE = 0x0003
AXML_STRING_POOL_TYPE = 0x0001
AXML_RESOURCE_MAP_TYPE = 0x0180
AXML_UTF8_FLAG = 0x00000100
AXML_SORTED_FLAG = 0x00000001


def is_binary_axml(data: bytes) -> bool:
    return len(data) >= 8 and struct.unpack_from("<H", data, 0)[0] == AXML_TYPE


def _decode_axml_length8(data: bytes, offset: int):
    first = data[offset]
    if first & 0x80:
        return ((first & 0x7F) << 8) | data[offset + 1], 2
    return first, 1


def _decode_axml_length16(data: bytes, offset: int):
    first = struct.unpack_from("<H", data, offset)[0]
    if first & 0x8000:
        second = struct.unpack_from("<H", data, offset + 2)[0]
        return ((first & 0x7FFF) << 16) | second, 4
    return first, 2


def _read_axml_string(data: bytes, pool_off: int, strings_start: int, flags: int, rel_off: int) -> str:
    pos = pool_off + strings_start + rel_off
    if flags & AXML_UTF8_FLAG:
        _, n1 = _decode_axml_length8(data, pos)
        byte_len, n2 = _decode_axml_length8(data, pos + n1)
        start = pos + n1 + n2
        return data[start:start + byte_len].decode("utf-8")
    char_len, n = _decode_axml_length16(data, pos)
    start = pos + n
    return data[start:start + char_len * 2].decode("utf-16le")


def patch_main_activity_show_when_locked(data: bytes):
    """Repurpose MainActivity's boolean supportsPictureInPicture slot as showWhenLocked.

    The upstream manifest already stores supportsPictureInPicture=true on
    dev.cobalt.app.MainActivity. Reusing that boolean attribute avoids
    decompiling/rebuilding the APK: only the string-pool entry and Android
    framework resource-map id change, while all binary XML offsets stay fixed.
    TizenSub+ intentionally gives up PiP so the restricted app can remain
    visible when Cast wakes a TV whose Google-TV reauth screen is showing.
    """
    if not is_binary_axml(data):
        return data, 0

    root_header_size = struct.unpack_from("<H", data, 2)[0]
    root_size = struct.unpack_from("<I", data, 4)[0]
    if root_size > len(data) or root_header_size < 8:
        raise ValueError("Malformed binary AndroidManifest.xml root chunk")

    pool_off = None
    resource_map_off = None
    off = root_header_size
    while off + 8 <= root_size:
        chunk_type, header_size, chunk_size = struct.unpack_from("<HHI", data, off)
        if chunk_size < header_size or chunk_size < 8 or off + chunk_size > root_size:
            raise ValueError("Malformed AndroidManifest.xml child chunk")
        if chunk_type == AXML_STRING_POOL_TYPE and pool_off is None:
            pool_off = off
        elif chunk_type == AXML_RESOURCE_MAP_TYPE and resource_map_off is None:
            resource_map_off = off
        off += chunk_size

    if pool_off is None or resource_map_off is None:
        raise ValueError("Binary AndroidManifest.xml missing string pool/resource map")

    _, pool_header_size, pool_size = struct.unpack_from("<HHI", data, pool_off)
    string_count, style_count, flags, strings_start, styles_start = struct.unpack_from(
        "<IIIII", data, pool_off + 8
    )
    offsets_base = pool_off + pool_header_size
    offsets = [
        struct.unpack_from("<I", data, offsets_base + i * 4)[0]
        for i in range(string_count)
    ]
    names = [
        _read_axml_string(data, pool_off, strings_start, flags, rel)
        for rel in offsets
    ]
    try:
        pip_index = names.index("supportsPictureInPicture")
    except ValueError:
        if "showWhenLocked" in names:
            return data, 0
        raise ValueError("Upstream binary manifest no longer contains supportsPictureInPicture")
    if "dev.cobalt.app.MainActivity" not in names:
        raise ValueError("Upstream binary manifest no longer contains dev.cobalt.app.MainActivity")
    if "showWhenLocked" in names:
        raise ValueError("Unexpected pre-existing showWhenLocked string in upstream manifest")

    strings_data_end = styles_start if styles_start else pool_size
    current_rel = offsets[pip_index]
    later = [x for x in offsets if x > current_rel]
    slot_end_rel = min(later) if later else strings_data_end - strings_start
    slot_size = slot_end_rel - current_rel
    slot_pos = pool_off + strings_start + current_rel

    new_name = "showWhenLocked"
    if flags & AXML_UTF8_FLAG:
        encoded = new_name.encode("utf-8")
        if len(encoded) >= 0x80:
            raise ValueError("showWhenLocked unexpectedly needs extended UTF-8 AXML length")
        replacement = bytes((len(new_name), len(encoded))) + encoded + b"\x00"
    else:
        if len(new_name) >= 0x8000:
            raise ValueError("showWhenLocked unexpectedly needs extended UTF-16 AXML length")
        replacement = struct.pack("<H", len(new_name)) + new_name.encode("utf-16le") + b"\x00\x00"
    if len(replacement) > slot_size:
        raise ValueError("showWhenLocked does not fit supportsPictureInPicture string-pool slot")

    out = bytearray(data)
    out[slot_pos:slot_pos + slot_size] = replacement + b"\x00" * (slot_size - len(replacement))
    # The pool was sorted by its old text, so clear SORTED after renaming one entry.
    struct.pack_into("<I", out, pool_off + 16, flags & ~AXML_SORTED_FLAG)

    _, map_header_size, map_size = struct.unpack_from("<HHI", out, resource_map_off)
    map_count = (map_size - map_header_size) // 4
    if pip_index >= map_count:
        raise ValueError("supportsPictureInPicture string has no Android resource-map entry")
    map_pos = resource_map_off + map_header_size + pip_index * 4
    old_id = struct.unpack_from("<I", out, map_pos)[0]
    if old_id != ANDROID_ATTR_SUPPORTS_PIP:
        raise ValueError(
            f"supportsPictureInPicture resource id changed: 0x{old_id:08x}"
        )
    struct.pack_into("<I", out, map_pos, ANDROID_ATTR_SHOW_WHEN_LOCKED)
    return bytes(out), 1
'''

anchor = "\n\ndef re_sign_dex(data: bytes) -> bytes:\n"
if "def patch_main_activity_show_when_locked" not in s:
    if anchor not in s:
        raise SystemExit("re_sign_dex anchor missing")
    s = s.replace(anchor, "\n\n" + insert.strip() + anchor, 1)

old_counts = '''        "evergreen_update_urls_disabled": 0,
    }'''
new_counts = '''        "evergreen_update_urls_disabled": 0,
        "main_activity_show_when_locked": 0,
    }'''
if old_counts in s:
    s = s.replace(old_counts, new_counts, 1)

hook_anchor = '''            counts["label_ascii"] += c8
            counts["label_utf16"] += c16
'''
hook = '''            counts["label_ascii"] += c8
            counts["label_utf16"] += c16

            if info.filename == "AndroidManifest.xml":
                binary_manifest = is_binary_axml(data)
                data, manifest_count = patch_main_activity_show_when_locked(data)
                counts["main_activity_show_when_locked"] += manifest_count
                if binary_manifest and manifest_count != 1:
                    raise RuntimeError(
                        "Expected exactly one MainActivity showWhenLocked manifest patch"
                    )
'''
if "binary_manifest = is_binary_axml(data)" not in s:
    if hook_anchor not in s:
        raise SystemExit("label hook anchor missing")
    s = s.replace(hook_anchor, hook, 1)

path.write_text(s, encoding="utf-8")
print("patched", path)
