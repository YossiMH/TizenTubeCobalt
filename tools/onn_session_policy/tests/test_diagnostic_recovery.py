"""Finite operator diagnostic authority retains the durable production hold."""
from dataclasses import replace
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from onn_session_policy.controller import Config, Controller, RecoveryMode
from onn_session_policy.diagnostic_recovery import (DiagnosticPhase, DiagnosticRecoveryGrant,
    claim_allowed, parse_arm_request)
from onn_session_policy.native_protocol import event, requested, started
from onn_session_policy.policy import (InputKey, Phase, PolicyState, Recovery, RecoveryHold,
    RecoveryStorage, Source, StartupGrantState, apply_status,
    automatic_recovery_allowed, guard_required, observer_proven, parse_status,
    recovery_context_allowed, recovery_handoff_allowed, startup_context_allowed)
from test_morning_window import starting, AndroidBoundary, ClientBoundary, MediaBoundary
from test_school_banner import ForwardBoundary, NativeBoundary


WALL = 1_800_000_000_000
MONO = 50_000
RUN = "12345678-1234-1234-1234-123456789abc"
OLD = "closed-physical-test"
HOLD = RecoveryHold(OLD, WALL-10_000, "phone_device_removed")


def diagnostic_start(wall=WALL):
    body = starting(now=wall, run_id=RUN, started_at_ms=wall,
        startup_deadline_ms=wall+300_000, fallback_at_ms=wall+120_000,
        expires_at_ms=wall+160_000, pipeline_diagnostic=True,
        diagnostic_alarm_wall_ms=wall, diagnostic_run_id=RUN)
    body["session"].update(id=OLD, phase="phone_stopped", expires_at_ms=wall-1000)
    body["startup_authentication"] = dict(state="pending", run_id=RUN,
        issued_wall_ms=wall, expires_at_ms=wall+5000)
    return body


def claimed_state():
    state = observer_proven(apply_status(PolicyState(recovery_hold=HOLD),
        parse_status(diagnostic_start()), MONO, 0), MONO)
    grant = DiagnosticRecoveryGrant(WALL, WALL-5000, MONO-5000,
        WALL+175_000, MONO+175_000, HOLD, 0, 0, 0, OLD, None,
        phase=DiagnosticPhase.CLAIMED, run_id=RUN, cutoff_wall_ms=WALL+160_000,
        run_started_wall_ms=WALL)
    return replace(state, diagnostic_grant=grant)


class DiagnosticAuthorityPolicyTests(unittest.TestCase):
    def test_claimed_exact_diagnostic_allows_startup_while_preserving_production_hold(self):
        state = claimed_state()
        self.assertTrue(guard_required(state, MONO, WALL))
        self.assertTrue(recovery_context_allowed(state, MONO, WALL),
            "explicitly authorized exact diagnostic must pass the automatic recovery gate")
        self.assertTrue(startup_context_allowed(state, MONO, WALL, RUN))
        self.assertEqual(HOLD, state.recovery_hold)
        self.assertFalse(automatic_recovery_allowed(state),
            "unscoped/manual authority must retain the production hold")
        self.assertFalse(recovery_handoff_allowed(state, MONO, WALL, 0, 0, 0, 0),
            "diagnostic never retires a production hold")

    def test_unarmed_and_held_production_run_remain_denied(self):
        state = claimed_state()
        self.assertFalse(recovery_context_allowed(replace(state, diagnostic_grant=None), MONO, WALL))
        old = replace(state.snapshot.session, id=OLD)
        self.assertFalse(recovery_context_allowed(replace(state,
            snapshot=replace(state.snapshot, session=old)), MONO, WALL))

    def test_claim_requires_exact_alarm_run_scope_and_fresh_original_startup_bound(self):
        state = claimed_state()
        state = replace(state, diagnostic_grant=replace(state.diagnostic_grant,
            phase=DiagnosticPhase.ARMED, run_id=None, cutoff_wall_ms=0, run_started_wall_ms=0))
        def allowed(current):
            return claim_allowed(current, MONO, WALL, 0, 0, 0, 0)
        self.assertTrue(allowed(state))
        snapshot, banner, startup = state.snapshot, state.snapshot.school_banner, state.snapshot.startup_authentication
        for changes in ({"diagnostic_alarm_wall_ms":WALL+1}, {"diagnostic_run_id":OLD},
                {"pipeline_diagnostic":False}, {"diagnostic":True}, {"scheduled_admission":False},
                {"expires_at_ms":WALL+180_000}, {"started_at_ms":WALL-1001}, {"run_id":OLD}):
            with self.subTest(banner=changes):
                self.assertFalse(allowed(replace(state, snapshot=replace(snapshot,
                    school_banner=replace(banner, **changes)))))
        for phase in (StartupGrantState.PENDING, StartupGrantState.CONSUMED, StartupGrantState.SUCCEEDED):
            current = replace(state, snapshot=replace(snapshot,
                startup_authentication=replace(startup, state=phase)))
            self.assertTrue(allowed(current))
        for changes in ({"state":StartupGrantState.STOPPED}, {"state":StartupGrantState.EXPIRED},
                {"run_id":OLD}, {"state":StartupGrantState.SUCCEEDED,"expires_at_ms":WALL},
                {"state":StartupGrantState.SUCCEEDED,"expires_at_ms":WALL+5001},
                {"state":StartupGrantState.SUCCEEDED,"issued_wall_ms":WALL+1001}):
            with self.subTest(startup=changes):
                self.assertFalse(allowed(replace(state, snapshot=replace(snapshot,
                    startup_authentication=replace(startup, **changes)))))

    def test_request_has_exact_bounded_typed_fields(self):
        request = dict(schema=1, scheduled_wall_ms=WALL, duration_seconds=180, expected_hold_run_id=OLD)
        self.assertEqual(request, parse_arm_request(json.dumps(request)))
        for changes in ({"schema":True}, {"duration_seconds":True}, {"duration_seconds":29},
                {"duration_seconds":181}, {"scheduled_wall_ms":-1}, {"expected_hold_run_id":"bad run"},
                {"extra":"field"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                parse_arm_request(json.dumps({**request, **changes}))
        with self.assertRaises(ValueError):
            parse_arm_request('{"schema":1,"schema":1}')


def proof4(now):
    monitor = event(started(now), {"kind":"ready", "version":4}, now).state
    monitor = event(monitor, {"kind":"device", "source":"phone", "input_id":7,
        "name":"virtual-remote", "bus":6, "vendor":0x18d1, "product":0x0100}, now).state
    return event(requested(monitor, now), {"kind":"status", "lease":"disarmed", "volume":"absent",
        "boottime_ms":now, "input_watch":"healthy", "topology":"settled", "topology_generation":0,
        "phone_inputs":[7]}, now).state


class DiagnosticClient(ClientBoundary):
    async def status(self):
        return parse_status(self.raw)


class DiagnosticAndroid(AndroidBoundary):
    async def admin(self, command):
        if command == "authenticate_startup_begin":
            self.calls.append(command)
            return {"state":"succeeded"}
        if command == "recover":
            self.calls.append(command)
            return {"ok":True}
        return await super().admin(command)


class DiagnosticControllerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = [MONO-5000, WALL-5000]
        self.patches = [patch("onn_session_policy.controller.mono_ms", side_effect=lambda:self.clock[0]),
                        patch("onn_session_policy.controller.wall_ms", side_effect=lambda:self.clock[1])]
        for item in self.patches:item.start()
        self.temp = tempfile.TemporaryDirectory()
        self.android, self.client = DiagnosticAndroid(), DiagnosticClient()
        self.c = Controller(Config(Path(self.temp.name), "/not-used", recovery_mode=RecoveryMode.ENABLED),
                            self.android, self.client)
        self.c.guard = NativeBoundary(self.clock[0])
        self.c.debugger_forward, self.c.media = ForwardBoundary(), MediaBoundary()
        self.c.recovery_store.write(HOLD)
        self.c.state = replace(self.c.state, recovery_hold=HOLD)
        self.hold_bytes = self.c.recovery_store.path.read_bytes()
        self.old = diagnostic_start()
        self.old["session_mode"] = "test"
        self.old["school_banner"].update(phase="dismissed", run_id="prior-morning",
                                        protection_ready=False, reason="session_disabled")
        self.old.pop("startup_authentication")
        self.install(self.old)

    async def asyncTearDown(self):
        self.c.stop_requested.set()
        for task in (self.c.recovery_task, self.c._diagnostic_cleanup_task,
                     getattr(self.c,"_diagnostic_retiring_task",None)):
            if task is not None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self.temp.cleanup()
        for item in reversed(self.patches):item.stop()

    def install(self, body):
        self.client.raw = deepcopy(body)
        self.android.status = deepcopy(body)
        self.c.state = observer_proven(apply_status(self.c.state, parse_status(body), self.clock[0],
            self.c.state.phone_generation, self.c.state.observer_generation,
            request_posted_generation=self.c.state.posted_generation), self.clock[0])
        self.c.guard.monitor = proof4(self.clock[0])

    def request(self, **changes):
        return json.dumps({"schema":1,"scheduled_wall_ms":WALL,"duration_seconds":180,
                          "expected_hold_run_id":OLD,**changes})

    async def arm(self):
        reply = await self.c._arm_morning_diagnostic(self.request())
        self.assertEqual("armed", reply.get("diagnostic_recovery", {}).get("phase"), reply)
        return reply

    async def claim(self, body=None):
        await self.arm()
        self.clock[:] = [MONO, WALL]
        self.install(body or diagnostic_start())
        await self.c._maybe_claim_diagnostic(0, 0, 0, 0)
        self.assertEqual(DiagnosticPhase.CLAIMED, self.c.state.diagnostic_grant.phase)

    async def test_command_arms_only_after_drain_and_cancel_is_idempotent(self):
        class Writer:
            def __init__(self):self.data=b""
            def write(self,data):self.data+=data
            async def drain(self):pass
            def close(self):pass
            async def wait_closed(self):pass
        async def command(line):
            reader, writer = asyncio.StreamReader(), Writer()
            reader.feed_data((line+"\n").encode());reader.feed_eof()
            await self.c._control(reader,writer)
            return json.loads(writer.data)
        response = await command("arm-morning-diagnostic "+self.request())
        self.assertEqual("armed",response["diagnostic_recovery"]["phase"])
        self.assertEqual(1,self.c.guard.barriers)
        self.assertFalse(automatic_recovery_allowed(self.c.state,self.clock[0],self.clock[1],OLD))
        first = await command("cancel-morning-diagnostic")
        second = await command("cancel-morning-diagnostic")
        self.assertEqual(first,second)
        self.assertEqual("operator_cancelled",first["diagnostic_recovery"]["reason"])
        self.assertEqual([],self.android.calls)
        self.assertEqual(self.hold_bytes,self.c.recovery_store.path.read_bytes())

    async def test_arm_revalidates_phone_hold_and_epochs_after_ordered_drain(self):
        async def barrier(timeout=4):
            await self.c.on_native_recovery_suspended(1,"phone_device_added")
            return True
        self.c.guard.recovery_barrier=barrier
        response=await self.c._arm_morning_diagnostic(self.request())
        self.assertEqual("diagnostic_barrier_changed",response["error"])
        self.assertIsNone(self.c.state.diagnostic_grant)

    async def test_arm_denies_wrong_hold_live_session_and_past_or_far_alarm(self):
        base=json.loads(self.request())
        for changes in ({"expected_hold_run_id":"other"},{"scheduled_wall_ms":self.clock[1]},
                        {"scheduled_wall_ms":self.clock[1]+60_001}):
            response=await self.c._arm_morning_diagnostic(json.dumps({**base,**changes}))
            self.assertEqual("diagnostic_not_authorized",response["error"])
        active=deepcopy(self.old);active["session"].update(phase="active",expires_at_ms=WALL+5000)
        self.install(active)
        response=await self.c._arm_morning_diagnostic(self.request())
        self.assertEqual("diagnostic_not_authorized",response["error"])
        self.assertEqual(0,self.c.guard.barriers)

    async def test_full_startup_auth_history_lease_and_foreground_effects_preserve_hold(self):
        await self.claim()
        self.assertEqual(2,self.c.guard.barriers)
        await self.c._recover_startup(RUN)
        await self.c._publish_morning_history()
        await self.c._update_startup_lease()
        await self.c._recover(Recovery.PLAYBACK)
        self.assertIn("authenticate_startup_begin",self.android.calls)
        self.assertIn("morning_recover",self.android.calls)
        self.assertTrue(any(item["type"]=="morning_history" and item["state"]=="ready" for item in self.client.events))
        self.assertTrue(self.c.media.startup and self.c.media.startup[-1][0]>WALL)
        self.assertFalse(self.c._manual_authentication_allowed(0))
        self.assertEqual(self.hold_bytes,self.c.recovery_store.path.read_bytes())
        self.assertEqual(HOLD,self.c.state.recovery_hold)

    async def test_same_signed_run_enters_episode_and_cancel_clears_owned_media_lease(self):
        await self.claim();await self.c._update_startup_lease()
        body=diagnostic_start()
        body["school_banner"].update(phase="waiting",video_id="abcdefghijk",protection_ready=False)
        body["session"].update(id=RUN,video_id="abcdefghijk",phase="active",expires_at_ms=WALL+160_000)
        self.clock[:]=[MONO+1000,WALL+1000];self.install(body)
        await self.c._update_school_lease()
        await self.c._update_startup_lease()
        await self.c._recover(Recovery.PLAYBACK)
        self.assertIn("recover",self.android.calls)
        self.assertTrue(self.c.media.school[-1][0]>WALL)
        self.assertEqual((0,""),self.c.media.startup[-1])
        await self.c._cancel_morning_diagnostic()
        self.assertEqual((0,"",False),self.c.media.school[-1])
        self.assertEqual(self.hold_bytes,self.c.recovery_store.path.read_bytes())

    async def test_succeeded_before_first_poll_can_claim_but_cannot_enter_pin(self):
        body=diagnostic_start();body["startup_authentication"]["state"]="succeeded"
        await self.claim(body)
        await self.c._recover_startup(RUN)
        self.assertNotIn("authenticate_startup_begin",self.android.calls)
        await self.c._publish_morning_history()
        self.assertTrue(self.client.events)

    async def test_phone_queued_during_claim_drain_terminally_revokes(self):
        await self.arm();self.clock[:]=[MONO,WALL];self.install(diagnostic_start())
        async def barrier(timeout=4):
            await self.c.on_key(InputKey(Source.PHONE,7,116,1,WALL))
            return True
        self.c.guard.recovery_barrier=barrier
        await self.c._maybe_claim_diagnostic(0,0,0,0)
        self.assertEqual(DiagnosticPhase.REVOKED,self.c.state.diagnostic_grant.phase)
        self.assertFalse(recovery_context_allowed(self.c.state,MONO,WALL))
        self.assertEqual(self.hold_bytes,self.c.recovery_store.path.read_bytes())

    async def test_stale_status_request_cannot_claim(self):
        await self.arm();self.clock[:]=[MONO,WALL];self.install(diagnostic_start())
        for args in ((0,1,0,0),(0,0,None,0),(0,0,0,1)):
            await self.c._maybe_claim_diagnostic(*args)
            self.assertEqual(DiagnosticPhase.ARMED,self.c.state.diagnostic_grant.phase)
        self.assertEqual(1,self.c.guard.barriers)

    async def test_expiry_cancels_pending_recovery_and_clears_owned_leases(self):
        await self.claim();await self.c._update_startup_lease()
        pending=asyncio.create_task(asyncio.Event().wait());self.c.recovery_task=pending
        await asyncio.sleep(0)
        self.clock[:]=[MONO+160_000,WALL+160_000]
        self.c._reconcile_diagnostic()
        await asyncio.gather(pending,return_exceptions=True)
        await self.c._diagnostic_cleanup_task
        self.assertTrue(pending.cancelled())
        self.assertEqual("expired",self.c.state.diagnostic_grant.reason)
        self.assertEqual((0,""),self.c.media.startup[-1])
        self.assertEqual(self.hold_bytes,self.c.recovery_store.path.read_bytes())

    async def test_observed_clock_rollback_is_terminal_after_clock_catches_up(self):
        await self.claim()
        self.c._reconcile_diagnostic()
        self.clock[1]=WALL-1
        self.c._reconcile_diagnostic()
        self.assertEqual("clock_rollback",self.c.state.diagnostic_grant.reason)
        self.clock[1]=WALL+1;self.install(diagnostic_start())
        await self.c._maybe_claim_diagnostic(0,0,0,0)
        self.assertEqual(DiagnosticPhase.REVOKED,self.c.state.diagnostic_grant.phase)
        self.assertFalse(recovery_context_allowed(self.c.state,self.clock[0],self.clock[1]))

    async def test_old_terminal_wait_is_allowed_but_other_admission_revokes(self):
        await self.arm();self.c._reconcile_diagnostic()
        self.assertEqual(DiagnosticPhase.ARMED,self.c.state.diagnostic_grant.phase)
        self.clock[:]=[MONO,WALL]
        body=diagnostic_start();body["school_banner"]["diagnostic_alarm_wall_ms"]+=1
        self.install(body);self.c._reconcile_diagnostic()
        self.assertEqual("unexpected_run",self.c.state.diagnostic_grant.reason)
        self.install(diagnostic_start());await self.c._maybe_claim_diagnostic(0,0,0,0)
        self.assertEqual(DiagnosticPhase.REVOKED,self.c.state.diagnostic_grant.phase)

    async def test_terminal_run_never_restores_claim(self):
        await self.claim()
        body=diagnostic_start();body["school_banner"].update(phase="dismissed",protection_ready=False)
        body["session"]["id"]=RUN
        self.install(body);self.c._reconcile_diagnostic()
        self.assertEqual(DiagnosticPhase.REVOKED,self.c.state.diagnostic_grant.phase)
        self.install(diagnostic_start());await self.c._maybe_claim_diagnostic(0,0,0,0)
        self.assertFalse(recovery_context_allowed(self.c.state,MONO,WALL))
        self.assertEqual(self.hold_bytes,self.c.recovery_store.path.read_bytes())

    async def test_hard_observer_fault_cancels_pending_command_and_keeps_hold(self):
        await self.claim()
        entered=asyncio.Event()
        async def barrier(timeout=4):
            entered.set()
            await asyncio.Event().wait()
        self.c.guard.recovery_barrier=barrier
        pending=asyncio.create_task(self.c._recover(Recovery.PLAYBACK));self.c.recovery_task=pending
        await asyncio.wait_for(entered.wait(),1)
        await self.c.on_native_fault("native_status_stale")
        await asyncio.gather(pending,return_exceptions=True)
        self.assertTrue(pending.cancelled())
        self.assertEqual("observer_lost",self.c.state.diagnostic_grant.reason)
        self.assertEqual([],self.android.calls)
        self.assertEqual(self.hold_bytes,self.c.recovery_store.path.read_bytes())

    async def test_topology_revokes_claim_and_fresh_proof_cannot_restore_it(self):
        await self.claim();await self.c._update_startup_lease()
        await self.c.on_native_recovery_suspended(1,"phone_device_removed")
        await self.c._diagnostic_cleanup_task
        self.assertEqual("topology_changed",self.c.state.diagnostic_grant.reason)
        self.assertEqual((0,""),self.c.media.startup[-1])
        self.install(diagnostic_start());await self.c._maybe_claim_diagnostic(0,0,0,self.c.state.recovery_generation)
        self.assertEqual(DiagnosticPhase.REVOKED,self.c.state.diagnostic_grant.phase)
        self.assertFalse(recovery_context_allowed(self.c.state,MONO,WALL))

    async def test_topology_and_parent_home_revoke_before_further_effects(self):
        await self.claim();await self.c._update_startup_lease()
        await self.c.on_key(InputKey(Source.PHONE,7,172,1,WALL))
        await self.c._diagnostic_cleanup_task
        self.assertEqual("phone_override",self.c.state.diagnostic_grant.reason)
        self.assertEqual((0,""),self.c.media.startup[-1])
        count=len(self.c.media.calls)
        await self.c._publish_morning_history()
        self.assertEqual(count,len(self.c.media.calls))
        await self.c.on_native_recovery_suspended(1,"phone_device_removed")
        self.assertEqual(DiagnosticPhase.REVOKED,self.c.state.diagnostic_grant.phase)

    async def test_restart_has_no_diagnostic_authority_and_retains_original_hold(self):
        await self.claim()
        other=Controller(self.c.config,self.android,self.client)
        other._load_recovery_hold(startup=True)
        self.assertIsNone(other.state.diagnostic_grant)
        self.assertFalse(automatic_recovery_allowed(other.state,MONO,WALL,RUN))
        self.assertEqual(self.hold_bytes,other.recovery_store.path.read_bytes())

    async def test_monotonic_deadline_and_rollback_are_terminal(self):
        await self.claim()
        original=self.c.state
        for at,reason in ((original.diagnostic_grant.deadline_mono_ms,"expired"),
                          (original.diagnostic_grant.checked_mono_ms-1,"clock_rollback")):
            with self.subTest(reason=reason):
                self.c.state=original;self.clock[:]=[at,WALL]
                self.c._reconcile_diagnostic()
                self.assertEqual(reason,self.c.state.diagnostic_grant.reason)
                self.clock[:]=[MONO,WALL];self.install(diagnostic_start())
                self.assertFalse(recovery_context_allowed(self.c.state,MONO,WALL))

    async def test_full_hold_or_storage_change_revokes_even_without_epoch_change(self):
        await self.claim()
        original=self.c.state
        for changes in ({"recovery_hold":replace(HOLD,since_wall_ms=HOLD.since_wall_ms+1)},
                        {"recovery_storage":RecoveryStorage.UNAVAILABLE}):
            with self.subTest(changes=changes):
                self.c.state=replace(original,**changes)
                self.c._reconcile_diagnostic()
                self.assertEqual("authority_changed",self.c.state.diagnostic_grant.reason)
                self.c.state=replace(self.c.state,recovery_hold=HOLD,recovery_storage=RecoveryStorage.READY)
                self.assertFalse(recovery_context_allowed(self.c.state,MONO,WALL))

    async def test_cancel_without_grant_does_not_cancel_regular_recovery(self):
        task=asyncio.create_task(asyncio.Event().wait());self.c.recovery_task=task
        response=await self.c._cancel_morning_diagnostic()
        self.assertEqual("none",response["diagnostic_recovery"]["phase"])
        self.assertFalse(task.cancelled())

    async def test_armed_cancellation_does_not_cancel_unrelated_work(self):
        await self.arm()
        task=asyncio.create_task(asyncio.Event().wait());self.c.recovery_task=task
        await self.c._cancel_morning_diagnostic()
        self.assertFalse(task.cancelled())
        self.assertEqual("operator_cancelled",self.c.state.diagnostic_grant.reason)

    async def test_repeated_cancel_joins_retiring_diagnostic_not_new_current_task(self):
        await self.claim()
        entered,draining,finish=asyncio.Event(),asyncio.Event(),asyncio.Event()
        async def owned_io():
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                draining.set()
                await finish.wait()
                raise
        old=asyncio.create_task(owned_io());self.c.recovery_task=old
        await entered.wait()
        self.c._revoke_diagnostic("operator_cancelled")
        await draining.wait()
        newer=asyncio.create_task(asyncio.Event().wait());self.c.recovery_task=newer
        cancel=asyncio.create_task(self.c._cancel_morning_diagnostic())
        try:
            await asyncio.sleep(0)
            self.assertFalse(cancel.done(),"idempotent cancellation returned before owned I/O drained")
            self.assertFalse(newer.cancelled(),"cancellation touched a newer unrelated task")
            self.install(self.old)
            response=await self.c._arm_morning_diagnostic(self.request(scheduled_wall_ms=WALL+1000))
            self.assertEqual("diagnostic_not_authorized",response["error"],
                "rearm must not overwrite outstanding diagnostic task ownership")
            self.assertEqual(DiagnosticPhase.REVOKED,self.c.state.diagnostic_grant.phase)
        finally:
            finish.set()
            await asyncio.gather(old,cancel,return_exceptions=True)
        self.assertTrue(old.cancelled())
        self.assertFalse(newer.cancelled())
        self.assertEqual(self.hold_bytes,self.c.recovery_store.path.read_bytes())

    async def test_old_diagnostic_cleanup_cannot_clear_new_ordinary_lease(self):
        await self.claim();await self.c._update_startup_lease()
        self.clock[:]=[MONO+1000,WALL+1000]
        body=starting(now=WALL+1000,run_id="87654321-1234-1234-1234-123456789abc")
        self.install(body)
        await self.c._maybe_handoff_recovery(0,0,0,0)
        self.assertIsNone(self.c.state.recovery_hold)
        await self.c._media_lock.acquire()
        update=asyncio.create_task(self.c._update_startup_lease())
        try:
            # The normal update queues first. Revocation queues old cleanup
            # behind it, while both still wait for the same real media lock.
            await asyncio.sleep(0);await asyncio.sleep(0)
            cleanup=self.c._diagnostic_cleanup_task
            self.assertIsNotNone(cleanup)
            self.assertFalse(update.done());self.assertFalse(cleanup.done())
        finally:
            self.c._media_lock.release()
        await asyncio.gather(update,cleanup)
        self.assertGreater(self.c.media.startup[-1][0],self.clock[1],
            "old diagnostic cleanup erased the newly accepted ordinary lease")
        self.assertTrue(self.c._startup_lease_armed)

    async def test_armed_same_id_window_becoming_live_is_not_unchanged_terminal_state(self):
        await self.arm()
        body=deepcopy(self.old)
        body["school_banner"].update(phase="awaiting_observer",video_id="abcdefghijk")
        self.install(body);self.c._reconcile_diagnostic()
        self.assertEqual("unexpected_run",self.c.state.diagnostic_grant.reason)

    async def test_cancelled_morning_is_logged_separately_from_old_canonical_session(self):
        async def status_once():
            self.c.stop_requested.set()
            return parse_status(self.old)
        self.client.status=status_once
        with patch("onn_session_policy.controller.log") as logged:
            await self.c._status_loop()
        messages=[call for call in logged.call_args_list if call.args[0]=="morning_status"]
        self.assertEqual(1,len(messages))
        self.assertEqual(dict(phase="dismissed",reason="session_disabled",run_id="prior-morning"),messages[0].kwargs)


if __name__ == "__main__":
    unittest.main()
