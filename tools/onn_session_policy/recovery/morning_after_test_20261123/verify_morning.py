"""Run one bounded, signed morning alarm after a completed diagnostic.

This changes TV playback and therefore requires --allow-playback-test. It uses
the helper's real SETUP/alarm path, the protected 165-second Guard grant, and a
180-second private controller grant. It never edits the durable recovery hold.
Use a new report path for every attempt. A failed or uncertain action is read
back or allowed to expire; the script never retries a mutation.
"""
import argparse
import asyncio
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


TERMINAL_BANNER = ("inactive", "dismissed", "expired", "skipped")
LIVE_EPISODE = ("active", "phone_paused")
TERMINAL_EPISODE = ("inactive", "completed", "phone_stopped")
TERMINAL_HELPER = ("success", "failed", "cancelled")
UUID = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
GUARD_SECONDS = 165
PRIVATE_SECONDS = 180


def now_ms():
    return time.time_ns() // 1_000_000


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controller-root", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--serial", default="emulator-5554")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--expected-hold-run-id", required=True)
    parser.add_argument("--expected-terminal-run-id", required=True,
                        help="The completed bounded test whose scheduled readiness is under test.")
    parser.add_argument("--allow-playback-test", action="store_true")
    parser.add_argument("--from-sleep", action="store_true",
                        help="Put the TV to sleep for this test and return it to sleep afterward.")
    args = parser.parse_args()
    require(args.allow_playback_test, "playback_test_authorization_required")
    sys.path.insert(0, str(args.controller_root))
    from onn_session_policy.adapters import SessionClient, broadcast_json, read_token
    from onn_session_policy.controller import control_request
    from onn_session_policy.media import CobaltMediaReader
    client = SessionClient(read_token(args.state_dir / "controller.token"))
    reader = CobaltMediaReader()
    prefix = [args.adb, "-s", args.serial, "shell"]
    report = {"schema": 1, "test": "signed_morning_after_terminal_diagnostic",
              "started_wall_ms": now_ms(), "checks": [], "observations": [],
              "from_sleep": args.from_sleep, "android_keycodes_sent": [], "result": "running"}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    hold_path = args.state_dir / "recovery-hold.json"
    hold_bytes = None
    original_helper_run = None
    original_session_id = original_banner_id = None
    scheduled = None
    owned = None
    attempts = {}
    parent_release = None
    original_alarm = None
    report["attempted_wall_ms"] = attempts

    def save():
        temporary = args.report.with_name(args.report.name + ".tmp")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, args.report)

    def check(name, condition, **details):
        require(condition, name)
        report["checks"].append({"check": name, "result": "pass", **details})
        save()

    def shell(*arguments):
        result = subprocess.run(prefix + list(arguments), text=True, capture_output=True,
                                timeout=8, check=True)
        return result.stdout

    def admin(command, **extras):
        argv = ["am", "broadcast", "-a", "dev.yossi.onnkeyguard.POLICY_ADMIN",
                "-n", "dev.yossi.onnkeyguard/.PolicyAdminReceiver", "--es", "command", command]
        for key, value in extras.items():
            flag = "--el" if key == "scheduled_wall_ms" else "--ei" if type(value) is int else "--es"
            argv.extend([flag, key, str(value)])
        value = broadcast_json(shell(*argv))
        if command == "override":
            # This existing command returns statusJson(), not an {ok: true} envelope.
            require(isinstance(value.get("session"), dict)
                    and isinstance(value.get("school_banner"), dict), "guard_override_status_missing")
        else:
            require(value.get("ok") is True, "guard_admin_declined_" + command)
        return value

    def control(command):
        return asyncio.run(control_request(args.state_dir, command))

    def app():
        return client._request("GET", "/status")

    def helper():
        output = shell("am", "broadcast", "-a", "dev.yossi.morningsesame.STATUS",
                       "-n", "dev.yossi.morningsesame/.DiagnosticsReceiver", "--es", "detail", "current")
        for candidate in (output, output.replace('\\"', '"')):
            for match in re.finditer(r"\{", candidate):
                try:
                    value, _ = json.JSONDecoder().raw_decode(candidate[match.start():])
                except ValueError:
                    continue
                if isinstance(value, dict) and value.get("schema") == 11:
                    return {key: value.get(key) for key in ("schema", "run_id", "started_at_ms",
                            "updated_at_ms", "phase", "video_id", "attempt", "outcome", "reason", "detail")}
        raise RuntimeError("helper_diagnostics_invalid")

    def alarms():
        output = shell("dumpsys", "alarm")
        return [int(value) for value in re.findall(
            r"RTC_WAKEUP #\d+: Alarm\{[^\n]*?type 0 origWhen (\d+) [^\n]*? dev\.yossi\.morningsesame\}", output)]

    def setup(delay=None):
        argv = ["am", "start", "-W", "-n", "dev.yossi.morningsesame/.WakeAndPlayActivity",
                "-a", "dev.yossi.morningsesame.SETUP"]
        if delay is not None:
            argv.extend(["--el", "test_delay_ms", str(delay)])
        output = shell(*argv)
        require("Status: ok" in output and "Error:" not in output, "helper_setup_failed")

    def summary(a, c):
        return {"wall_ms": now_ms(), "session": a.get("session"),
                "session_mode": a.get("session_mode"), "readiness": a.get("readiness"),
                "foreground_package": a.get("foreground_package"),
                "authentication": a.get("authentication"),
                "last_start_result": a.get("last_start_result"),
                "school_banner": a.get("school_banner"),
                "controller": {key: c.get(key) for key in ("session_id", "session_phase",
                    "native_lease", "native_physical_grabs", "native_health", "input_observer",
                    "phone_intent", "recovery_suspended", "recovery_in_progress", "diagnostic_recovery")}}

    def wait_for(predicate, seconds, reason):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            value = predicate()
            if value:
                return value
            time.sleep(0.2)
        raise RuntimeError(reason)

    def capture_owned(a):
        """Identify the signed Guard run even if private recovery never claims it."""
        nonlocal owned
        banner = a.get("school_banner", {})
        if (scheduled is None or "guard" not in attempts
                or banner.get("diagnostic_alarm_wall_ms") != scheduled
                or not banner.get("diagnostic_run_id")):
            return
        identity = banner.get("run_id")
        start, cutoff = banner.get("started_at_ms"), banner.get("expires_at_ms")
        require(isinstance(identity, str) and re.fullmatch(UUID, identity) is not None
                and identity == banner.get("diagnostic_run_id")
                and identity not in (original_helper_run, args.expected_hold_run_id)
                and banner.get("pipeline_diagnostic") is True
                and banner.get("diagnostic") is False
                and banner.get("scheduled_admission") is True
                and type(start) is int and scheduled - 1000 <= start <= scheduled + 5000
                and type(cutoff) is int and start < cutoff
                and cutoff <= report.get("guard_reply_wall_ms", attempts["guard"] + 8000)
                              + GUARD_SECONDS * 1000,
                "signed_diagnostic_ownership_invalid")
        found = {"run_id": identity, "started_at_ms": start, "cutoff_wall_ms": cutoff}
        require(owned is None or owned == found, "owned_diagnostic_identity_changed")
        owned = found
        report["owned_run"] = found

    def helper_scope(h):
        identity = owned["run_id"] if owned is not None else None
        require(h.get("run_id") == original_helper_run
                or (identity is not None and h.get("run_id") == identity),
                "cleanup_observed_unowned_helper_run")
        if h.get("run_id") == original_helper_run:
            require(h.get("outcome") in TERMINAL_HELPER, "original_helper_became_active")

    def scoped_state(a, h):
        """A terminal phase alone never grants permission to modify a different run."""
        capture_owned(a)
        identity = owned["run_id"] if owned is not None else None
        session, banner = a.get("session", {}), a.get("school_banner", {})
        require(session.get("id") == original_session_id
                or (identity is not None and session.get("id") == identity),
                "cleanup_observed_unowned_episode")
        require(banner.get("run_id") == original_banner_id
                or (identity is not None and banner.get("run_id") == identity),
                "cleanup_observed_unowned_morning")
        helper_scope(h)
        require(session.get("phase") not in LIVE_EPISODE
                or (identity is not None and session.get("id") == identity),
                "cleanup_would_touch_another_episode")
        require(banner.get("phase") in TERMINAL_BANNER
                or (identity is not None and banner.get("run_id") == identity),
                "cleanup_would_touch_another_morning")

    def matching_private(grant):
        identity = owned["run_id"] if owned is not None else None
        if scheduled is None or grant.get("scheduled_wall_ms") != scheduled:
            return False
        if grant.get("phase") == "claimed":
            return identity is not None and grant.get("run_id") == identity
        if grant.get("phase") == "armed":
            return grant.get("run_id") is None
        return (grant.get("phase") == "revoked" and (grant.get("run_id") is None
                or (identity is not None and grant.get("run_id") == identity)))

    def active_proof(a, c, video):
        capture_owned(a)
        require(owned is not None, "owned_signed_run_missing")
        session, banner = a.get("session", {}), a.get("school_banner", {})
        grant = c.get("diagnostic_recovery", {})
        expiry = session.get("expires_at_ms")
        require(a.get("session_mode") == "scheduled" and a.get("readiness") == "enabled"
                and session.get("phase") == "active" and session.get("id") == owned["run_id"]
                and session.get("video_id") == video
                and type(expiry) is int and now_ms() < expiry <= owned["cutoff_wall_ms"]
                and banner.get("run_id") == owned["run_id"]
                and banner.get("expires_at_ms") == owned["cutoff_wall_ms"]
                and grant.get("phase") == "claimed" and matching_private(grant)
                and grant.get("cutoff_wall_ms") == owned["cutoff_wall_ms"]
                and c.get("session_id") == owned["run_id"] and c.get("session_phase") == "active"
                and c.get("native_lease") == "armed" and bool(c.get("native_physical_grabs")),
                "finite_owned_active_episode_not_proven")
        return {"run_id": owned["run_id"], "video_id": video,
                "canonical_expires_at_ms": expiry, "guard_cutoff_wall_ms": owned["cutoff_wall_ms"]}

    def sleep_once(label):
        attempts[label] = now_ms()
        report["android_keycodes_sent"].append(223)
        save()
        shell("input", "keyevent", "223")

    try:
        initial, process, prior = app(), control("status"), helper()
        original_helper_run = prior.get("run_id")
        original_session_id = initial.get("session", {}).get("id")
        original_banner_id = initial.get("school_banner", {}).get("run_id")
        check("ordinary_schedule_ready_after_terminal_test",
              initial.get("session_mode") == "scheduled" and initial.get("readiness") == "enabled"
              and initial.get("session", {}).get("phase") in TERMINAL_EPISODE
              and original_session_id == args.expected_terminal_run_id,
              terminal_run_id=original_session_id)
        check("no_existing_morning_or_recovery",
              initial.get("school_banner", {}).get("phase") in TERMINAL_BANNER
              and process.get("native_lease") == "disarmed" and not process.get("native_physical_grabs")
              and process.get("recovery_in_progress") is False
              and process.get("diagnostic_recovery", {}).get("phase") in ("none", "revoked")
              and prior.get("outcome") in TERMINAL_HELPER)
        hold_bytes = hold_path.read_bytes()
        hold = json.loads(hold_bytes).get("hold", {})
        check("expected_durable_parent_hold_retained", hold.get("run_id") == args.expected_hold_run_id)
        report["hold_sha256"] = hashlib.sha256(hold_bytes).hexdigest()
        report["before"] = summary(initial, process)
        report["original_next_alarms_ms"] = alarms()
        require(len(report["original_next_alarms_ms"]) == 1,
                "original_regular_alarm_not_unique")
        original_alarm = report["original_next_alarms_ms"][0]
        require(original_alarm > now_ms() + 300000, "regular_alarm_too_close_for_diagnostic")
        uid_text = shell("cmd", "package", "list", "packages", "-U", "dev.yossi.morningsesame")
        matches = re.findall(r"package:dev\.yossi\.morningsesame uid:(\d+)", uid_text)
        require(len(matches) == 1, "helper_uid_not_unique")
        if args.from_sleep:
            sleep_once("initial_sleep")
        # One-shot scheduling replaces the helper's own RUN alarm. Restore it in finally.
        attempts["alarm"] = now_ms()
        save()
        setup(30000)
        scheduled_alarms = alarms()
        require(len(scheduled_alarms) == 1
                and now_ms() + 15000 < scheduled_alarms[0] <= now_ms() + 31000,
                "exact_test_alarm_missing_or_too_close")
        scheduled = scheduled_alarms[0]
        report["scheduled_wall_ms"] = scheduled
        # Record attempts before sending: a timed-out response may still have applied.
        attempts["guard"] = now_ms()
        save()
        guard = admin("test_morning_window", helper_uid=int(matches[0]),
                      scheduled_wall_ms=scheduled, fallback_after_seconds=120, duration_seconds=GUARD_SECONDS)
        report["guard_reply_wall_ms"] = now_ms()
        require(guard.get("scheduled_wall_ms") == scheduled and guard.get("state") == "armed",
                "guard_grant_identity_mismatch")
        report["guard_grant"] = guard
        attempts["private"] = now_ms()
        save()
        private = control("arm-morning-diagnostic " + json.dumps({"schema": 1,
            "scheduled_wall_ms": scheduled, "duration_seconds": PRIVATE_SECONDS,
            "expected_hold_run_id": args.expected_hold_run_id}, separators=(",", ":")))
        private_grant = private.get("diagnostic_recovery", {})
        check("explicit_finite_diagnostic_recovery_armed",
              private_grant.get("phase") == "armed" and matching_private(private_grant)
              and type(private_grant.get("deadline_wall_ms")) is int
              and scheduled < private_grant["deadline_wall_ms"]
                  <= now_ms() + PRIVATE_SECONDS * 1000)
        report["controller_grant"] = private_grant
        # SETUP can wake an Activity briefly. Sleep once more before the pending RTC alarm.
        if args.from_sleep:
            sleep_once("armed_sleep")
        last_key = None
        last_observation_ms = 0
        startup_proof = None
        confirmed = None
        until = time.monotonic() + 151
        next_helper = 0
        while time.monotonic() < until:
            a, c = app(), control("status")
            require(hold_path.read_bytes() == hold_bytes, "durable_hold_changed_during_test")
            capture_owned(a)
            banner = a.get("school_banner", {})
            grant = c.get("diagnostic_recovery", {})
            if grant.get("phase") == "claimed":
                require(owned is not None and matching_private(grant),
                        "diagnostic_run_identity_mismatch")
                require(grant.get("cutoff_wall_ms") == owned["cutoff_wall_ms"],
                        "private_guard_cutoff_mismatch")
                if (startup_proof is None and banner.get("phase") == "starting"
                        and a.get("session_mode") == "scheduled" and a.get("readiness") == "enabled"
                        and c.get("session_phase") == "morning_starting"
                        and c.get("session_id") == owned["run_id"]
                        and c.get("native_lease") == "armed" and c.get("native_physical_grabs")
                        and now_ms() < owned["cutoff_wall_ms"]):
                    startup_proof = summary(a, c)
                    report["startup_proof"] = startup_proof
                    check("signed_starting_claimed_with_physical_lockout", True, run_id=owned["run_id"])
            elif grant.get("phase") == "revoked":
                raise RuntimeError("diagnostic_revoked_" + str(grant.get("reason")))
            history = banner.get("morning_history", {})
            key = (banner.get("phase"), a.get("session", {}).get("phase"), grant.get("phase"),
                   a.get("foreground_package"), a.get("authentication"),
                   history.get("state"), history.get("reason"), history.get("covered_count"))
            if key != last_key or now_ms() - last_observation_ms >= 5000:
                report["observations"].append(summary(a, c))
                last_key = key
                last_observation_ms = now_ms()
                save()
            if time.monotonic() >= next_helper:
                h = helper()
                next_helper = time.monotonic() + 3
                if owned is not None and h.get("run_id") == owned["run_id"]:
                    report["helper"] = h
                    if h.get("outcome") in ("failed", "cancelled"):
                        raise RuntimeError("helper_" + h["outcome"] + "_" + str(h.get("reason")))
                    if h.get("outcome") == "success" and h.get("reason") == "playback_confirmed":
                        confirmed = h
                        break
            time.sleep(0.2)
        require(startup_proof is not None and confirmed is not None, "actual_morning_playback_not_confirmed")
        require(isinstance(confirmed.get("video_id"), str)
                and re.fullmatch(r"[A-Za-z0-9_-]{11}", confirmed["video_id"]) is not None,
                "helper_selected_video_invalid")
        control("refresh")
        wait_for(lambda: control("status").get("session_phase") == "active", 3,
                 "confirmed_canonical_active_not_observed")
        proof = active_proof(app(), control("status"), confirmed["video_id"])
        check("helper_confirmed_finite_owned_active_episode", True, **proof)
        sample_started = now_ms()
        first = reader.sample()
        require(first is not None and first.video_id == confirmed["video_id"]
                and first.playing.value == "playing" and first.sample_wall_ms >= sample_started,
                "first_fresh_player_sample_missing")
        time.sleep(2)
        second = reader.sample()
        check("selected_episode_position_advances", second is not None
              and second.video_id == first.video_id and second.playing.value == "playing"
              and second.sample_wall_ms > first.sample_wall_ms
              and second.position_seconds > first.position_seconds + 0.5)
        report["playback_samples"] = [asdict(first), asdict(second)]
        # A policy-only Power event proves parent release without sending a TV Power key.
        current, process, current_helper = app(), control("status"), helper()
        scoped_state(current, current_helper)
        active_proof(current, process, confirmed["video_id"])
        parent_release = {"run_id": owned["run_id"], "attempted_wall_ms": now_ms()}
        parent_release["source"] = "authenticated_policy_phone_key_event"
        report["parent_release"] = parent_release
        save()
        for value in (1, 0):
            client._request("POST", "/event", {"type": "phone_key", "linux_code": 116,
                            "value": value, "wall_ms": now_ms()})
        control("refresh")
        wait_for(lambda: control("status").get("native_lease") == "disarmed", 5,
                 "parent_release_not_observed")
        after_release, after_controller = app(), control("status")
        check("parent_event_releases_owned_episode_and_lockout",
              after_release.get("session", {}).get("id") == owned["run_id"]
              and after_release.get("session", {}).get("phase") == "phone_stopped"
              and after_release.get("school_banner", {}).get("phase") in TERMINAL_BANNER
              and not after_controller.get("native_physical_grabs")
              and after_controller.get("diagnostic_recovery", {}).get("phase") == "revoked")
        parent_release["observed_wall_ms"] = now_ms()
        check("normal_scheduling_survives_acceptance",
              after_release.get("session_mode") == "scheduled" and after_release.get("readiness") == "enabled")
        report["result"] = "pass"
    except BaseException as error:
        report["result"] = "fail"
        report["failure"] = str(error) if type(error) is RuntimeError else type(error).__name__
    finally:
        cleanup = []

        def cleanup_step(name, action):
            # Every independent section runs even when another readback/action fails.
            try:
                action()
            except BaseException as error:
                cleanup.append({"step": name, "error": str(error) if type(error) is RuntimeError
                                else type(error).__name__})

        def cancel_private():
            if "private" not in attempts:
                return
            current = control("status").get("diagnostic_recovery", {})
            if current.get("run_id") is not None and owned is None:
                capture_owned(app())
            if not matching_private(current):
                require(current.get("phase") in ("none", "revoked"),
                        "private_cleanup_would_cancel_unowned_grant")
                report["private_cleanup"] = {"action": "matching_grant_absent", "status": current}
                return
            require(current.get("phase") in ("armed", "claimed", "revoked"), "private_cleanup_status_invalid")
            # Even an already-revoked grant may have an owned asynchronous lease
            # cleanup to drain. The existing cancel command awaits that task.
            cancelled = control("cancel-morning-diagnostic").get("diagnostic_recovery", {})
            require(matching_private(cancelled) and cancelled.get("phase") == "revoked",
                    "owned_private_cancellation_not_confirmed")
            after = control("status").get("diagnostic_recovery", {})
            require(matching_private(after) and after.get("phase") == "revoked",
                    "owned_private_cancellation_readback_failed")
            report["private_cleanup"] = {"action": "cancelled_and_drained", "status": after}

        def cancel_guard():
            if "guard" not in attempts:
                return
            current, current_helper = app(), helper()
            scoped_state(current, current_helper)
            banner, session = current.get("school_banner", {}), current.get("session", {})
            identity = owned["run_id"] if owned is not None else None
            if (banner.get("diagnostic_alarm_wall_ms") != scheduled
                    and not (identity is not None and
                             (session.get("id") == identity or banner.get("run_id") == identity))):
                require(session.get("phase") in TERMINAL_EPISODE
                        and banner.get("phase") in TERMINAL_BANNER, "guard_cleanup_ownership_uncertain")
                report["guard_cleanup"] = {"action": "matching_grant_absent"}
                return
            require(banner.get("diagnostic_run_id") in (None, "")
                    or (identity is not None and banner.get("diagnostic_run_id") == identity),
                    "guard_cleanup_would_cancel_unowned_grant")
            response = admin("override")
            require(response.get("session", {}).get("phase") in TERMINAL_EPISODE
                    and response.get("school_banner", {}).get("phase") in TERMINAL_BANNER
                    and response.get("school_banner", {}).get("protection_ready") is False,
                    "guard_override_terminal_response_missing")
            control("refresh")
            wait_for(lambda: control("status").get("native_lease") == "disarmed", 5,
                     "cleanup_native_release_missing")
            after, process = app(), control("status")
            scoped_state(after, helper())
            require(after.get("session", {}).get("phase") in TERMINAL_EPISODE
                    and after.get("school_banner", {}).get("phase") in TERMINAL_BANNER
                    and after.get("school_banner", {}).get("protection_ready") is False
                    and process.get("native_lease") == "disarmed"
                    and not process.get("native_physical_grabs")
                    and process.get("recovery_in_progress") is False,
                    "guard_override_cleanup_not_confirmed")
            report["guard_cleanup"] = {"action": "override_confirmed", "status": summary(after, process)}

        def restore_alarm():
            if "alarm" not in attempts:
                return
            current_helper = helper()
            if current_helper.get("run_id") != original_helper_run and owned is None:
                capture_owned(app())
            # Alarm ownership belongs to the helper. A failed Guard readback or
            # cancellation must not prevent restoring an unconsumed owned alarm.
            helper_scope(current_helper)
            current = alarms()
            require(original_alarm is not None and original_alarm > now_ms() + 60000,
                    "original_regular_alarm_no_longer_safely_restorable")
            require(len(current) <= 1, "alarm_cleanup_observed_multiple_alarms")
            if current == [original_alarm]:
                action = "already_regular"
            else:
                if current:
                    # An uncertain SETUP reply can leave our own delayed alarm before
                    # its exact timestamp was captured. Only accept its narrow window.
                    require(current[0] == scheduled or (scheduled is None
                            and attempts["alarm"] + 29000 <= current[0] <= attempts["alarm"] + 38000),
                            "alarm_cleanup_observed_unowned_alarm")
                setup()
                action = "setup_restored"
            restored = alarms()
            require(restored == [original_alarm], "exact_original_regular_alarm_not_restored")
            report["alarm_cleanup"] = action
            report["restored_next_alarms_ms"] = restored

        def return_to_sleep():
            if "initial_sleep" not in attempts:
                return
            current, process, current_helper = app(), control("status"), helper()
            scoped_state(current, current_helper)
            grant = process.get("diagnostic_recovery", {})
            require(process.get("phone_intent") == "none"
                    and grant.get("reason") not in ("phone_override", "authority_changed",
                                                   "topology_changed", "observer_lost"),
                    "sleep_cleanup_observed_parent_or_observer_change")
            reason = current.get("school_banner", {}).get("reason", "")
            require(parent_release is not None or not reason.startswith("phone_"),
                    "sleep_cleanup_observed_external_parent_release")
            require(current.get("session", {}).get("phase") in TERMINAL_EPISODE
                    and current.get("school_banner", {}).get("phase") in TERMINAL_BANNER,
                    "sleep_cleanup_termination_unconfirmed")
            sleep_once("return_sleep")

        def unchanged_hold():
            if hold_bytes is not None:
                require(hold_path.read_bytes() == hold_bytes, "durable_parent_hold_changed")
                report["hold_unchanged_after_cleanup"] = True

        def final_status():
            current, process = app(), control("status")
            report["after"] = summary(current, process)
            if "alarm" in attempts:
                require(current.get("session_mode") == "scheduled" and current.get("readiness") == "enabled"
                        and current.get("session", {}).get("phase") in TERMINAL_EPISODE
                        and current.get("school_banner", {}).get("phase") in TERMINAL_BANNER
                        and process.get("native_lease") == "disarmed"
                        and not process.get("native_physical_grabs")
                        and process.get("diagnostic_recovery", {}).get("phase") in ("none", "revoked"),
                        "final_schedule_or_termination_not_confirmed")

        cleanup_step("close_player_reader", reader.close)
        cleanup_step("cancel_private_grant", cancel_private)
        cleanup_step("cancel_guard_grant", cancel_guard)
        cleanup_step("restore_regular_alarm", restore_alarm)
        cleanup_step("return_to_sleep", return_to_sleep)
        cleanup_step("verify_durable_hold", unchanged_hold)
        cleanup_step("final_readback", final_status)
        if cleanup:
            report["cleanup_failures"] = cleanup
            report["result"] = "fail"
        report["finished_wall_ms"] = now_ms()
        save()
    print(json.dumps(report))
    return 0 if report["result"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
