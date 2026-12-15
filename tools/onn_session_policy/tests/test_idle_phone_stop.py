"""An empty inactive Guard session ID is not a durable Power stop."""
from dataclasses import replace
import unittest

from onn_session_policy.policy import (
    InputKey, Intent, PHONE_GRACE_MS, PolicyState, RecoveryHold, Source,
    apply_status, automatic_recovery_allowed, begin_phone_key,
    mark_phone_posted, parse_status,
)

WALL = 1_800_000_000_000
MONO = 4800


def canonical(phase, identity):
    return parse_status({
        "schema": 1, "rollout": "enabled", "authentication": "clear",
        "session": {"id": identity, "video_id": None, "phase": phase,
                    "expires_at_ms": 0, "duration_seconds": None,
                    "position_seconds": None},
    })


class IdlePhoneStopTests(unittest.TestCase):
    def test_unbound_stop_needs_observer_current_ack_and_full_grace(self):
        idle = canonical("inactive", "")
        hold = RecoveryHold(None, WALL - 1, "controller_restart")
        before = PolicyState(snapshot=idle, recovery_hold=hold, observer_generation=7)
        keyed = begin_phone_key(before, InputKey(Source.PHONE, 1, 116, 1, WALL), MONO)
        self.assertIsNone(keyed.intent_session_id)
        self.assertEqual(Intent.POWER_STOP, keyed.intent)
        seen = mark_phone_posted(keyed, 1)
        grace = MONO + PHONE_GRACE_MS
        for state, now, request, observer, ack in (
            (keyed, grace, 1, 7, 0),
            (seen, grace - 1, 1, 7, 1),
            (seen, grace, 0, 7, 1),
            (seen, grace, 1, 6, 1),
            (seen, grace, 1, None, 1),
            (seen, grace, 1, 7, None),
            (seen, grace, 1, 7, 0),
        ):
            with self.subTest(now=now, request=request, observer=observer, ack=ack):
                live = apply_status(state, idle, now, request, observer, request_posted_generation=ack)
                self.assertEqual(Intent.POWER_STOP, live.intent)
                self.assertIs(hold, live.recovery_hold)
        for old_id in (None, ""):
            live = apply_status(replace(seen, intent_session_id=old_id), idle, grace, 1, 7,
                                request_posted_generation=1)
            self.assertEqual(Intent.NONE, live.intent)
            self.assertEqual(WALL, live.phone_key_wall_ms)
            self.assertIs(hold, live.recovery_hold)
            self.assertFalse(automatic_recovery_allowed(live, grace, WALL, "not-an-admitted-run"))

    def test_named_stop_remains_until_a_distinct_canonical_session(self):
        stopped = canonical("phone_stopped", "existing-morning")
        before = PolicyState(snapshot=stopped, observer_generation=7)
        keyed = begin_phone_key(before, InputKey(Source.PHONE, 1, 116, 1, WALL), MONO)
        acked = mark_phone_posted(keyed, 1)
        same = apply_status(acked, stopped, MONO + PHONE_GRACE_MS, 1, 7, request_posted_generation=1)
        self.assertEqual(Intent.POWER_STOP, same.intent)
        self.assertEqual("existing-morning", same.intent_session_id)
