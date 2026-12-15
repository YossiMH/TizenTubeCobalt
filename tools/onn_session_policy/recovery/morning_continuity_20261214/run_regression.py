#!/usr/bin/env python3
"""Compile/run the morning continuity candidate; does not contact any device."""
import argparse
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", default="java", help="existing Java executable")
    parser.add_argument("--javac", default="javac", help="existing compiler executable")
    parser.add_argument("--ecj", type=Path, help="optional already trusted portable Java compiler JAR")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    tools = here.parents[2]
    guard = tools / "onn_key_guard/src/dev/yossi/onnkeyguard"
    suites = ("MorningSafetyPolicyTest", "MorningContinuityTest", "MorningRebindTest")
    sources = [*(here / (name + ".java") for name in suites),
               *(here / p for p in ("MorningSafetyPolicy.java", "MorningContinuity.java",
                                     "MorningPrivateLedger.java", "MorningRebind.java")),
               guard / "RemoteIdentity.java", guard / "PhysicalKeyGate.java"]
    with tempfile.TemporaryDirectory(prefix="morning-continuity-test-") as tmp:
        compiler = [args.javac, "-source", "8", "-target", "8"]
        if args.ecj is not None:
            compiler = [args.java, "-Xmx96m", "-jar", str(args.ecj.resolve()), "-1.8"]
        subprocess.run([*compiler, "-encoding", "UTF-8", "-d", tmp, *map(str, sources)],
                       check=True, timeout=30)
        for suite in suites:
            subprocess.run([args.java, "-Xmx64m", "-ea", "-cp", tmp,
                            "dev.yossi.onnkeyguard." + suite], check=True, timeout=20)


if __name__ == "__main__":
    main()
