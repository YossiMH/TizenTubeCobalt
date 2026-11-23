#!/usr/bin/env python3
"""Retire finished administrative probe scope in one exact installed Guard method."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "morning_window_20261118"))
from dex_tools import canonical, class_header, dex_integrity, methods, replace_once

BASE_APK = "cab3f6c55786e56d7f7bf5c5cc3a5379bc71e5c6d5df0482d4647af851827b47"
BASE_DEX = "f6cda831ecbd6908f3d1565b6b79eba964cdc6eb88123a7c5be2a207c679012d"
TARGET = Path("dev/yossi/onnkeyguard/PolicyRuntime.smali")
METHOD = "syncSchoolBanner(J)V"
METHOD_SHA256 = "284f300ce3bbf29992310c6fe9e2858e65ce44080fda5722478f67e4d440f2a6"

# v0 is the existing canonical snapshot. v1/v2 are free locals here and are
# overwritten by the unchanged rollout/provenance gate immediately afterward.
# Dirtying the existing cache lets mode-only changes reach normal persistence.
RETIRE_SCOPE = """
    iget-object v1, p0, Ldev/yossi/onnkeyguard/PolicyRuntime;->sessionMode:Ldev/yossi/onnkeyguard/SessionMode;
    invoke-virtual {v1}, Ldev/yossi/onnkeyguard/SessionMode;->isBoundedProbe()Z
    move-result v1
    if-eqz v1, :probe_scope_ready
    iget-object v1, v0, Ldev/yossi/onnkeyguard/SesameSessionPolicy$Snapshot;->phase:Ldev/yossi/onnkeyguard/SesameSessionPolicy$Phase;
    sget-object v2, Ldev/yossi/onnkeyguard/SesameSessionPolicy$Phase;->ACTIVE:Ldev/yossi/onnkeyguard/SesameSessionPolicy$Phase;
    if-eq v1, v2, :probe_scope_ready
    sget-object v2, Ldev/yossi/onnkeyguard/SesameSessionPolicy$Phase;->PHONE_PAUSED:Ldev/yossi/onnkeyguard/SesameSessionPolicy$Phase;
    if-eq v1, v2, :probe_scope_ready
    sget-object v1, Ldev/yossi/onnkeyguard/SessionMode;->SCHEDULED:Ldev/yossi/onnkeyguard/SessionMode;
    iput-object v1, p0, Ldev/yossi/onnkeyguard/PolicyRuntime;->sessionMode:Ldev/yossi/onnkeyguard/SessionMode;
    const-string v1, ""
    iput-object v1, p0, Ldev/yossi/onnkeyguard/PolicyRuntime;->lastPersistedTransition:Ljava/lang/String;
    :probe_scope_ready
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def smali(classpath, command, *args):
    subprocess.run(["java", "-cp", classpath, "com.android.tools.smali." + command,
                    *map(str, args)], check=True, timeout=60)


def patch_method(original):
    if digest(original.encode()) != METHOD_SHA256:
        raise ValueError("unexpected_installed_sync_method")
    if original.count(".registers 8") != 1:
        raise ValueError("unexpected_register_allocation")
    anchor = "    move-result-object v0\n"
    return replace_once(original, anchor, anchor + "\n" + RETIRE_SCOPE)


def build(args):
    if digest(args.base.read_bytes()) != BASE_APK:
        raise ValueError("wrong_installed_apk")
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError("output_must_be_empty")
    output.mkdir(parents=True, exist_ok=True)
    classpath = args.smali_classpath_file.read_text().strip()
    with zipfile.ZipFile(args.base) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("duplicate_archive_entry")
        original_dex = archive.read("classes.dex")
    if digest(original_dex) != BASE_DEX:
        raise ValueError("wrong_installed_dex")
    dex_integrity(original_dex)
    (output / "original.dex").write_bytes(original_dex)
    original = output / "original-smali"
    merged = output / "candidate-smali"
    readback = output / "readback-smali"
    smali(classpath, "baksmali.Main", "disassemble", output / "original.dex", "-o", original)
    shutil.copytree(original, merged)
    source = (original / TARGET).read_text()
    old_method = methods(source)[METHOD]
    replacement = patch_method(old_method)
    (merged / TARGET).write_text(replace_once(source, old_method, replacement))
    smali(classpath, "smali.Main", "assemble", merged, "-o", output / "classes.dex")
    candidate_dex = (output / "classes.dex").read_bytes()
    integrity = dex_integrity(candidate_dex)
    if candidate_dex[:8] != original_dex[:8]:
        raise ValueError("dex_version_changed")
    smali(classpath, "baksmali.Main", "disassemble", output / "classes.dex", "-o", readback)
    original_files = {p.relative_to(original) for p in original.rglob("*.smali")}
    if {p.relative_to(readback) for p in readback.rglob("*.smali")} != original_files:
        raise ValueError("class_inventory_changed")
    retained = 0
    for path in sorted(original_files):
        before = (original / path).read_text()
        after = (readback / path).read_text()
        if class_header(before) != class_header(after):
            raise ValueError("class_header_changed:" + str(path))
        left, right = methods(before), methods(after)
        if set(left) != set(right):
            raise ValueError("method_inventory_changed:" + str(path))
        for signature, body in left.items():
            expected = replacement if path == TARGET and signature == METHOD else body
            if canonical(expected) != canonical(right[signature]):
                raise ValueError("unexpected_bytecode_change:" + str(path) + ":" + signature)
            if not (path == TARGET and signature == METHOD):
                retained += 1
    unsigned = output / "OnnKeyGuard-probe-scope-unsigned.apk"
    payloads = {}
    removed_signatures = []
    with zipfile.ZipFile(args.base) as source_archive, zipfile.ZipFile(unsigned, "w") as target_archive:
        for info in source_archive.infolist():
            if info.filename.startswith("META-INF/"):
                removed_signatures.append(info.filename)
                continue
            before = source_archive.read(info.filename)
            payload = candidate_dex if info.filename == "classes.dex" else before
            target_archive.writestr(copy.copy(info), payload)
            payloads[info.filename] = {"sha256": digest(payload),
                                      "unchanged": payload == before}
    with zipfile.ZipFile(unsigned) as check:
        if set(check.namelist()) != set(payloads):
            raise ValueError("payload_inventory_changed")
        for name, receipt in payloads.items():
            if digest(check.read(name)) != receipt["sha256"]:
                raise ValueError("payload_readback_mismatch:" + name)
        if check.read("assets/player.sha256").strip().decode("ascii") != digest(check.read("assets/player.js")):
            raise ValueError("player_integrity_mismatch")
        if any(name.startswith("META-INF/") for name in check.namelist()):
            raise ValueError("old_signatures_retained")
    report = {"schema": 1, "base_apk_sha256": BASE_APK, "base_dex_sha256": BASE_DEX,
              "unsigned_apk": str(unsigned), "unsigned_sha256": digest(unsigned.read_bytes()),
              "unsigned_bytes": unsigned.stat().st_size, "candidate_dex": integrity,
              "changed_method": "PolicyRuntime." + METHOD, "original_method_sha256": METHOD_SHA256,
              "candidate_method_canonical_sha256": digest(canonical(replacement).encode()),
              "retained_methods_verified": retained, "class_count": len(original_files),
              "all_other_bytecode_unchanged": True, "class_and_method_inventory_unchanged": True,
              "payloads": payloads, "removed_signature_entries": removed_signatures,
              "manifest_resources_player_and_media_payloads_unchanged": all(
                  v["unchanged"] for name, v in payloads.items() if name != "classes.dex"),
              "builder_sha256": digest(Path(__file__).read_bytes()),
              "smali_tool_jars": {Path(p).name: digest(Path(p).read_bytes()) for p in classpath.split(":")},
              "signed": False, "installed": False}
    (output / "invariants.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("unsigned_apk", "unsigned_sha256", "unsigned_bytes",
          "retained_methods_verified", "class_count", "changed_method")}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--smali-classpath-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args())
