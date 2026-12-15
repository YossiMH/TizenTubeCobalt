"""Fixture for the phone-only rebind actually seen just after signed startup."""
import unittest
from dataclasses import replace
from guard_continuity import Decision, GuardWitness, Media, Rebind

RUN = "18c8a24e-3f14-41c1-9cf9-1edf14d1708e"
BOOT = "2cb32362-b4e8-4260-91d3-8c6a9cf2f31a"
VIDEO = "SesameID001"
WALL = 1_800_000_000_000


def witness(**kw):
    payload = {"schema":1,"epoch":RUN,"guard_incarnation":BOOT,"started_wall_ms":WALL,
      "original_deadline_wall_ms":WALL+300_000,"sampled_android_elapsed_ms":7350,
      "guard_covered_from_elapsed_ms":100,"admission_android_elapsed_ms":2675,
      "paired_input_sequence":14,"paired_sequence_at_admission":14,"revision":7,
      "morning_hold_active":True,"independent_input_coverage":True,"diagnostic":True,
      "selected_video":None,"dispatch_reserved":False,"stopped":False}
    payload.update(kw)
    return GuardWitness.parse_from_authenticated_status({"morning_continuity":payload})


def begin(old=None, cause="phone_device_removed", auth=True, real_stop=False, quiet=True):
    return Rebind.start(witness() if old is None else old,RUN,7360,WALL+7360,61,cause,auth,real_stop,quiet)


def show(tx, later=None, **kw):
    sample = dict(wall_ms=WALL+18200,android_elapsed_ms=18200,observed_topology_generation=62,
                    settled_android_elapsed_ms=9900,native_sample_android_elapsed_ms=18000,
                    ordered_native_drain=True,current_phone_intent_clear=True,operator_stopped=False,
                    media=Media.NO_PLAYBACK_VERIFIED,media_android_elapsed_ms=18190,actual_video=None)
    sample.update(kw)
    return tx.decide(witness(sampled_android_elapsed_ms=18100) if later is None else later,**sample)


class GuardProofTests(unittest.TestCase):
    def test_old_guard_read_has_no_authority(self):
        self.assertIsNone(GuardWitness.parse_from_authenticated_status({"schema":1}))
        for bad in (
            {"epoch":"unverified"},
            {"morning_hold_active":"true"}, {"paired_input_sequence":False},
            {"paired_sequence_at_admission":15}, {"guard_covered_from_elapsed_ms":3000},
            {"dispatch_reserved":True}, {"original_deadline_wall_ms":WALL+300_001},
        ):
            with self.subTest(bad=bad):
                self.assertIsNone(witness(**bad))
        self.assertIsNone(begin(auth=False))
        self.assertIsNone(begin(real_stop=True))
        self.assertIsNone(begin(quiet=False))
        self.assertIsNone(begin(cause="input_node_unclassified"))

    def test_normal_phone_rebind_retains_independent_hold_and_recovers_only_scoped_work(self):
        r=begin()
        self.assertIsNotNone(r)
        self.assertIsNone(r.changed("input_node_unclassified",62,9200))
        r=r.changed("phone_device_added",62,9200)
        self.assertEqual(Decision.READ_SCOPED_HISTORY,show(r))
        for bad in ({"ordered_native_drain":False},{"observed_topology_generation":63},
          {"settled_android_elapsed_ms":7350},{"native_sample_android_elapsed_ms":16199},
          {"media":Media.UNCONFIRMED},{"media":Media.OTHER_OR_PAUSED},
          {"media_android_elapsed_ms":15199}):
            with self.subTest(bad=bad):
                self.assertEqual(Decision.KEEP_CLOCK_LOCKED,show(r,**bad))
        picked=witness(sampled_android_elapsed_ms=18100,selected_video=VIDEO)
        self.assertEqual(Decision.ASK_GUARD_TO_DISPATCH,show(r,picked))
        reserved=replace(picked,first_dispatch_reserved=True)
        self.assertEqual(Decision.KEEP_CLOCK_LOCKED,show(r,reserved))
        self.assertEqual(Decision.OBSERVE_CONFIRMED_PLAYBACK,
                         show(r,reserved,media=Media.EXACT_ADVANCING,actual_video=VIDEO))
        self.assertEqual(Decision.KEEP_CLOCK_LOCKED,
                         show(r,reserved,media=Media.EXACT_ADVANCING,actual_video="Different01"))

    def test_authentic_phone_action_or_scope_change_independently_vetoes_resume(self):
        r=begin().changed("phone_device_added",62,9200)
        for bad in ({"current_phone_intent_clear":False},{"operator_stopped":True},
                    {"wall_ms":WALL+300_000}):
            self.assertEqual(Decision.STOP_THIS_EPOCH,show(r,**bad))
        for changed in ({"paired_input_sequence":15},{"diagnostic":False},{"stopped":True},
                         {"guard_incarnation":"49da794c-66d2-4319-bef8-253a7ba8fd2c"}):
            nxt=witness(sampled_android_elapsed_ms=18100,**changed)
            self.assertEqual(Decision.STOP_THIS_EPOCH,show(r,nxt))

    def test_a_replacement_worker_does_not_invent_an_old_phone_baseline(self):
        live=witness()
        r=begin(live,cause="owned_controller_replaced")
        self.assertEqual(live.admission_android_elapsed_ms,r.began_android_elapsed_ms)
        self.assertIsNone(begin(witness(paired_input_sequence=15),cause="owned_controller_replaced"))
        self.assertIsNone(begin(witness(independent_input_coverage=False),cause="owned_controller_replaced"))


if __name__ == "__main__":
    unittest.main()
