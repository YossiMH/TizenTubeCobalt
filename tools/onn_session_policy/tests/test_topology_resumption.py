"""Same-run recovery requires live continuity, never attachment alone."""
import asyncio
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from onn_session_policy.controller import Config, Controller, RecoveryMode
from onn_session_policy.adapters import GuardPhase, NativeHealth
from onn_session_policy.native_protocol import LeasePhase, MonitorPhase, MonitorState, WatchPhase
from onn_session_policy.policy import (
    Activity, Availability, Authentication, FaultFence, InputKey, Intent,
    Observation, Phase, Playback, Playing, PolicyState, Power, RecoveryHold,
    RecoveryStorage, Rollout, SessionMode, Source, TopologyRecoveryTicket,
    apply_status, automatic_recovery_allowed, observer_proven, parse_status,
    suspend_recovery, topology_recovery_resume_allowed,
)
from test_morning_window import starting, RUN, VIDEO, PLAYER, AndroidBoundary


WALL = 1_800_000_000_000
MONO = 10_000
AWAKE = Observation(Activity.ACTIVE, Power.AWAKE, Power.AWAKE, Power.AWAKE)


def payload(school=False):
    value = starting(now=WALL)
    value["session"].update(id=RUN, video_id=VIDEO, phase="active", expires_at_ms=WALL+180000,
                            position_seconds=60, duration_seconds=3600)
    value["school_banner"].update(phase="active" if school else "waiting", video_id=VIDEO,
                                  overlay_visible=school, protection_ready=True)
    return value


def settled_state():
    state = observer_proven(apply_status(PolicyState(), parse_status(payload()), MONO, 0), MONO)
    state = suspend_recovery(state, WALL, "phone_device_added")
    ticket = TopologyRecoveryTicket(state.recovery_hold, 0, 0, state.recovery_generation, 1, MONO)
    state = observer_proven(apply_status(state, state.snapshot, MONO+8000, 0), MONO+8000)
    return state, ticket


class TopologyResumptionPolicyTests(unittest.TestCase):
    def test_settled_same_run_authorization_gate_and_required_boundaries(self):
        state, ticket = settled_state()
        allowed = lambda value=state, proof=ticket: topology_recovery_resume_allowed(value, proof, MONO+8000, WALL+8000)
        self.assertTrue(allowed())
        snapshot, banner = state.snapshot, state.snapshot.school_banner
        cases = (
            replace(state, availability=Availability.CACHE),
            replace(state, recovery_storage=RecoveryStorage.UNAVAILABLE),
            replace(state, fetched_at_ms=MONO),
            replace(state, observer_at_ms=MONO),
            replace(state, intent=Intent.PENDING),
            replace(state, intent=Intent.POWER_STOP),
            replace(state, phone_generation=1),
            replace(state, phone_status_generation=-1),
            replace(state, observer_generation=1),
            replace(state, recovery_proof_generation=0),
            replace(state, fault_fence=FaultFence.STOP_REQUIRED),
            replace(state, blocked_session_id=RUN),
            replace(state, snapshot=replace(snapshot, rollout=Rollout.PREPARED)),
            replace(state, snapshot=replace(snapshot, session_mode=SessionMode.TEST)),
            replace(state, snapshot=replace(snapshot, authentication=Authentication.REQUIRED)),
            replace(state, snapshot=replace(snapshot, session=replace(snapshot.session, phase=Phase.PHONE_PAUSED))),
            replace(state, snapshot=replace(snapshot, school_banner=replace(banner, scheduled_admission=False))),
            replace(state, snapshot=replace(snapshot, school_banner=replace(banner, diagnostic=True))),
            replace(state, snapshot=replace(snapshot, school_banner=replace(banner, pipeline_diagnostic=True))),
        )
        for value in cases:
            with self.subTest(value=value): self.assertFalse(allowed(value))
        self.assertFalse(topology_recovery_resume_allowed(state,ticket,MONO+7999,WALL+8000))
        self.assertFalse(topology_recovery_resume_allowed(state,ticket,MONO+8000,WALL+7999))
        self.assertFalse(allowed(proof=replace(ticket,hold=replace(ticket.hold,reason="controller_restart"))))

    def test_hotplug_cannot_relabel_controller_restart_or_unknown_history_hold(self):
        state, _ = settled_state()
        for reason in ("controller_restart", "input_node_transient", "input_node_unclassified"):
            prior = RecoveryHold(RUN,WALL,reason)
            changed = suspend_recovery(replace(state,recovery_hold=prior),WALL+1000,"phone_device_added")
            self.assertEqual(reason,changed.recovery_hold.reason)


class LiveClient:
    def __init__(self, raw): self.raw, self.reads = raw, 0
    async def status(self):
        self.reads += 1
        return parse_status(self.raw)


class WatchedNative:
    phase = GuardPhase.RUNNING
    last_error = {}
    def __init__(self): self.monitor, self.barriers, self.on_barrier = None, 0, None
    async def recovery_barrier(self, timeout=4.0):
        self.barriers += 1
        if self.on_barrier is not None: await self.on_barrier()
        return True


class TopologyResumptionControllerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.now, self.wall = MONO, WALL
        self.clock = patch("onn_session_policy.controller.mono_ms", side_effect=lambda:self.now)
        self.wallclock = patch("onn_session_policy.controller.wall_ms", side_effect=lambda:self.wall)
        self.clock.start();self.wallclock.start()
        self.client, self.android = LiveClient(payload()), AndroidBoundary()
        self.c = Controller(Config(Path(self.temp.name),"/not-used",recovery_mode=RecoveryMode.ENABLED),
                            self.android,self.client)
        self.c.guard = WatchedNative()
        self.refresh()

    async def asyncTearDown(self):
        self.c.stop_requested.set()
        self.wallclock.stop();self.clock.stop();self.temp.cleanup()

    def refresh(self, delta=0, phones=("7",), generation=0):
        self.now += delta;self.wall += delta
        self.c.state = observer_proven(apply_status(self.c.state,parse_status(self.client.raw),self.now,
            self.c.state.phone_generation,self.c.state.observer_generation,
            request_posted_generation=self.c.state.posted_generation),self.now)
        self.c.guard.monitor = MonitorState(phase=MonitorPhase.LIVE,phone_inputs=phones,
            physical_grabs=("8",),response_ms=self.now,lease=LeasePhase.ARMED,
            protocol_version=4,topology_generation=generation,watch=WatchPhase.SETTLED)

    async def gap(self, reason="phone_device_added"):
        await self.c.on_native_recovery_suspended(1,reason)
        self.c.guard.monitor = replace(self.c.guard.monitor,topology_generation=1,watch=WatchPhase.PENDING)

    async def sample(self, position, observation=AWAKE, playing=Playing.PLAYING):
        prepared = await self.c._prepare_topology_recovery_observation()
        playback = Playback(VIDEO,position,playing,self.wall,3600)
        await self.c._consider_topology_recovery_observation(prepared,observation,playback,self.now)
        return prepared

    async def test_connect_without_key_suspends_then_two_moving_samples_resume_durably(self):
        await self.gap()
        self.assertFalse(automatic_recovery_allowed(self.c.state))
        self.refresh(7999,generation=1)
        self.assertIsNone(await self.sample(70))
        self.refresh(1,generation=1)
        self.assertIsNotNone(await self.sample(71))
        self.assertIsNotNone(self.c.recovery_store.read())
        self.refresh(1000,generation=1)
        await self.sample(72)
        self.assertTrue(automatic_recovery_allowed(self.c.state))
        self.assertIsNone(self.c.recovery_store.read())
        self.assertEqual(3,self.c.guard.barriers)
        self.assertEqual(2,self.client.reads)
        self.assertEqual([],self.android.calls)

    async def test_disconnect_with_continuous_settled_empty_watch_can_resume(self):
        await self.gap("phone_device_removed")
        self.refresh(8000,phones=(),generation=1)
        await self.sample(71)
        self.refresh(1000,phones=(),generation=1)
        await self.sample(72)
        self.assertTrue(automatic_recovery_allowed(self.c.state))

    async def test_powered_off_observation_disqualifies_ticket_even_if_later_awake(self):
        await self.gap();self.refresh(8000,generation=1)
        asleep=Observation(Activity.INACTIVE,Power.ASLEEP,Power.ASLEEP,Power.ASLEEP)
        await self.sample(71,asleep)
        for position in (72,73):
            self.refresh(1000,generation=1);await self.sample(position)
        self.assertFalse(automatic_recovery_allowed(self.c.state))
        self.assertIsNotNone(self.c.recovery_store.read())
        self.assertEqual([],self.android.calls)

    async def test_unknown_power_disqualifies_even_later_hotplug(self):
        await self.gap();self.refresh(8000,generation=1)
        await self.sample(71,Observation())
        self.refresh(1000,generation=1);await self.sample(72)
        self.assertFalse(automatic_recovery_allowed(self.c.state))
        # A new hotplug cannot reconstruct lost continuity after an unknown sample.
        await self.gap();self.refresh(8000,generation=1)
        await self.sample(72)
        self.assertFalse(automatic_recovery_allowed(self.c.state))

    async def test_paused_playback_disqualifies_even_later_moving_samples(self):
        await self.gap();self.refresh(8000,generation=1)
        await self.sample(71,playing=Playing.PAUSED)
        for position in (72,73):
            self.refresh(1000,generation=1);await self.sample(position)
        self.assertFalse(automatic_recovery_allowed(self.c.state))

    async def test_parent_navigation_invalidates_ticket_even_after_pending_intent_clears(self):
        await self.gap();self.refresh(8000,generation=1);await self.sample(71)
        await self.c.on_key(InputKey(Source.PHONE,7,172,1,self.wall))
        self.assertIsNone(self.c._topology_resume)
        self.c.state=replace(self.c.state,intent=Intent.NONE,
                             posted_generation=self.c.state.phone_generation,
                             phone_status_generation=self.c.state.phone_generation)
        while not self.c.phone_outbox.empty():self.c.phone_outbox.get_nowait();self.c.phone_outbox.task_done()
        for position in (72,73):
            self.refresh(9000,generation=1);await self.sample(position)
        self.assertFalse(automatic_recovery_allowed(self.c.state))

    async def test_same_position_is_not_moving_playback_proof(self):
        await self.gap();self.refresh(8000,generation=1);await self.sample(71)
        self.refresh(1000,generation=1);await self.sample(71)
        self.assertFalse(automatic_recovery_allowed(self.c.state))

    async def test_parent_power_during_final_drain_preserves_hold_and_cancellation(self):
        await self.gap();self.refresh(8000,generation=1);await self.sample(71)
        self.refresh(1000,generation=1)
        async def key_on_final():
            if self.c.guard.barriers == 3:
                await self.c.on_key(InputKey(Source.PHONE,7,116,1,self.wall))
        self.c.guard.on_barrier=key_on_final
        await self.sample(72)
        self.assertEqual(Intent.POWER_STOP,self.c.state.intent)
        self.assertIsNotNone(self.c.recovery_store.read())
        self.assertFalse(automatic_recovery_allowed(self.c.state))
        self.assertIsNone(self.c._topology_resume)

    async def test_restart_hold_or_reconstructed_topology_has_no_same_run_ticket(self):
        self.c._load_recovery_hold(startup=True)
        self.refresh();await self.gap();self.refresh(8000,generation=1)
        self.assertEqual("controller_restart",self.c.state.recovery_hold.reason)
        self.assertIsNone(await self.sample(71))
        self.assertFalse(automatic_recovery_allowed(self.c.state))

    async def test_actual_active_school_overlay_needs_two_known_power_samples(self):
        self.client.raw=payload(school=True);self.refresh()
        # Overlay visibility is canonical proof; the overlay need not own foreground.
        self.client.raw["foreground_package"]="dev.yossi.onnkeyguard"
        await self.gap();self.refresh(8000,generation=1);await self.sample(0)
        self.assertFalse(automatic_recovery_allowed(self.c.state))
        self.refresh(1000,generation=1);await self.sample(0)
        self.assertTrue(automatic_recovery_allowed(self.c.state))

    async def test_monitor_fault_after_first_sample_cannot_resume(self):
        await self.gap();self.refresh(8000,generation=1);await self.sample(71)
        await self.c.on_native_fault("native_input_error")
        self.refresh(1000,generation=1);await self.sample(72)
        self.assertFalse(automatic_recovery_allowed(self.c.state))
        self.assertIsNone(self.c._topology_resume)


if __name__ == "__main__": unittest.main()
