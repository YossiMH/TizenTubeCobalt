"""Exercise actual native hotplug records through the production async consumer."""
import asyncio
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from onn_session_policy.adapters import Android, GuardPhase, NativeGuard
from onn_session_policy.native_protocol import (
    LeasePhase, MonitorFault, MonitorPhase, Proof, event, observer_live,
    recovery_ready, requested, started, WatchPhase,
)
from test_native_protocol import PHONE
from test_recovery_barrier import production_harness


def ready4():
    return event(started(1000), {"kind": "ready", "version": 4}, 1000).state


def status4(generation=0, phones=(7,), topology="settled", boot=1):
    return {"kind": "status", "lease": "armed", "volume": "ready",
            "boottime_ms": boot, "input_watch": "healthy", "topology": topology,
            "topology_generation": generation, "phone_inputs": list(phones)}


def proven4():
    state = event(ready4(), PHONE, 1001).state
    state = event(state, {"kind": "grabbed", "source": "physical", "input_id": 8}, 1001).state
    return event(requested(state, 1002), status4(), 1003).state


class WatcherContinuityTests(unittest.TestCase):
    def test_zero_phone_settled_watch_can_prove_recovery_barrier_readiness(self):
        result = event(requested(ready4(), 1001), status4(phones=()), 1002)
        self.assertEqual(Proof.NATIVE_STATUS, result.proof)
        self.assertTrue(observer_live(result.state, 1002))
        self.assertTrue(recovery_ready(result.state, 1002))
        pending = replace(result.state, watch=WatchPhase.PENDING)
        self.assertFalse(recovery_ready(pending, 1002))
        self.assertFalse(recovery_ready(replace(result.state, protocol_version=3), 1002))

    def test_all_protected_sources_are_counted_but_phone_is_never_a_grab(self):
        for source in ("physical", "hardware", "cec", "other_power", "assistant"):
            state = event(ready4(), {"kind":"grabbed", "source":source, "input_id":8}, 1001).state
            self.assertEqual(("8",), state.physical_grabs, source)
        for source in ("phone", "software", "other", "bridge"):
            state = event(ready4(), {"kind":"grabbed", "source":source, "input_id":8}, 1001).state
            self.assertEqual((), state.physical_grabs, source)

    def test_soft_gap_keeps_finite_physical_lease_and_orders_recovery_suspension(self):
        before = proven4()
        result = event(before, {"kind": "recovery_suspended", "topology_generation": 1,
                               "input_id": 9, "reason": "phone_device_added"}, 1100)
        self.assertEqual(MonitorFault.NONE, result.fault)
        self.assertEqual("phone_device_added", result.recovery_suspension)
        self.assertEqual(MonitorPhase.LIVE, result.state.phase)
        self.assertEqual(LeasePhase.ARMED, result.state.lease)
        self.assertEqual(("8",), result.state.physical_grabs)
        self.assertTrue(observer_live(result.state, 1100))
        self.assertFalse(recovery_ready(result.state, 1100))
        state = event(result.state, {**PHONE, "input_id": 9}, 1101).state
        result = event(requested(state, 1102), status4(generation=1, phones=(7, 9)), 1103)
        self.assertEqual(Proof.NATIVE_STATUS, result.proof)
        self.assertTrue(recovery_ready(result.state, 1103))
        # Fresh current fds can support a new barrier, but do not erase the
        # callback's controller-owned, persisted hold for the current run.
        self.assertEqual(1, result.state.topology_generation)

    def test_phone_removed_does_not_drop_physical_watch_but_legacy_still_fails_open(self):
        state = proven4()
        result = event(state, {"kind": "device_removed", "source": "phone", "input_id": 7}, 1100)
        self.assertEqual("phone_device_removed", result.recovery_suspension)
        self.assertTrue(observer_live(result.state, 1100))
        self.assertFalse(recovery_ready(result.state, 1100))
        result = event(requested(result.state, 1101), status4(phones=()), 1102)
        self.assertEqual(Proof.NATIVE_STATUS, result.proof)
        legacy = replace(state, protocol_version=3, watch=WatchPhase.UNPROVEN)
        self.assertEqual(MonitorFault.PHONE_REMOVED, event(legacy,
            {"kind": "device_removed", "source": "phone", "input_id": 7}, 1100).fault)

    def test_invalid_or_backwards_generations_are_hard_protocol_failures(self):
        for version in (3, 5, True, None):
            self.assertEqual(MonitorFault.PROTOCOL,
                event(proven4(), {"kind": "ready", "version": version}, 1100).fault)
        for generation in (True, -1, 0, 2**32, "1"):
            result = event(proven4(), {"kind": "recovery_suspended", "topology_generation": generation,
                                      "input_id": 7, "reason": "phone_device_removed"}, 1100)
            self.assertEqual(MonitorFault.PROTOCOL, result.fault)
        state = replace(proven4(), topology_generation=2)
        self.assertEqual(MonitorFault.PROTOCOL,
                         event(requested(state, 1100), status4(generation=1), 1101).fault)
        for change in ({"input_watch": "unknown"}, {"phone_inputs": [7, 7]},
                       {"phone_inputs": [9]}, {"phone_inputs": [True]},
                       {"topology": "maybe"}, {"topology_generation": False}):
            self.assertEqual(MonitorFault.PROTOCOL,
                event(requested(proven4(), 1100), {**status4(), **change}, 1101).fault)

    def test_status_generation_change_cannot_hide_missing_notice(self):
        result = event(requested(proven4(), 1100), status4(generation=2), 1101)
        self.assertEqual(Proof.NATIVE_STATUS, result.proof)
        self.assertEqual("topology_generation_advanced", result.recovery_suspension)


class ActualProtocolContinuityTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_inotify_gap_reaches_consumer_before_keys_or_new_proof(self):
        with tempfile.TemporaryDirectory() as directory:
            events = []
            proof_ready = asyncio.Event()

            async def key(value):
                events.append(("key", value.linux_code))

            async def fault(reason):
                events.append(("fault", reason))

            async def proof(health, receipt):
                events.append(("proof", health.value))
                proof_ready.set()

            async def suspend(generation, reason):
                events.append(("suspended", generation, reason))

            guard = NativeGuard(Android("/nonexistent/no-device-adb"), "/not-used", key,
                                fault, on_proof=proof, on_recovery_suspended=suspend)
            process = await asyncio.create_subprocess_exec(production_harness(directory),
                "--topology-protocol-stream", stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE)
            guard._process = process
            guard.phase = GuardPhase.RUNNING
            guard.monitor = requested(started(guard._now()), guard._now())
            guard._reader = asyncio.create_task(guard._read(process))
            process.stdin.write(b"STATUS\n")
            await process.stdin.drain()
            try:
                await asyncio.wait_for(proof_ready.wait(), 2)
                self.assertEqual(4, guard.monitor.protocol_version)
                self.assertEqual(("8",), guard.monitor.physical_grabs)
                events.clear()
                self.assertFalse(await guard.recovery_barrier())
                self.assertEqual("suspended", events[0][0])
                self.assertTrue(any(e[0] == "key" and e[1] == 102 for e in events))
                self.assertTrue(any(e[0] == "proof" for e in events))
                self.assertFalse(any(e[0] == "fault" for e in events))
                self.assertEqual(1, guard.monitor.topology_generation)
                self.assertEqual(LeasePhase.ARMED, guard.monitor.lease)
                self.assertEqual(("8",), guard.monitor.physical_grabs)
                self.assertTrue(observer_live(guard.monitor, guard._now()))
            finally:
                await guard.close()
            self.assertEqual(0, process.returncode)


if __name__ == "__main__":
    unittest.main()

