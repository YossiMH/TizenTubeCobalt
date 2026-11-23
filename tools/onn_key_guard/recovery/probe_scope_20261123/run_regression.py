#!/usr/bin/env python3
"""Run actual APK-derived runtime methods on the JVM with Android I/O fixtures only."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--android-jar", type=Path, required=True)
    parser.add_argument("--dex2jar-classpath-file", type=Path, required=True)
    parser.add_argument("--json-jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError("output_must_be_empty")
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.apk) as archive:
        dex = archive.read("classes.dex")
    dex_path = out / "classes.dex"
    dex_path.write_bytes(dex)
    runtime = out / "actual-runtime.jar"
    tool_classpath = args.dex2jar_classpath_file.read_text().strip()
    conversion = subprocess.run(["java", "-cp", tool_classpath,
        "com.googlecode.dex2jar.tools.Dex2jarCmd", "-n", "-f", "-o", str(runtime), str(dex_path)],
        check=True, text=True, capture_output=True, timeout=60)
    (out / "conversion.log").write_text(conversion.stdout + conversion.stderr)
    sources = sorted((Path(__file__).parent / "tests/src").rglob("*.java"))
    classes = out / "boundary-classes"
    classes.mkdir()
    jars = ":".join(map(str, (runtime, args.json_jar.resolve(), args.android_jar.resolve())))
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-Xlint:all", "-Werror", "-cp", jars, "-d", str(classes),
                    *map(str, sources)], check=True, timeout=30)
    result = subprocess.run(["java", "-ea", "-cp", str(classes) + ":" + jars,
        "dev.yossi.onnkeyguard.ProbeScopeRuntimeTest"], text=True, capture_output=True, timeout=30)
    (out / "result.txt").write_text(result.stdout + result.stderr)
    report = {"apk_sha256": digest(args.apk.read_bytes()), "dex_sha256": digest(dex),
        "runtime_jar_sha256": digest(runtime.read_bytes()), "exit_code": result.returncode,
        "boundary_sources": {str(p.relative_to(Path(__file__).parent)): digest(p.read_bytes()) for p in sources},
        "tool_jars": {Path(p).name: digest(Path(p).read_bytes()) for p in tool_classpath.split(":")},
        "android_jar_sha256": digest(args.android_jar.read_bytes()),
        "json_jar_sha256": digest(args.json_jar.read_bytes()),
        "scope": "Actual DEX-derived sync/persist/restore methods and pure policies; Android clock, preferences and renderer boundaries only"}
    (out / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(result.stdout + result.stderr, end="")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
