"""Transactional order and evidence for one quiet-window household repair.

This library has no network, adb, subprocess or device entry point. A trusted
installer supplies the signed, pinned old/new binaries and appliance adapter.
Every callback must check its own compare-and-swap conditions, including
operator stop and current device state. No run trigger, power event, account
action, lease, diagnostic bypass, or alternate APK signer is permitted.
"""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile


class Refusal(RuntimeError):
    pass


def require(ok, message):
    if not ok:
        raise Refusal(message)


def digest(data):
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class Proof:
    # The signed APK hashes are verified by the installer against its
    # off-device signing receipt, never supplied by the device under test.
    apk: str
    dex: str
    signer: str
    player: str = ""

    def verify(self, binary, signer):
        require(self.signer and signer == self.signer, "wrong signer")
        require(self.apk == digest(binary), "wrong package")
        with ZipFile(BytesIO(binary)) as archive:
            names = archive.namelist()
            require(len(names) == len(set(names)), "duplicate zip entries")
            require(digest(archive.read("classes.dex")) == self.dex, "wrong DEX")
            require(archive.testzip() is None, "damaged APK")
            if self.player:
                require(digest(archive.read("assets/player.js")) == self.player, "wrong player")
                require(archive.read("assets/player.sha256").decode("ascii").strip() == self.player,
                        "wrong asset checksum")


def idle(app, controller):
    terminal = {"inactive", "completed", "phone_stopped"}
    try:
        return (app["session"]["phase"] in terminal and controller["session_phase"] in terminal
                and app["school_banner"]["phase"] in {"inactive", "expired", "dismissed", "skipped"}
                and app["school_banner"]["overlay_visible"] is False
                and app["school_banner"]["diagnostic"] is False
                and app["rollout"] == "enabled" and app["session_mode"] == "scheduled"
                and app["input_observer_status"] == "live"
                and app["startup_authentication"]["state"] in {"none", "expired", "cancelled", "canceled", "declined"}
                and app["startup_run"]["state"] in {"none", "expired", "cancelled", "canceled", "declined"}
                and controller["state_source"] == "live" and controller["controller"] == "running"
                and controller["native_process"] == "running" and controller["input_observer"] == "live"
                and controller["native_health"] == "monitoring" and controller["provenance_fence"] == "clear"
                and controller["native_lease"] == "disarmed" and controller["native_physical_grabs"] == []
                and controller["voice_power_gate"] == "idle"
                and controller["recovery_in_progress"] is False
                and controller["diagnostic_recovery"]["phase"] == "none")
    except (KeyError, TypeError):
        return False


def require_alarm(alarms, expected):
    require(expected > 0 and alarms == [expected], "wrong or duplicate morning alarm")


ORDER = ("guard", "policy", "native", "morning")


def apply_quiet(adapter, before, after, expected_alarm):
    """Protect in-progress work; journal BEFORE requests with ambiguous outcomes.

    adapter.record must be durable. Adapter.replace is responsible for an atomic
    single-asset change or in-place same-signer package replacement. Controller
    service reconciliation must not clear independent operator stops. If the
    adapter cannot prove an asset is ours, preserve it and indicate inspection.
    """
    require(set(before) == set(after) == set(ORDER), "invalid manifest")
    require(all(before[k] != after[k] for k in ORDER), "not a clean transition")
    require(adapter.trusted_recovery(before, after), "no verified rollback or signed payload")
    require(adapter.snapshot() == before, "baseline changed")
    require_alarm(adapter.alarms(), expected_alarm)
    require(adapter.healthy(before) and adapter.quiet(), "appliance busy")
    attempts = []
    current = dict(before)
    try:
        for item in ORDER:
            require(adapter.snapshot() == current, "unexpected concurrent modification")
            require(adapter.quiet(), "no longer idle")
            adapter.record("begin", item)
            attempts.append(item)
            adapter.replace(item, before[item], after[item])
            current[item] = after[item]
            require(adapter.snapshot() == current, "active asset mismatch")
            if item == "native":
                adapter.restart(current)
                require(adapter.healthy(current), "controller reload failed")
            adapter.record("ok", item)
        require(adapter.healthy(after), "new state not healthy")
        require_alarm(adapter.alarms(), expected_alarm)
        require(adapter.snapshot() == after, "new state changed")
        adapter.record("committed", "all")
    except Exception as primary:
        # Do not repeat an ambiguous write. Re-read, restore only installed
        # owned identities, and still try independent rollbacks after failure.
        errors = []
        for item in reversed(attempts):
            try:
                value = adapter.snapshot()[item]
                if value != before[item]:
                    require(value == after[item], "foreign change")
                    adapter.replace(item, after[item], before[item])
                require(adapter.snapshot()[item] == before[item], "could not restore")
            except Exception:
                errors.append(item)
        try:
            require(adapter.snapshot() == before, "partial restore")
            if "native" in attempts:
                adapter.restart(before)
            require(adapter.healthy(before), "old state not healthy")
            require_alarm(adapter.alarms(), expected_alarm)
        except Exception:
            errors.append("health")
        if errors:
            adapter.record("incomplete_recovery", ",".join(errors))
            raise Refusal("verify manual recovery: " + ",".join(errors)) from primary
        adapter.record("restored", "all")
        raise


def wake_evidence(first, last):
    """Classify an observed launch; never infer a TV picture from Android alone.

    Samples require a matching genuine run, increasing media counters and two
    independently acquired display/HDMI observations from that same attempt.
    An HDMI power response alone, an RPC ACK, a test fixture or the presence
    of a video tag does not prove a person can see the picture.
    """
    def both(k):
        return first.get(k) is True and last.get(k) is True

    def increased(k, delta):
        x, y = first.get(k), last.get(k)
        return type(x) is int and type(y) is int and x >= 0 and y >= x + delta

    run = (bool(first.get("run")) and first.get("run") == last.get("run")
           and both("genuine") and increased("elapsed_ms", 3000))
    selected = (run and bool(first.get("item")) and first.get("item") == last.get("item")
                and both("chosen_approved") and both("expected_foreground"))
    playing = (selected and both("playing") and increased("position_ms", 1500)
               and increased("presented_frames", 1) and both("no_overlay"))
    hdmi = (run and both("tv_power_report_on") and both("active_port")
            and both("connected") and both("no_intervening_standby"))
    return {"scheduled": run, "selected": selected, "playing": playing, "hdmi": hdmi,
            "picture_confirmed": playing and hdmi and both("external_picture_observed")}
