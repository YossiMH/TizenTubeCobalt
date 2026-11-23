"""Bounded installed-controller test. It never starts media or sends Android keys.

The protected test-session API grants at most twelve seconds of physical input
restriction. A zero-key uinput fixture supplies real phone attachment/removal.
An authenticated synthetic policy Power event checks release without powering
off the television. This does not establish actual handset-button behavior.
"""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time
import uuid


def require(value, code):
    if not value:
        raise RuntimeError(code)


def read_marker(process, marker, timeout):
    deadline = time.monotonic() + timeout
    pending = b""
    while time.monotonic() < deadline and len(pending) < 128:
        ready, _, _ = select.select([process.stdout], [], [], max(0, deadline - time.monotonic()))
        if not ready:
            return False
        chunk = os.read(process.stdout.fileno(), 128)
        if not chunk:
            return False
        pending += chunk
        if b"\n" in pending:
            return pending.split(b"\n", 1)[0] == marker
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controller-root", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--fixture", required=True)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--serial", default="emulator-5554")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--allow-bounded-grab", action="store_true")
    args = parser.parse_args()
    require(args.allow_bounded_grab, "explicit_bounded_grab_flag_required")
    sys.path.insert(0, str(args.controller_root))
    from onn_session_policy.adapters import SessionClient, broadcast_json, read_token
    from onn_session_policy.controller import control_request
    client = SessionClient(read_token(args.state_dir / "controller.token"))
    prefix = [args.adb, "-s", args.serial, "shell"]
    report = {"schema": 1, "test": "installed_lockout_phone_lifecycle", "checks": [],
              "android_keys_sent": 0, "synthetic_policy_event": "phone_power_down_up",
              "actual_handset_input_observed": False, "started_wall_ms": time.time_ns() // 1000000}
    run_id = "lockout-check-" + str(uuid.uuid4())
    fixture = None
    started = False

    def status():
        return client._request("GET", "/status")

    def running():
        return asyncio.run(control_request(args.state_dir, "status"))

    def admin(command, **extras):
        argv = prefix + ["am", "broadcast", "-a", "dev.yossi.onnkeyguard.POLICY_ADMIN",
                         "-n", "dev.yossi.onnkeyguard/.PolicyAdminReceiver", "--es", "command", command]
        for key, value in extras.items():
            argv += ["--ei" if type(value) is int else "--es", key, str(value)]
        result = subprocess.run(argv, capture_output=True, text=True, timeout=5, check=True)
        return broadcast_json(result.stdout)

    def check(name, condition, **details):
        require(condition, name)
        report["checks"].append({"check": name, "result": "pass", **details})

    def wait(name, condition, seconds=4):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            result = condition()
            if result:
                check(name, True)
                return result
            time.sleep(0.1)
        raise RuntimeError(name + "_timeout")

    def protected(suspended=False, after_generation=None):
        app, process = status(), running()
        valid = (app.get("session", {}).get("id") == run_id and
                 app["session"].get("phase") == "active" and
                 process.get("native_lease") == "armed" and
                 bool(process.get("native_physical_grabs")))
        if suspended:
            valid = valid and process.get("recovery_suspended") is True
        if after_generation is not None:
            generation = process.get("native_topology_generation")
            valid = valid and type(generation) is int and generation > after_generation
        return process if valid else None

    def summary(app, process):
        session = app.get("session", {})
        expires_at = session.get("expires_at_ms")
        return {"session_phase": session.get("phase"),
                "session_mode": app.get("session_mode"), "readiness": app.get("readiness"),
                "session_remaining_ms": (expires_at - time.time_ns() // 1000000
                                         if type(expires_at) is int else None),
                "rollout": app.get("rollout"), "input_observer_status": app.get("input_observer_status"),
                "native_lease": process.get("native_lease"),
                "native_physical_grabs": process.get("native_physical_grabs"),
                "native_topology_generation": process.get("native_topology_generation"),
                "recovery_suspended": process.get("recovery_suspended"),
                "recovery_in_progress": process.get("recovery_in_progress")}

    try:
        initial, process = status(), running()
        check("no_existing_protected_episode", initial.get("session", {}).get("phase")
              not in ("active", "phone_paused"))
        check("no_existing_morning_window", (initial.get("school_banner") or {}).get("phase")
              not in ("starting", "waiting", "active", "awaiting_observer"))
        check("live_input_observer", initial.get("input_observer_status") == "live")
        check("controller_idle", process.get("native_lease") == "disarmed"
              and process.get("recovery_in_progress") is False)
        report["initial"] = summary(initial, process)
        begin = admin("test_session", run_generation=run_id, video_id="EP2tuoBV184", duration_seconds=12)
        started = begin.get("session", {}).get("id") == run_id
        check("bounded_session_admitted", started and begin.get("session_mode") == "test"
              and 0 < begin["session"]["expires_at_ms"] - time.time_ns() // 1000000 <= 12000)
        before_attach = wait("physical_grab_before_phone_attachment", protected)
        before_generation = before_attach.get("native_topology_generation")
        check("native_topology_generation_available", type(before_generation) is int and before_generation >= 0)
        report["before_attachment"] = summary(status(), before_attach)
        check("owned_volume_bridge_does_not_advance_topology",
              before_generation == process.get("native_topology_generation"),
              initial_generation=process.get("native_topology_generation"),
              armed_generation=before_generation)
        fixture = subprocess.Popen(prefix + ["-T", args.fixture], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        require(read_marker(fixture, b"created_no_keys", 2), "phone_fixture_not_created")
        after_attach = wait("physical_grab_survives_phone_attachment",
                            lambda: protected(True, before_generation), seconds=2)
        report["after_attachment"] = summary(status(), after_attach)
        fixture.stdin.write(b"\n")
        fixture.stdin.flush()
        output, _ = fixture.communicate(timeout=3)
        require(fixture.returncode == 0 and b"destroyed_no_keys" in output, "phone_fixture_cleanup_failed")
        time.sleep(0.3)
        after_remove = wait("physical_grab_survives_phone_removal",
                            lambda: protected(True, after_attach["native_topology_generation"]), seconds=2)
        report["after_removal"] = summary(status(), after_remove)
        check("automatic_recovery_remains_suspended", after_remove.get("recovery_suspended") is True
              and after_remove.get("recovery_in_progress") is False)
        hold_path = args.state_dir / "recovery-hold.json"
        info = hold_path.stat()
        check("recovery_hold_private_and_bounded", info.st_size <= 512 and info.st_mode & 0o777 == 0o600)
        report["recovery_hold_sha256"] = hashlib.sha256(hold_path.read_bytes()).hexdigest()
        for value in (1, 0):
            client._request("POST", "/event", {"type": "phone_key", "linux_code": 116,
                                                "value": value, "wall_ms": time.time_ns() // 1000000})
        asyncio.run(control_request(args.state_dir, "refresh"))
        wait("parent_policy_event_stops_session", lambda: status().get("session", {}).get("phase") == "phone_stopped")
        wait("native_grab_released_after_parent_event", lambda: running().get("native_lease") == "disarmed")
        check("no_physical_grabs_after_release", not running().get("native_physical_grabs"))
        final_app = status()
        check("scheduled_readiness_restored_after_test",
              final_app.get("session_mode") == "scheduled" and final_app.get("readiness") == "enabled")
        report["result"] = "pass"
    except BaseException as error:
        report["result"] = "fail"
        report["failure"] = str(error) if type(error) is RuntimeError else type(error).__name__
    finally:
        if fixture is not None:
            try:
                if fixture.poll() is None:
                    if fixture.stdin is not None:
                        if not fixture.stdin.closed:
                            fixture.stdin.close()
                        fixture.stdin = None
                    try:
                        fixture.communicate(timeout=4)
                    except subprocess.TimeoutExpired:
                        fixture.terminate()
                        try:
                            fixture.communicate(timeout=2)
                        except subprocess.TimeoutExpired:
                            fixture.kill()
                            fixture.communicate(timeout=2)
            except Exception as error:
                report["fixture_cleanup_failure"] = type(error).__name__
                report["result"] = "fail"
            report["fixture_exit_code"] = fixture.returncode
        try:
            app = status()
            if started and app.get("session", {}).get("id") == run_id and app["session"].get("phase") in ("active", "phone_paused"):
                admin("override")
                asyncio.run(control_request(args.state_dir, "refresh"))
                wait("cleanup_released_own_test", lambda: running().get("native_lease") == "disarmed")
            report["final"] = summary(status(), running())
        except Exception as error:
            report["cleanup_failure"] = type(error).__name__
            report["result"] = "fail"
        report["finished_wall_ms"] = time.time_ns() // 1000000
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n")
        os.chmod(args.report, 0o600)
    print(json.dumps(report))
    return 0 if report.get("result") == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
