import io
import unittest
import zipfile
from quiet_update import Proof, digest, idle, apply_quiet, ORDER, Refusal, wake_evidence


before = {name: "old-" + name for name in ORDER}
after = {name: "new-" + name for name in ORDER}


class Device:
    def __init__(self, failure=None):
        self.assets = dict(before)
        self.failure = failure
        self.reboots = []
        self.events = []
        self.is_quiet = True
        self.trusted = True
        self.alarm = [555]
        self.writes = []

    def record(self, phase, name):
        self.events.append((phase, name))

    def trusted_recovery(self, old, new):
        return self.trusted

    def snapshot(self):
        return self.assets.copy()

    def quiet(self):
        return self.is_quiet

    def healthy(self, manifest):
        if manifest == after and self.failure == "failed-health":
            return False
        return not (manifest.get("guard") == after["guard"] and self.failure == "failed-server")

    def alarms(self):
        if self.assets == after and self.failure == "duplicate":
            return self.alarm + self.alarm
        return self.alarm

    def replace(self, name, old, new):
        assert self.assets[name] == old
        if self.failure == "before-" + name and new == after[name]:
            raise TimeoutError("before")
        self.writes.append((name, new))
        self.assets[name] = new
        if self.failure == "after-" + name and new == after[name]:
            raise TimeoutError("ambiguous")
        if name == "guard":
            if self.failure == "awake":
                self.is_quiet = False
            if self.failure == "unrelated":
                self.assets[name] = "someone-else"

    def restart(self, manifest):
        self.reboots.append(manifest.copy())
        if self.failure == "reload" and manifest != before:
            raise OSError("failed controller replacement")


def package(player=b"one", checksum=None, dex=b"code"):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as a:
        a.writestr("classes.dex", dex)
        a.writestr("assets/player.js", player)
        a.writestr("assets/player.sha256", checksum if checksum is not None else digest(player))
    return output.getvalue()


class Cases(unittest.TestCase):
    def test_success(self):
        dev = Device()
        apply_quiet(dev, before, after, 555)
        self.assertEqual(dev.assets, after)
        self.assertEqual(dev.writes, list(after.items()))
        self.assertEqual(len(dev.reboots), 1)
        self.assertEqual(dev.events[-1], ("committed", "all"))

    def test_late_failure_and_lost_ack(self):
        for failure in [when + key for key in ORDER for when in ("before-", "after-")] + [
                "reload", "failed-health", "duplicate", "awake", "failed-server"]:
            with self.subTest(failure=failure):
                dev = Device(failure)
                with self.assertRaises((Refusal, OSError)):
                    apply_quiet(dev, before, after, 555)
                self.assertEqual(dev.events[-1], ("restored", "all"))
                self.assertEqual(dev.assets, before)
                self.assertEqual(len(set(dev.writes)), len(dev.writes))
                if failure == "reload":
                    self.assertEqual(dev.writes[-1], ("guard", before["guard"]))
                    self.assertEqual(dev.reboots[-1], before)
                    self.assertNotIn(("morning", after["morning"]), dev.writes)

    def test_never_clobber_intervening_work(self):
        dev = Device("unrelated")
        with self.assertRaisesRegex(Refusal, "manual recovery: guard"):
            apply_quiet(dev, before, after, 555)
        self.assertEqual(dev.assets["guard"], "someone-else")
        self.assertEqual(dev.events[-1][0], "incomplete_recovery")

    def test_no_change_if_unready(self):
        for field, value in (("alarm", []), ("alarm", [554]), ("alarm", [555, 555]),
                             ("trusted", False), ("is_quiet", False)):
            with self.subTest(field=field):
                dev = Device()
                setattr(dev, field, value)
                with self.assertRaises(Refusal):
                    apply_quiet(dev, before, after, 555)
                self.assertFalse(dev.writes)
                self.assertFalse(dev.reboots)

    def test_apk_readback(self):
        blob = package()
        proof = Proof(digest(blob), digest(b"code"), "household", digest(b"one"))
        proof.verify(blob, "household")
        for item, signer in ((blob + b"unsigned footer", "household"), (blob, "other")):
            with self.assertRaises(Refusal):
                proof.verify(item, signer)
        for item in (package(b"two"), package(checksum="wrong"), package(dex=b"wrong")):
            with self.assertRaises(Refusal):
                Proof(digest(item), proof.dex, "household", proof.player).verify(item, "household")

    def test_policy(self):
        a = {"session": {"phase": "inactive"}, "rollout": "enabled", "session_mode": "scheduled",
             "school_banner": {"phase": "dismissed", "overlay_visible": False, "diagnostic": False},
             "startup_authentication": {"state": "expired"}, "startup_run": {"state": "cancelled"},
             "input_observer_status": "live"}
        c = {"session_phase": "inactive", "state_source": "live", "controller": "running",
             "native_process": "running", "input_observer": "live", "native_health": "monitoring",
             "provenance_fence": "clear", "native_lease": "disarmed", "native_physical_grabs": [],
             "voice_power_gate": "idle", "recovery_in_progress": False, "diagnostic_recovery": {"phase": "none"}}
        self.assertTrue(idle(a, c))
        for path in a:
            self.assertFalse(idle({**a, path: None}, c))
        for path in c:
            self.assertFalse(idle(a, {**c, path: None}))
        for key, value in (("startup_run", {"state": "starting"}), ("startup_authentication", {"state": "consumed"}),
                           ("session", {"phase": "phone_paused"})):
            self.assertFalse(idle({**a, key: value}, c))

    def test_hdmi_evidence_does_not_overclaim(self):
        first = dict(run="alarm", item="target", genuine=True, elapsed_ms=1000,
                     chosen_approved=True, expected_foreground=True, playing=True,
                     no_overlay=True, position_ms=0, presented_frames=1,
                     connected=True, active_port=True, tv_power_report_on=True,
                     no_intervening_standby=True)
        last = dict(first, elapsed_ms=5000, position_ms=4000, presented_frames=97)
        result = wake_evidence(first, last)
        self.assertTrue(result["playing"] and result["hdmi"])
        self.assertFalse(result["picture_confirmed"])
        for key in ("run", "genuine", "elapsed_ms", "item", "chosen_approved", "expected_foreground",
                    "playing", "no_overlay", "position_ms", "presented_frames"):
            self.assertFalse(wake_evidence(first, {**last, key: None})["playing"])
        for key in ("tv_power_report_on", "active_port", "connected", "no_intervening_standby"):
            self.assertFalse(wake_evidence(first, {**last, key: False})["hdmi"])
        self.assertTrue(wake_evidence({**first, "external_picture_observed": True},
                                      {**last, "external_picture_observed": True})["picture_confirmed"])
