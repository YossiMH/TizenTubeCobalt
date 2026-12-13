"""Locally build the family helper from its verified signed v12 base.

No install, release, account access or signing. Requires an existing JDK8,
Android SDK 32 android.jar, D8 (tested 1.5.13), and the Android command-line
tools' smali 3.0.3/Guava/JCommander jars on SMALI_CP. All paths are inputs.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

BASE = "f6c7a49d7c259867a251f881b62eb1ceafe13ff2f30c2a698f5c372fb0829ce9"
DEX = "94c18f1d212238182283f8280463ae142f80315d63374e2d38559022b0c6d640"
HERE = Path(__file__).resolve().parent
PKG = "dev/yossi/morningsesame/"
NEW = PKG + "ColdWakeDispatch.smali"
ALARM = PKG + "AlarmReceiver.smali"
BEGIN = "RunCoordinator;->begin(Landroid/content/Context;Ljava/lang/String;)Ljava/lang/String;"
REQUEST = "StartupAuthenticationCoordinator;->request(Landroid/content/Context;Ljava/lang/String;Ljava/lang/Runnable;Ljava/lang/Runnable;)V"
STUBS = """package dev.yossi.morningsesame;
import android.content.Context;
final class RunCoordinator {
 static native String begin(Context c, String s);
 static native boolean isActive(Context c, String id);
 static native boolean checkpoint(Context c, String id);
 static native long startupDeadlineWall(Context c, String id);
 static native void finish(Context c, String id, String outcome, String reason);
}
final class StartupAuthenticationCoordinator {
 static native void request(Context c, String id, Runnable accepted, Runnable done);
}
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*args):
    subprocess.run(list(map(str, args)), check=True)


def build(out):
    env = os.environ
    base = Path(env["ONN_BASE"])
    if sha(base.read_bytes()) != BASE:
        raise ValueError("unexpected helper version")
    with zipfile.ZipFile(base) as z:
        original = z.read("classes.dex")
    if sha(original) != DEX:
        raise ValueError("unexpected dex version")
    out.mkdir(exist_ok=False)
    (out / "base.dex").write_bytes(original)
    java = [env["ONN_JAVA"], "-XX:ActiveProcessorCount=1", "-Xmx192m", "-cp"]
    javac = [env["ONN_JAVAC"], "-J-XX:ActiveProcessorCount=1", "-J-Xmx160m", "-d", out]
    sdk, smali = env["ONN_ANDROID"], env["SMALI_CP"]
    (out / "Stubs.java").write_text(STUBS, encoding="utf-8")
    run(*javac, "-cp", sdk, HERE / "ColdWakeDispatch.java", out / "Stubs.java")
    run(*javac, "-cp", smali, HERE / "LinkColdWake.java")
    addon = out / "extra"
    addon.mkdir()
    run(*java, env["ONN_D8"], "com.android.tools.r8.D8", "--min-api", "26",
        "--output", addon, out / PKG / "ColdWakeDispatch.class")
    patched = out / "classes.dex"
    run(*java, smali + os.pathsep + str(out), "LinkColdWake", out / "base.dex",
        addon / "classes.dex", patched)

    def inspect(path, label):
        dest = out / label
        run(*java, smali, "com.android.tools.smali.baksmali.Main", "disassemble",
            "-o", dest, path)
        return {f.relative_to(dest).as_posix(): f.read_text(encoding="utf-8")
                for f in dest.rglob("*.smali")}

    before = inspect(out / "base.dex", "before")
    after = inspect(patched, "after")
    extra = inspect(addon / "classes.dex", "addition")
    if len(before) != 85 or set(extra) != {NEW} or set(after) != set(before) | {NEW}:
        raise ValueError("bad class inventory")
    expected = {**before, **extra}
    for old in (BEGIN, REQUEST):
        source = expected[ALARM]
        if source.count(old) != 1:
            raise ValueError("unexpected call sites")
        expected[ALARM] = source.replace(old, "ColdWakeDispatch;->" + old.split("->")[1])
    errors = sorted(k for k in after if expected[k] != after[k])
    if errors:
        raise ValueError("independent disassembly mismatch: " + str(errors[:6]))

    unsigned = out / "MorningSesame-cold-unsigned.apk"
    retained = {}
    with zipfile.ZipFile(base) as src, zipfile.ZipFile(unsigned, "w") as dst:
        for item in src.infolist():
            if item.filename.startswith("META-INF/"):
                continue
            if item.filename == "classes.dex":
                data = patched.read_bytes()
            else:
                data = src.read(item)
                retained[item.filename] = sha(data)
            dst.writestr(item, data)
    with zipfile.ZipFile(unsigned) as src:
        if {n: sha(src.read(n)) for n in src.namelist()} != {
                **retained, "classes.dex": sha(patched.read_bytes())}:
            raise ValueError("zip readback mismatch")
    report = dict(base=BASE, base_dex=DEX, added=NEW, before=len(before),
                  after=len(after), retained=retained, changed_calls=2,
                  source=sha((HERE / "ColdWakeDispatch.java").read_bytes()),
                  apk=sha(unsigned.read_bytes()), installed=False, signed=False)
    (out / "receipt.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
