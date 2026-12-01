"""Append two narrow manifest declarations without recompiling any resource.

All original XML chunks are retained byte-for-byte except the string pool,
whose existing indexes and encoded strings remain unchanged. Only a RUN_COMMAND
uses-permission and a com.termux package child of the existing queries are added.
"""
import hashlib
import struct

U32_NONE = 0xffffffff
PERMISSION = "com.termux.permission.RUN_COMMAND"
PACKAGE = "com.termux"
ANDROID_NS = "http://schemas.android.com/apk/res/android"


def chunks(data):
    kind, header, total = struct.unpack_from("<HHI", data)
    if kind != 3 or header != 8 or total != len(data):
        raise ValueError("unexpected_binary_xml_header")
    result = []
    at = header
    while at < total:
        kind, size, length = struct.unpack_from("<HHI", data, at)
        if size < 8 or length < size or length % 4 or at + length > total:
            raise ValueError("invalid_xml_chunk")
        result.append(data[at:at+length])
        at += length
    if at != total:
        raise ValueError("truncated_binary_xml")
    return result


def _length(data, at, utf8):
    if utf8:
        first = data[at]
        if first & 0x80:
            return ((first & 0x7f) << 8) | data[at+1], at+2
        return first, at+1
    first = struct.unpack_from("<H", data, at)[0]
    if first & 0x8000:
        return ((first & 0x7fff) << 16) | struct.unpack_from("<H", data, at+2)[0], at+4
    return first, at+2


def pool_strings(pool):
    kind, header, total, count, styles, flags, start, style_start = struct.unpack_from("<HH6I", pool)
    if kind != 1 or header != 28 or total != len(pool):
        raise ValueError("unexpected_string_pool")
    result = []
    for i in range(count):
        at = start + struct.unpack_from("<I", pool, header+i*4)[0]
        length, at = _length(pool, at, bool(flags & 0x100))
        if flags & 0x100:
            byte_length, at = _length(pool, at, True)
            text = pool[at:at+byte_length].decode("utf-8")
        else:
            text = pool[at:at+length*2].decode("utf-16le")
        result.append(text)
    return result


def append_strings(pool, additions):
    kind, header, total, count, styles, flags, start, style_start = struct.unpack_from("<HH6I", pool)
    existing = pool_strings(pool)
    if any(s in existing for s in additions) or len(set(additions)) != len(additions):
        raise ValueError("manifest_addition_already_present")
    if flags & 1:
        raise ValueError("sorted_string_pool_not_supported_by_exact_patch")
    offsets = pool[header:header+count*4]
    style_offsets = pool[header+count*4:start]
    if len(style_offsets) != styles*4:
        raise ValueError("unexpected_string_pool_offsets")
    original_strings = pool[start:style_start or total]
    original_styles = pool[style_start:] if style_start else b""
    extra = b""
    new_offsets = b""
    for value in additions:
        new_offsets += struct.pack("<I", len(original_strings)+len(extra))
        raw = value.encode("utf-8" if flags & 0x100 else "utf-16le")
        # Both fixed declarations fit a one-byte UTF-8 length / one-short UTF-16 length.
        if len(value) >= 0x80 or len(raw) >= 0x80:
            raise ValueError("unexpected_long_declaration")
        extra += (bytes((len(value),len(raw))) + raw + b"\0") if flags & 0x100 else struct.pack("<H",len(value)) + raw + b"\0\0"
    strings = original_strings + extra
    strings += b"\0" * (-len(strings) % 4)
    new_start = start + len(additions)*4
    new_style_start = new_start + len(strings) if style_start else 0
    body = offsets + new_offsets + style_offsets + strings + original_styles
    result = struct.pack("<HH6I",kind,header,header+len(body),count+len(additions),styles,flags,new_start,new_style_start) + body
    if pool_strings(result) != existing + additions:
        raise ValueError("string_pool_readback_failed")
    return result


def tag_name(chunk, strings):
    kind = struct.unpack_from("<H", chunk)[0]
    return strings[struct.unpack_from("<I", chunk, 20)[0]] if kind in (0x102, 0x103) else None


def one_name_value(chunk, strings):
    kind, header = struct.unpack_from("<HH", chunk)
    if kind != 0x102 or header != 16:
        raise ValueError("unexpected_element_template")
    start, size, count = struct.unpack_from("<3H", chunk, 24)
    if size != 20 or count != 1:
        raise ValueError("unexpected_template_attributes")
    offset = 16+start
    ns,name,raw,value_size,zero,typ,value = struct.unpack_from("<IIIHBBI", chunk, offset)
    if strings[ns] != ANDROID_NS or strings[name] != "name" or typ != 3 or raw != value or value_size != 8 or zero:
        raise ValueError("unexpected_name_attribute")
    return offset, value


def clone_named_element(start, end, strings, replacement_index):
    offset,_ = one_name_value(start, strings)
    result = bytearray(start)
    struct.pack_into("<I", result, offset+8, replacement_index)
    struct.pack_into("<I", result, offset+16, replacement_index)
    return bytes(result), end


def patch_manifest(data):
    original = chunks(data)
    if sum(struct.unpack_from("<H", c)[0] == 1 for c in original) != 1:
        raise ValueError("unexpected_pool_count")
    pool_index = next(i for i,c in enumerate(original) if struct.unpack_from("<H",c)[0] == 1)
    strings = pool_strings(original[pool_index])
    if PERMISSION in strings or PACKAGE in strings:
        raise ValueError("keeper_declarations_already_present")
    stack=[]; permission=None; package=None; query_end=None; application_start=None
    for i,c in enumerate(original):
        kind=struct.unpack_from("<H",c)[0]; name=tag_name(c,strings)
        if kind == 0x102:
            if name == "uses-permission" and stack == ["manifest"] and permission is None:
                permission=i
            if name == "package" and stack == ["manifest","queries"]:
                if package is not None: raise ValueError("multiple_query_templates")
                package=i
            if name == "application" and stack == ["manifest"]:
                application_start=i
            stack.append(name)
        elif kind == 0x103:
            if not stack or stack.pop()!=name: raise ValueError("unbalanced_xml")
            if name == "queries":
                if query_end is not None: raise ValueError("multiple_queries")
                query_end=i
    if stack or None in (permission,package,query_end,application_start):
        raise ValueError("missing_exact_manifest_templates")
    for idx in (permission,package):
        if struct.unpack_from("<H", original[idx+1])[0] != 0x103 or tag_name(original[idx],strings)!=tag_name(original[idx+1],strings):
            raise ValueError("nonempty_template")
    permission_chunks=clone_named_element(original[permission],original[permission+1],strings,len(strings))
    query_chunks=clone_named_element(original[package],original[package+1],strings,len(strings)+1)
    result=[]; added=[]
    for i,c in enumerate(original):
        insertion = query_chunks if i==query_end else permission_chunks if i==application_start else ()
        for new_chunk in insertion:
            added.append(len(result)); result.append(new_chunk)
        result.append(append_strings(c,[PERMISSION,PACKAGE]) if i==pool_index else c)
    payload=b"".join(result)
    patched=struct.pack("<HHI",3,8,len(payload)+8)+payload
    readback=chunks(patched)
    recovered=[c for i,c in enumerate(readback) if i not in added]
    recovered[pool_index]=original[pool_index]
    if recovered != original:
        raise ValueError("original_manifest_chunks_changed")
    return patched, {"added_permission":PERMISSION,"added_query_package":PACKAGE,
        "added_xml_chunks":len(added),"preserved_original_xml_chunks":len(original)-1,
        "all_original_string_indexes_preserved":True,
        "original_sha256":hashlib.sha256(data).hexdigest(),
        "candidate_sha256":hashlib.sha256(patched).hexdigest()}
