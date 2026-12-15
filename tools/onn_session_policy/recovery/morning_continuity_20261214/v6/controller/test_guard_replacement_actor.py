"""Production Controller continuity actor. Native/Guard/CDP replaced, not a TV proof."""
from dataclasses import replace
from pathlib import Path
import asyncio
import tempfile
import unittest
from unittest.mock import patch

from onn_session_policy.controller import Controller, Config, RecoveryMode, mono_ms, wall_ms
from onn_session_policy.guard_continuity import GuardWitness
from onn_session_policy.native_protocol import LeasePhase
from onn_session_policy.policy import (Authentication, Intent, Playback, Playing,
    RecoveryHold, StartupGrant, StartupGrantState, apply_status, observer_proven, parse_status)
from test_morning_window import RUN, VIDEO, starting, ready_progress
from test_school_banner import ForwardBoundary, NativeBoundary


class FakeGuardStatus:
    def __init__(self, test):
        self.test=test
        self.events=[]

    async def status(self):
        return self.test.c.state.snapshot

    async def event(self, event):
        t=event["type"]
        self.events.append(t)
        if t not in ("morning_rebind_suspend","morning_rebind_consider"):
            return {"ok":True}
        w=self.test.c.state.snapshot.morning_witness
        o={"ok":True,"epoch":w.epoch,"scope_cutoff_wall_ms":w.deadline_wall_ms}
        if t=="morning_rebind_suspend":
            self.assert_cause(event["source_change"])
            return dict(o,result="keep_lock_and_wait",native_quiet_anchor_elapsed_ms=self.test.boot)
        self.test.assertTrue(event["ordered_native_drain_clear"])
        self.test.assertEqual(w.paired_navigation_sequence,event["paired_input_sequence"])
        result="read_history" if event["observed_media"]=="NO_PLAYBACK_CONFIRMED" else "observe_running"
        return dict(o,result=result)

    def assert_cause(self,cause):
        self.test.assertEqual("owned_controller_replaced",cause)


class ReplacementBoundary(unittest.IsolatedAsyncioTestCase):
    def setup_state(self,disk_hold=None):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.boot=80_000
        self.client=FakeGuardStatus(self)
        self.c=Controller(Config(Path(temp.name),"/unused",recovery_mode=RecoveryMode.ENABLED),type("AndroidBoundary",(),{"prefix":("blocked",)})(),self.client)
        self.c._guard_boot_ms=lambda:self.boot
        if disk_hold is not None:
            self.c.recovery_store.write(disk_hold)
        self.c._load_recovery_hold(startup=True)
        self.c.guard=NativeBoundary(mono_ms())
        self.c.guard.monitor=replace(self.c.guard.monitor, lease=LeasePhase.ARMED, physical_grabs=frozenset({1}))
        self.c.debugger_forward=ForwardBoundary()
        now=wall_ms()
        self.c._started_wall_ms=now-100
        raw=starting(now=now)
        w=GuardWitness(RUN,"ab345678-1234-1234-1234-123456789abc",now-1000,now+299000,
            self.boot-1,self.boot-10000,self.boot-7000,0,0,1,True,True,False,None,False,False)
        base=parse_status(raw)
        grant=StartupGrant(StartupGrantState.SUCCEEDED, RUN, now-1000,now+10_000)
        snap=replace(base,startup_authentication=grant,morning_witness=w)
        self.c.state=observer_proven(apply_status(self.c.state,snap,mono_ms(),0),mono_ms())
        self.c.media=type("OnlyRead",(),{})()
        self.c.media.startup_idle_evidence=lambda:True
        self.c.media.morning_history=lambda run, start, deadline:{"state":"ready","progress":ready_progress(start)}

    def refresh(self):
        snap=self.c.state.snapshot
        w=replace(snap.morning_witness,sampled_android_elapsed_ms=self.boot-1)
        self.c.state=replace(self.c.state,snapshot=replace(snap,morning_witness=w),fetched_at_ms=mono_ms())
        self.c.state=observer_proven(self.c.state,mono_ms())

    def become_old_enough(self):
        self.boot+=8_500
        self.refresh()

    def open(self):
        with patch("onn_session_policy.controller.native_recovery_ready",return_value=True):
            self.c._maybe_rebind_replaced_controller()

    async def check(self):
        with patch("onn_session_policy.controller.native_recovery_ready",return_value=True):
            await self.c._check_signed_guard_rebind()

    async def test_replaced_same_epoch_keeps_hold_and_delivers_only_scoped_history(self):
        self.setup_state()
        disk_before=self.c.recovery_store.read()
        in_memory=self.c.state.recovery_hold
        self.open()
        self.assertTrue(self.c.state.morning_rebind_quarantined)
        await self.check()
        self.assertEqual(["morning_rebind_suspend"],self.client.events)
        self.become_old_enough()
        await self.check()
        self.assertEqual(["morning_rebind_suspend","morning_rebind_consider","morning_history","morning_rebind_history_ready"],self.client.events)
        self.assertEqual(in_memory,self.c.state.recovery_hold)
        self.assertEqual(disk_before,self.c.recovery_store.read())
        self.assertTrue(self.c.state.morning_rebind_quarantined)

    async def test_never_overwrites_a_durable_real_operator_or_parent_hold(self):
        self.setup_state(RecoveryHold(RUN,wall_ms()-4000,"topology_generation_advanced"))
        before=self.c.recovery_store.read()
        self.open()
        await self.check()
        self.assertFalse(self.c.state.morning_rebind_quarantined)
        self.assertEqual([],self.client.events)
        self.assertEqual(before,self.c.recovery_store.read())

    async def test_prior_unbound_restart_record_admits_only_independent_finite_shadow(self):
        self.setup_state(RecoveryHold(None,wall_ms()-10000,"controller_restart"))
        disk=self.c.recovery_store.read()
        snap=self.c.state.snapshot
        s=snap.school_banner
        w=snap.morning_witness
        self.open()
        self.assertFalse(self.c.state.morning_rebind_quarantined) # ordinary path still fenced
        self.c.state=replace(self.c.state,snapshot=replace(snap,
            school_banner=replace(s,pipeline_diagnostic=True,diagnostic_alarm_wall_ms=w.start_wall_ms,
                diagnostic_run_id=RUN,expires_at_ms=w.start_wall_ms+175000),
            morning_witness=replace(w,diagnostic=True,deadline_wall_ms=w.start_wall_ms+175000)))
        self.open()
        await self.check()
        self.become_old_enough()
        await self.check()
        self.assertEqual(["morning_rebind_suspend","morning_rebind_consider","morning_history",
                          "morning_rebind_history_ready"],self.client.events)
        self.assertEqual(disk,self.c.recovery_store.read())
        self.assertEqual("controller_restart",self.c.state.recovery_hold.reason)

    async def test_a_real_phone_veto_or_unknown_media_cannot_release_the_gap(self):
        self.setup_state()
        self.open()
        await self.check()
        self.become_old_enough()
        self.c.media.startup_idle_evidence=lambda:None
        await self.check()
        self.assertEqual(["morning_rebind_suspend"],self.client.events)
        self.c.state=replace(self.c.state,intent=Intent.POWER_STOP)
        await self.check()
        self.assertNotIn("morning_rebind_consider",self.client.events)
        self.assertNotIn("morning_history",self.client.events)

    async def test_changed_person_or_guard_incarnation_blocks_before_new_launch(self):
        self.setup_state()
        self.open()
        await self.check()
        self.become_old_enough()
        old=self.c.state.snapshot
        self.c.state=replace(self.c.state,snapshot=replace(old,morning_witness=replace(
            old.morning_witness,process_incarnation="dead0123-1234-1234-1234-123456789abc")))
        await self.check()
        self.assertNotIn("morning_rebind_consider",self.client.events)
        self.assertNotIn("morning_history",self.client.events)

    async def test_exact_progress_is_observed_after_replacement_never_dispatched(self):
        self.setup_state()
        snap=self.c.state.snapshot
        self.c.state=replace(self.c.state,snapshot=replace(snap,morning_witness=replace(
            snap.morning_witness,selected_video=VIDEO,first_dispatch_reserved=True)))
        pos=iter([1.,1.5])
        self.c.media.sample=lambda: Playback(VIDEO,next(pos),Playing.PLAYING,wall_ms(),2400.)
        self.open()
        await self.check()
        self.become_old_enough()
        await self.check()
        self.assertEqual(["morning_rebind_suspend","morning_rebind_consider","playback"],self.client.events)
        self.assertFalse(self.c.state.morning_rebind_quarantined)
        self.assertEqual("controller_restart",self.c.state.recovery_hold.reason)

    async def test_missing_successful_pin_or_different_epoch_never_qualifies(self):
        self.setup_state()
        snap=self.c.state.snapshot
        self.c.state=replace(self.c.state,snapshot=replace(snap,startup_authentication=None))
        self.open()
        await self.check()
        self.assertEqual([],self.client.events)


if __name__=="__main__":
    unittest.main()

