import asyncio
import json
from pathlib import Path
import tempfile
import time
import unittest
from dataclasses import replace

from onn_session_policy.voice_gate import PACKAGE, VoicePowerGate, VoiceGateError, package_state


class AndroidBoundary:
    def __init__(self, state=0):
        self.state = state
        self.calls = []
        self.before_change = None

    async def shell(self, *arguments):
        self.calls.append(arguments)
        if arguments[:2] == ("dumpsys", "package"):
            return "    User 0: installed=true hidden=false enabled=%d\n    User 10: installed=true enabled=0" % self.state
        if self.before_change is not None:
            self.before_change()
        self.state = {"disable-user": 3, "default-state": 0, "enable": 1}[arguments[1]]
        return "ok"


class VoiceGateTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name)
        self.android = AndroidBoundary()
        self.gate = VoicePowerGate(self.path, self.android)
        self.expiry = time.time_ns() // 1_000_000 + 60_000

    async def asyncTearDown(self):
        self.temporary.cleanup()

    async def test_preimage_precedes_write_and_exact_default_state_restores(self):
        self.android.before_change = lambda: self.assertTrue(self.gate.path.exists())
        await self.gate.protect("episode", self.expiry)
        self.assertEqual(3, self.android.state)
        self.assertEqual(0o600, self.gate.path.stat().st_mode & 0o777)
        self.assertEqual(0, json.loads(self.gate.path.read_text())["enabled_before"])
        await self.gate.release()
        self.assertEqual(0, self.android.state)
        self.assertFalse(self.gate.path.exists())
        self.assertTrue(all(call[-1] == PACKAGE for call in self.android.calls))

    async def test_existing_disabled_package_is_never_enabled(self):
        for state in (2, 3, 4):
            self.android.state = state
            await self.gate.protect("episode", self.expiry)
            await self.gate.release()
            self.assertEqual(state, self.android.state)
        self.assertFalse(any(call[0] == "pm" for call in self.android.calls))

    async def test_restart_restores_owned_preimage_without_new_session(self):
        self.android.state = 1
        await self.gate.protect("episode", self.expiry)
        second = VoicePowerGate(self.path, self.android)
        await second.release()
        self.assertEqual(1, self.android.state)

    async def test_repeated_heartbeat_does_not_repeat_android_writes_or_reads(self):
        await self.gate.protect("episode", self.expiry)
        calls = list(self.android.calls)
        for _ in range(5):
            await self.gate.protect("episode", self.expiry)
        self.assertEqual(calls, self.android.calls)

    async def test_expiry_restores_even_without_canonical_status(self):
        await self.gate.protect("episode", self.expiry)
        self.gate.record["expires_at_ms"] = 1
        await self.gate.expire()
        self.assertEqual(0, self.android.state)

    async def test_later_external_disable_is_preserved(self):
        await self.gate.protect("episode", self.expiry)
        self.android.state = 2
        await self.gate.release()
        self.assertEqual(2, self.android.state)

    async def test_invalid_or_expired_session_never_changes_android(self):
        for identity, expiry in (("", self.expiry), ("episode", 1), ("episode", self.expiry + 30_000_000)):
            with self.assertRaises(VoiceGateError):
                await self.gate.protect(identity, expiry)
        self.assertEqual([], self.android.calls)

    async def test_unknown_user_state_does_not_authorize_mutation(self):
        for value in ("", "User 10: installed=true enabled=0", "User 0: installed=false enabled=0"):
            with self.assertRaises(VoiceGateError):
                package_state(value)

    async def test_active_updated_package_wins_over_factory_record(self):
        text = "Packages:\n  Package [com.google.android.katniss]:\n    User 0: installed=true enabled=3\nHidden system packages:\n  Package [com.google.android.katniss]:\n    User 0: installed=true enabled=0\n"
        self.assertEqual(3, package_state(text))


class ControllerVoiceLoopTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from onn_session_policy.controller import Config, Controller
        from test_morning_window import AndroidBoundary as ControllerAndroid, ClientBoundary
        self.temporary = tempfile.TemporaryDirectory()
        self.controller = Controller(Config(Path(self.temporary.name), "/unused"), ControllerAndroid(), ClientBoundary())
        self.calls = []
        controller, calls = self.controller, self.calls
        class Gate:
            phase = "idle"
            async def release(self):
                calls.append("release"); controller.stop_requested.set()
            async def protect(self, *_):
                calls.append("protect"); controller.stop_requested.set()
            async def expire(self):
                calls.append("expire"); controller.stop_requested.set()
        self.controller.voice_gate = Gate()

    async def asyncTearDown(self):
        self.temporary.cleanup()

    async def test_verified_parent_stop_releases_while_endpoint_unavailable(self):
        from onn_session_policy.policy import Availability, Intent
        self.controller.state = replace(self.controller.state, intent=Intent.POWER_STOP,
                                        availability=Availability.UNAVAILABLE)
        await self.controller._voice_loop()
        self.assertEqual(["release"], self.calls)

    async def test_live_next_phase_refreshes_deadline_without_voice_window(self):
        from onn_session_policy.controller import mono_ms, wall_ms
        from onn_session_policy.policy import apply_status, parse_status, observer_proven
        from test_morning_window import starting
        self.controller.state = observer_proven(apply_status(self.controller.state,
            parse_status(starting(now=wall_ms())), mono_ms(), 0), mono_ms())
        await self.controller._voice_loop()
        self.assertEqual(["protect"], self.calls)

    async def test_unknown_status_still_expires_finite_gate(self):
        await self.controller._voice_loop()
        self.assertEqual(["expire"], self.calls)

