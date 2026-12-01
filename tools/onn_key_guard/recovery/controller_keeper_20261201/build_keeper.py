#!/usr/bin/env python3
"""Selectively add controller liveness maintenance to the exact current APK.

Rebuilding the complete older Java source is intentionally unsupported. Two
existing method bodies gain a call; every other original method/class header
and every unrelated archive payload is verified unchanged after assembly.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"morning_window_20261118"))
from dex_tools import canonical, class_header, dex_integrity, methods, replace_once
from patch_manifest import patch_manifest

BASE_APK="6d26fed0fd59a22a8a6216f5525ed04bf0013de32f78a1005da7471ef6c1fc1d"
BASE_DEX="8968bfd169082c3c0f766477f9a22584f1e3fbc103b2950c5ed61c5355e4d2da"
HOOKS={
    ("dev/yossi/onnkeyguard/KeyGuardService.smali","onServiceConnected()V"):
        "151242a05bcb342f86b6a5b2b0e65eff7260ce5ae69107d96e8b890a279e518f",
    ("dev/yossi/onnkeyguard/PolicyRuntime$2.smali","run()V"):
        "71dfaf1272f8b597106497cb5ee58b835049d1dc947927e58317c4292cfebf16",
}
HELPER="dev/yossi/onnkeyguard/ControllerKeeper.smali"


def digest(data):return hashlib.sha256(data).hexdigest()


def execute(command,timeout=60):
    subprocess.run(list(map(str,command)),check=True,timeout=timeout)


def smali(args,command,*parameters):
    main="org.jf.baksmali.Main" if command=="disassemble" else "org.jf.smali.Main"
    execute([args.java,"-XX:-UsePerfData","-cp",args.smali_classpath_file.read_text().strip(),main,command,*parameters])


def patch_hook(path,signature,body):
    if digest(canonical(body).encode())!=HOOKS[(str(path),signature)]:
        raise ValueError("wrong_installed_hook:"+str(path)+":"+signature)
    if signature=="onServiceConnected()V":
        anchor="    invoke-super {p0}, Landroid/accessibilityservice/AccessibilityService;->onServiceConnected()V"
        return replace_once(body,anchor,anchor+"\n\n    invoke-static {p0}, Ldev/yossi/onnkeyguard/ControllerKeeper;->connect(Landroid/content/Context;)V")
    if signature=="run()V":
        anchor="    invoke-static {}, Ljava/lang/System;->currentTimeMillis()J"
        if body.count(anchor)!=2 or "->access$400(Ldev/yossi/onnkeyguard/PolicyRuntime;J)V" not in body:
            raise ValueError("unexpected_expiry_tick")
        # The first wall-clock read is after the existing ATTACHED early return.
        # The no-argument/no-result helper preserves all live registers.
        return body.replace(anchor,"    invoke-static {}, Ldev/yossi/onnkeyguard/ControllerKeeper;->pulse()V\n\n"+anchor,1)
    raise ValueError("unknown_hook")


def build(args):
    if digest(args.base.read_bytes())!=BASE_APK:raise ValueError("wrong_installed_apk")
    out=args.output.resolve()
    if out.exists() and any(out.iterdir()):raise ValueError("output_must_be_empty")
    out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(args.base) as z:
        if len(z.namelist())!=len(set(z.namelist())):raise ValueError("duplicate_archive_entry")
        original_dex=z.read("classes.dex"); original_manifest=z.read("AndroidManifest.xml")
    if digest(original_dex)!=BASE_DEX:raise ValueError("wrong_installed_dex")
    dex_integrity(original_dex)
    (out/"original.dex").write_bytes(original_dex)
    original=out/"original-smali";candidate=out/"candidate-smali";readback=out/"readback-smali"
    smali(args,"disassemble",out/"original.dex","-o",original)
    shutil.copytree(original,candidate)
    replacements={}
    for (relative,signature),expected_hash in HOOKS.items():
        path=Path(relative);source=(original/path).read_text();body=methods(source)[signature]
        changed=patch_hook(path,signature,body); replacements[(relative,signature)]=changed
        (candidate/path).write_text(replace_once(source,body,changed))
    compiled=out/"helper-classes";compiled.mkdir()
    execute([args.javac,"-source","8","-target","8","-cp",args.android_jar,"-d",compiled,
        HERE/"src/dev/yossi/onnkeyguard/ControllerKeeper.java"])
    helper_dex=out/"helper-dex";helper_dex.mkdir()
    execute([args.d8,"--min-api","26","--lib",args.android_jar,"--output",helper_dex,
        compiled/"dev/yossi/onnkeyguard/ControllerKeeper.class"])
    helper_smali=out/"helper-smali"
    smali(args,"disassemble",helper_dex/"classes.dex","-o",helper_smali)
    helper_files={p.relative_to(helper_smali) for p in helper_smali.rglob("*.smali")}
    if helper_files!={Path(HELPER)}:raise ValueError("unexpected_helper_classes")
    if (original/HELPER).exists():raise ValueError("helper_already_present")
    shutil.copy2(helper_smali/HELPER,candidate/HELPER)
    smali(args,"assemble",candidate,"-o",out/"classes.dex")
    candidate_dex=(out/"classes.dex").read_bytes();integrity=dex_integrity(candidate_dex)
    if candidate_dex[:8]!=original_dex[:8]:raise ValueError("dex_version_changed")
    smali(args,"disassemble",out/"classes.dex","-o",readback)
    original_files={p.relative_to(original) for p in original.rglob("*.smali")}
    if {p.relative_to(readback) for p in readback.rglob("*.smali")}!=original_files|helper_files:
        raise ValueError("unexpected_class_inventory")
    retained=0
    for path in sorted(original_files):
        before=(original/path).read_text();after=(readback/path).read_text()
        if class_header(before)!=class_header(after):raise ValueError("original_class_header_changed:"+str(path))
        left,right=methods(before),methods(after)
        if left.keys()!=right.keys():raise ValueError("original_method_inventory_changed:"+str(path))
        for signature,body in left.items():
            expected=replacements.get((str(path),signature),body)
            if canonical(expected)!=canonical(right[signature]):
                raise ValueError("unexpected_method_change:"+str(path)+":"+signature)
            if (str(path),signature) not in replacements:retained+=1
    if canonical((readback/HELPER).read_text())!=canonical((helper_smali/HELPER).read_text()):
        raise ValueError("helper_bytecode_readback_changed")
    candidate_manifest,manifest_receipt=patch_manifest(original_manifest)
    unsigned=out/"OnnKeyGuard-controller-keeper-unsigned.apk";payloads={};removed=[]
    with zipfile.ZipFile(args.base) as old,zipfile.ZipFile(unsigned,"w") as new:
        for info in old.infolist():
            if info.filename in ("META-INF/ANDROIDD.SF","META-INF/ANDROIDD.RSA","META-INF/MANIFEST.MF"):
                removed.append(info.filename);continue
            before=old.read(info.filename)
            payload=candidate_dex if info.filename=="classes.dex" else candidate_manifest if info.filename=="AndroidManifest.xml" else before
            new.writestr(copy.copy(info),payload)
            payloads[info.filename]={"sha256":digest(payload),"unchanged":payload==before}
    with zipfile.ZipFile(unsigned) as z:
        if set(z.namelist())!=set(payloads):raise ValueError("archive_inventory_changed")
        for name,receipt in payloads.items():
            if digest(z.read(name))!=receipt["sha256"]:raise ValueError("payload_readback:"+name)
        if z.read("assets/player.sha256").strip().decode()!=digest(z.read("assets/player.js")):
            raise ValueError("player_integrity_mismatch")
    if args.aapt2:
        result=subprocess.run([str(args.aapt2),"dump","xmltree",str(unsigned),"--file","AndroidManifest.xml"],check=True,timeout=20,text=True,capture_output=True)
        (out/"manifest-readback.txt").write_text(result.stdout)
        if result.stdout.count('="com.termux.permission.RUN_COMMAND"')!=1 or result.stdout.count('="com.termux"')!=1:
            raise ValueError("independent_manifest_readback_failed")
    toolpaths=args.smali_classpath_file.read_text().strip().split(":")
    report={"schema":1,"base_apk_sha256":BASE_APK,"base_dex_sha256":BASE_DEX,
        "unsigned_apk":str(unsigned),"unsigned_sha256":digest(unsigned.read_bytes()),"unsigned_bytes":unsigned.stat().st_size,
        "candidate_dex":integrity,"original_class_count":len(original_files),"added_classes":[HELPER],
        "changed_existing_methods":[f"{p}:{s}" for p,s in HOOKS],"original_method_hashes":{f"{p}:{s}":h for (p,s),h in HOOKS.items()},
        "retained_original_methods_verified":retained,"all_other_original_bytecode_unchanged":True,
        "manifest":manifest_receipt,"payloads":payloads,"removed_signature_entries":removed,
        "unrelated_payloads_unchanged":all(v["unchanged"] for n,v in payloads.items() if n not in ("classes.dex","AndroidManifest.xml")),
        "smali_tool_jars":{Path(p).name:digest(Path(p).read_bytes()) for p in toolpaths},
        "source_sha256":digest((HERE/"src/dev/yossi/onnkeyguard/ControllerKeeper.java").read_bytes()),
        "builder_sha256":digest(Path(__file__).read_bytes()),"signed":False,"installed":False,
        "readiness_boundary":"process ensure only; existing native proof and session admission unchanged"}
    (out/"invariants.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:report[k] for k in ("unsigned_apk","unsigned_sha256","unsigned_bytes","retained_original_methods_verified","changed_existing_methods")},indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("base","smali-classpath-file","output","java","javac","android-jar","d8"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--aapt2",type=Path)
    build(p.parse_args())
