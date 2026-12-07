"""Topology gaps retain finite physical control and revoke recovery across restarts."""
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import unittest

from onn_session_policy.controller import Config, Controller, RecoveryMode, mono_ms, wall_ms
from onn_session_policy.policy import (FaultFence, InputKey, Intent, Observer, Phase, PolicyState,
    Recovery, RecoveryHold, RecoveryStorage, Rollout, SessionMode, Source, StartupGrant, StartupGrantState,
    apply_status, automatic_recovery_allowed, begin_phone_key, guard_required,
    observer_proven, parse_status, provenance_gap, recovery_context_allowed,
    recovery_handoff_allowed, startup_context_allowed, suspend_recovery)
from onn_session_policy.recovery_state import RecoveryStateStore, RecoveryStateError
from test_morning_window import (starting, RUN, AndroidBoundary, ClientBoundary, MediaBoundary)
from test_school_banner import ForwardBoundary, NativeBoundary, native_proof, status_payload


WALL = 1_800_000_000_000
MONO = 10_000
REASON = "phone_device_added"


def live_start(wall=WALL, mono=MONO):
    return observer_proven(apply_status(PolicyState(), parse_status(starting(now=wall)), mono, 0), mono)


class RecoverySuspensionPolicyTests(unittest.TestCase):
    def test_soft_gap_keeps_physical_window_but_blocks_recovery_and_startup_authentication(self):
        state = suspend_recovery(live_start(), WALL, REASON)
        self.assertTrue(guard_required(state, MONO, WALL))
        self.assertFalse(recovery_context_allowed(state, MONO, WALL))
        grant = StartupGrant(StartupGrantState.PENDING, RUN, WALL, WALL+5000)
        state = replace(state, snapshot=replace(state.snapshot, startup_authentication=grant))
        self.assertFalse(startup_context_allowed(state, MONO, WALL, RUN))
        self.assertFalse(guard_required(state, MONO, state.snapshot.session.expires_at_ms))

    def test_observation_loss_and_actual_phone_override_still_release(self):
        state = suspend_recovery(live_start(), WALL, REASON)
        for changed in (provenance_gap(state), replace(state, observer=Observer.LOST),
                begin_phone_key(state, InputKey(Source.PHONE, 7, 116, 1, WALL), MONO),
                begin_phone_key(state, InputKey(Source.PHONE, 7, 172, 1, WALL), MONO)):
            self.assertFalse(guard_required(changed, MONO, WALL))
            self.assertFalse(recovery_context_allowed(changed, MONO, WALL))

    def test_fresh_same_run_status_and_proof_do_not_restore_recovery(self):
        state = suspend_recovery(live_start(), WALL, REASON)
        generation = state.recovery_generation
        state = observer_proven(apply_status(state, state.snapshot, MONO+100, 0), MONO+100)
        self.assertTrue(guard_required(state, MONO+100, WALL+100))
        self.assertFalse(recovery_handoff_allowed(state, MONO+100, WALL+100, 0, 0, 0, generation))
        self.assertEqual(RUN, state.recovery_hold.run_id)

    def next_run(self):
        state = suspend_recovery(live_start(), WALL, REASON)
        body = starting(now=WALL+20_000, run_id="next-scheduled-run")
        state = observer_proven(apply_status(state, parse_status(body), MONO+20_000, 0), MONO+20_000)
        return state

    def allowed(self, state, **changes):
        args = dict(now_ms=MONO+20_000, wall_ms=WALL+20_000,
            request_generation=state.phone_generation, observer_generation=state.observer_generation,
            request_posted_generation=state.posted_generation,
            request_recovery_generation=state.recovery_generation)
        args.update(changes)
        return recovery_handoff_allowed(state, **args)

    def test_only_new_distinct_signed_scheduled_admission_can_handoff(self):
        state = self.next_run()
        self.assertTrue(self.allowed(state))
        snapshot, banner = state.snapshot, state.snapshot.school_banner
        denied = (
            replace(state, recovery_storage=RecoveryStorage.UNAVAILABLE),
            replace(state, fault_fence=FaultFence.STOP_REQUIRED),
            replace(state, observer_at_ms=MONO),
            replace(state, recovery_proof_generation=0),
            replace(state, snapshot=replace(snapshot, session_mode=SessionMode.TEST)),
            replace(state, snapshot=replace(snapshot, rollout=Rollout.PREPARED)),
            replace(state, snapshot=replace(snapshot, school_banner=None)),
            replace(state, snapshot=replace(snapshot, school_banner=replace(banner, scheduled_admission=False))),
            replace(state, snapshot=replace(snapshot, school_banner=replace(banner, pipeline_diagnostic=True))),
            replace(state, snapshot=replace(snapshot, school_banner=replace(banner, diagnostic=True))),
            replace(state, snapshot=replace(snapshot, school_banner=replace(banner, run_id="another-run"))),
            replace(state, snapshot=replace(snapshot, school_banner=replace(banner, started_at_ms=WALL))),
            replace(state, phone_key_wall_ms=banner.started_at_ms),
            replace(state, phone_grace_until_ms=MONO+20_001),
            replace(state, intent=Intent.POWER_STOP),
            replace(state, phone_generation=1),
        )
        for item in denied:
            with self.subTest(item=item):
                self.assertFalse(self.allowed(item))

    def test_status_request_started_before_gap_or_phone_ack_cannot_release_hold(self):
        state = self.next_run()
        for args in ({"request_recovery_generation":0}, {"observer_generation":None},
                     {"request_posted_generation":None}, {"observer_generation":1}):
            self.assertFalse(self.allowed(state, **args))
        acknowledged = replace(state, phone_generation=1, posted_generation=1)
        self.assertFalse(self.allowed(acknowledged, request_generation=0))
        self.assertFalse(self.allowed(acknowledged, request_posted_generation=0))

    def test_gap_without_known_session_cannot_authorize_already_started_run(self):
        state = suspend_recovery(PolicyState(), WALL, "input_node_transient")
        self.assertIsNone(state.recovery_hold.run_id)
        state = observer_proven(apply_status(state, parse_status(starting(now=WALL)), MONO, 0), MONO)
        self.assertFalse(recovery_handoff_allowed(state, MONO, WALL, 0, 0, 0, 1))
        self.assertTrue(guard_required(state, MONO, WALL))
        self.assertFalse(automatic_recovery_allowed(state))

    def test_each_gap_fences_new_responses_and_never_moves_wall_cutoff_backwards(self):
        state = self.next_run()
        changed = suspend_recovery(state, WALL-100, "phone_device_removed")
        self.assertEqual("next-scheduled-run", changed.recovery_hold.run_id)
        self.assertEqual(WALL, changed.recovery_hold.since_wall_ms)
        self.assertEqual(state.recovery_generation+1, changed.recovery_generation)
        self.assertFalse(self.allowed(changed, request_recovery_generation=state.recovery_generation))


class RecoveryStateTests(unittest.TestCase):
    def test_real_private_roundtrip_and_durable_clear(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RecoveryStateStore(directory)
            self.assertIsNone(store.read())
            hold = RecoveryHold(RUN, WALL, REASON)
            store.write(hold)
            self.assertEqual(0o600, store.path.stat().st_mode & 0o777)
            self.assertLessEqual(store.path.stat().st_size, 512)
            self.assertEqual(hold, RecoveryStateStore(directory).read())
            store.write(None)
            self.assertIsNone(RecoveryStateStore(directory).read())
            self.assertEqual([store.path], list(Path(directory).iterdir()))

    def test_malformed_oversized_duplicate_and_insecure_records_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RecoveryStateStore(directory)
            for content in (b"{", b"x"*513, b'{"schema":1,"schema":1,"hold":null}',
                    b'{"schema":true,"hold":null}',
                    json.dumps({"schema":1,"hold":{"run_id":RUN,"since_wall_ms":True,"reason":REASON}}).encode()):
                store.path.write_bytes(content);store.path.chmod(0o600)
                with self.subTest(content=content[:60]), self.assertRaises(ValueError):store.read()
            store.write(RecoveryHold(None, WALL, REASON));store.path.chmod(0o644)
            with self.assertRaises(RecoveryStateError):store.read()
            store.path.unlink();store.path.symlink_to(Path(directory)/"missing")
            with self.assertRaises(OSError):store.read()


class RecoverySuspensionControllerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.client, self.android = ClientBoundary(), AndroidBoundary()
        self.config = Config(Path(self.temp.name), "/not-used", recovery_mode=RecoveryMode.ENABLED)
        self.c = Controller(self.config, self.android, self.client)
        self.c.guard = NativeBoundary(mono_ms())
        self.c.debugger_forward, self.c.media = ForwardBoundary(), MediaBoundary()
        self.install(self.c, starting())

    async def asyncTearDown(self):
        self.c.stop_requested.set()
        if self.c.recovery_task is not None:
            self.c.recovery_task.cancel()
            await asyncio.gather(self.c.recovery_task, return_exceptions=True)
        self.temp.cleanup()

    def install(self, controller, raw):
        now = mono_ms()
        self.android.status = raw
        controller.state = observer_proven(apply_status(controller.state, parse_status(raw), now,
            controller.state.phone_generation), now)
        controller.guard.monitor = native_proof(now)

    async def test_ordered_callback_cancels_recovery_before_wake_and_persists_hold(self):
        entered = asyncio.Event()
        async def pending_barrier(timeout=4.0):
            entered.set()
            await asyncio.Event().wait()
        self.c.guard.recovery_barrier = pending_barrier
        task = asyncio.create_task(self.c._recover(Recovery.POWER));self.c.recovery_task = task
        await asyncio.wait_for(entered.wait(), 1)
        await self.c.on_native_recovery_suspended(1, REASON)
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(task.cancelled())
        self.assertEqual([], self.android.calls)
        self.assertTrue(guard_required(self.c.state, mono_ms(), wall_ms()))
        self.assertEqual(self.c.state.recovery_hold, self.c.recovery_store.read())
        self.assertTrue(self.c.status()["recovery_suspended"])

    async def test_current_run_remains_blocked_after_controller_reconstruction_and_status(self):
        await self.c.on_native_recovery_suspended(1, REASON)
        second = Controller(self.config, self.android, self.client)
        self.install(second, starting())
        await second._maybe_handoff_recovery(0, 0, 0, 0)
        self.assertTrue(second.status()["recovery_suspended"])
        self.assertFalse(recovery_context_allowed(second.state, mono_ms(), wall_ms()))
        self.assertTrue(guard_required(second.state, mono_ms(), wall_ms()))

    async def test_suspension_blocks_new_pin_history_media_lease_and_playback_effects(self):
        await self.c.on_native_recovery_suspended(2, REASON)
        for reason in (Recovery.POWER, Recovery.INPUT, Recovery.PLAYBACK, Recovery.AUTHENTICATION):
            await self.c._recover(reason)
        await self.c._recover_startup(RUN)
        await self.c._publish_morning_history()
        await self.c._update_startup_lease()
        await self.c._update_school_lease()
        self.assertFalse(self.c._manual_authentication_allowed(0))
        self.assertEqual([], self.android.calls)
        self.assertEqual([], self.c.media.calls)
        self.assertEqual([], self.c.media.startup)
        self.assertEqual([], self.c.media.school)
        self.assertFalse(any(event.get("type") == "morning_history" for event in self.client.events))

    async def test_existing_media_lease_is_cleared_and_inflight_success_is_revoked(self):
        await self.c._update_startup_lease()
        self.assertTrue(self.c._startup_lease_armed)
        await self.c.on_native_recovery_suspended(1, REASON)
        await self.c._update_startup_lease()
        self.assertEqual((0, ""), self.c.media.startup[-1])
        self.assertFalse(self.c._startup_lease_armed)
        # A new, independently constructed run proves revocation after a reply
        # that races the ordered native event, not merely before dispatch.
        self.c.recovery_store.write(None)
        self.c.state = replace(self.c.state, recovery_hold=None)
        async def cdp(function, *args):
            if args[0] > 0:
                await self.c.on_native_recovery_suspended(2, REASON)
            return function(*args)
        self.c._run_cdp = cdp
        await self.c._update_startup_lease()
        self.assertEqual((0, ""), self.c.media.startup[-1])
        self.assertFalse(self.c._startup_lease_armed)

    async def test_phone_power_and_home_are_not_swallowed_after_soft_gap(self):
        await self.c.on_native_recovery_suspended(1, REASON)
        for code in (172, 116):
            await self.c.on_key(InputKey(Source.PHONE, 7, code, 1, wall_ms()))
            generation, event = self.c.phone_outbox.get_nowait()
            self.assertEqual(code, event["linux_code"])
            self.assertEqual(self.c.state.phone_generation, generation)
            self.c.phone_outbox.task_done()
        self.assertEqual(Intent.POWER_STOP, self.c.state.intent)
        self.assertFalse(guard_required(self.c.state, mono_ms(), wall_ms()))
        self.assertTrue(self.c.status()["recovery_suspended"])

    async def test_new_signed_run_clears_durably_but_failed_storage_cannot_clear(self):
        self.c.state = replace(self.c.state,
            recovery_hold=RecoveryHold("previous-run", wall_ms()-20_000, REASON))
        self.c.recovery_store.write(self.c.state.recovery_hold)
        await self.c._maybe_handoff_recovery(0, 0, 0, 0)
        self.assertFalse(self.c.status()["recovery_suspended"])
        self.assertIsNone(self.c.recovery_store.read())
        hold = RecoveryHold("previous-run", wall_ms()-20_000, REASON)
        self.c.state = replace(self.c.state, recovery_hold=hold)
        self.c.recovery_store.path.unlink();self.c.recovery_store.path.mkdir()
        await self.c._maybe_handoff_recovery(0, 0, 0, 0)
        self.assertEqual(hold, self.c.state.recovery_hold)
        self.assertEqual("persistence_unavailable", self.c.status()["recovery_suspension_reason"])
        self.assertTrue(guard_required(self.c.state, mono_ms(), wall_ms()))

    async def test_queued_parent_power_during_new_run_handoff_retains_hold(self):
        hold = RecoveryHold("previous-run", wall_ms()-20_000, REASON)
        self.c.state = replace(self.c.state, recovery_hold=hold)
        self.c.recovery_store.write(hold)
        async def drain(timeout=4.0):
            await self.c.on_key(InputKey(Source.PHONE, 7, 116, 1, wall_ms()))
            return True
        self.c.guard.recovery_barrier = drain
        await self.c._maybe_handoff_recovery(0, 0, 0, 0)
        self.assertEqual(hold, self.c.recovery_store.read())
        self.assertTrue(self.c.status()["recovery_suspended"])
        self.assertEqual(Intent.POWER_STOP, self.c.state.intent)
        self.assertFalse(guard_required(self.c.state, mono_ms(), wall_ms()))

    async def test_idle_empty_session_on_phone_hotplug_keeps_hold_storage_available(self):
        idle = status_payload(banner_phase="inactive", episode_phase="inactive", now=wall_ms())
        idle["session"].update(id="", video_id="")
        self.install(self.c, idle)
        for prior_id in (None, "previous-run"):
            with self.subTest(prior_id=prior_id):
                prior = RecoveryHold(prior_id, wall_ms() - 1000, REASON) if prior_id else None
                self.c.state = replace(self.c.state, recovery_hold=prior)
                await self.c.on_native_recovery_suspended(1, REASON)
                self.assertEqual(RecoveryStorage.READY, self.c.state.recovery_storage)
                self.assertEqual(prior_id, self.c.state.recovery_hold.run_id)
                self.assertEqual(self.c.state.recovery_hold, self.c.recovery_store.read())

    async def test_idle_hold_handoffs_at_genuine_starting_status_before_episode_exists(self):
        self.c.state = replace(self.c.state,
            recovery_hold=RecoveryHold(None, wall_ms()-20_000, "input_node_transient"))
        self.c.recovery_store.write(self.c.state.recovery_hold)
        raw = starting()
        # The canonical episode remains completed while the new signed morning
        # admission owns its separate STARTING identity and authentication grant.
        self.assertEqual("completed", raw["session"]["phase"])
        raw["startup_authentication"] = {"state":"pending", "run_id":RUN,
            "issued_wall_ms":wall_ms()-1000, "expires_at_ms":wall_ms()+3000}
        seen = []
        async def fetch():
            self.c.stop_requested.set()
            return parse_status(raw)
        async def startup(run):
            seen.append((run, self.c.recovery_store.read(), self.c.status()["recovery_suspended"]))
        self.client.status, self.c._recover_startup = fetch, startup
        await self.c._status_loop()
        self.assertIsNotNone(self.c.recovery_task)
        await self.c.recovery_task
        self.assertEqual([(RUN, None, False)], seen)
        self.assertTrue(guard_required(self.c.state, mono_ms(), wall_ms()))
        self.assertEqual(Phase.MORNING_STARTING, self.c.state.snapshot.session.phase)

    async def test_malformed_persisted_state_disables_recovery_without_disabling_guard(self):
        self.c.recovery_store.path.write_text("broken")
        self.c.recovery_store.path.chmod(0o600)
        second = Controller(self.config, self.android, self.client)
        self.install(second, starting())
        self.assertTrue(guard_required(second.state, mono_ms(), wall_ms()))
        self.assertFalse(recovery_context_allowed(second.state, mono_ms(), wall_ms()))
        self.assertEqual("persistence_unavailable", second.status()["recovery_suspension_reason"])

    async def test_failed_write_over_valid_clear_record_cannot_restore_recovery_after_restart(self):
        if os.geteuid() == 0:
            self.skipTest("requires ordinary user filesystem permissions")
        self.c.recovery_store.write(None)
        original = self.c.recovery_store.path.read_bytes()
        Path(self.temp.name).chmod(0o500)
        try:
            await self.c.on_native_recovery_suspended(1, REASON)
        finally:
            Path(self.temp.name).chmod(0o700)
        self.assertEqual(RecoveryStorage.UNAVAILABLE, self.c.state.recovery_storage)
        self.assertEqual(original, self.c.recovery_store.path.read_bytes())
        self.assertIsNone(self.c.recovery_store.read())
        restarted = Controller(self.config, self.android, self.client)
        # run() invokes this under the sole-controller lock, before its tasks.
        restarted._load_recovery_hold(startup=True)
        self.install(restarted, starting())
        await restarted._maybe_handoff_recovery(0, 0, 0, 0)
        self.assertEqual("controller_restart", restarted.status()["recovery_suspension_reason"])
        self.assertTrue(guard_required(restarted.state, mono_ms(), wall_ms()))
        self.assertFalse(recovery_context_allowed(restarted.state, mono_ms(), wall_ms()))

    async def test_process_start_fences_existing_run_even_with_missing_or_old_hold_record(self):
        for prior in (None, RecoveryHold("old-run", wall_ms()-30_000, REASON)):
            if prior is None:
                self.c.recovery_store.path.unlink(missing_ok=True)
            else:
                self.c.recovery_store.write(prior)
            self.c._load_recovery_hold(startup=True)
            self.install(self.c, starting())
            await self.c._maybe_handoff_recovery(0, 0, 0, 0)
            self.assertTrue(self.c.status()["recovery_suspended"])
            self.assertTrue(guard_required(self.c.state, mono_ms(), wall_ms()))

    async def test_genuine_new_admission_after_process_start_releases_startup_fence(self):
        self.c._load_recovery_hold(startup=True)
        raw = starting(now=self.c._started_wall_ms+1001, run_id="new-morning-after-launch")
        self.install(self.c, raw)
        await self.c._maybe_handoff_recovery(0, 0, 0, 0)
        self.assertFalse(self.c.status()["recovery_suspended"])
        self.assertIsNone(self.c.recovery_store.read())
        self.assertTrue(recovery_context_allowed(self.c.state, mono_ms(), wall_ms()))


if __name__ == "__main__":
    unittest.main()
