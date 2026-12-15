"""Read-only continuity evidence from the existing authenticated Guard status stream.

This module never grants input provenance, clears a hold, or launches a player. Absence
of the new Guard field keeps the current terminal recovery behavior. Android elapsed
realtime and Termux monotonic time are not interchangeable.
"""
from dataclasses import dataclass
from enum import Enum
import re


UUID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
PHONE_ONLY = frozenset({"phone_device_added", "phone_device_removed"})
START_LIMIT_MS = 300_000
QUIET_MS = 8000
GUARD_FRESH_MS = 2500
NATIVE_FRESH_MS = 2000
MEDIA_FRESH_MS = 3000


class Decision(str, Enum):
    KEEP_CLOCK_LOCKED = "keep_clock_locked"
    READ_SCOPED_HISTORY = "read_scoped_history"
    OBSERVE_CONFIRMED_PLAYBACK = "observe_confirmed_playback"
    ASK_GUARD_TO_DISPATCH = "ask_guard_to_dispatch"
    STOP_THIS_EPOCH = "stop_this_epoch"


class Media(str, Enum):
    UNCONFIRMED = "unconfirmed"
    EXACT_ADVANCING = "exact_advancing"
    NO_PLAYBACK_VERIFIED = "no_playback_verified"
    OTHER_OR_PAUSED = "other_or_paused"


@dataclass(frozen=True)
class GuardWitness:
    epoch: str
    process_incarnation: str
    start_wall_ms: int
    deadline_wall_ms: int
    sampled_android_elapsed_ms: int
    covered_from_android_elapsed_ms: int
    admission_android_elapsed_ms: int
    paired_navigation_sequence: int
    paired_at_admission: int
    revision: int
    hold_active: bool
    independent_input_coverage: bool
    diagnostic: bool
    selected_video: str | None
    first_dispatch_reserved: bool
    stop: bool

    @staticmethod
    def parse_from_authenticated_status(status):
        """Return None for an older, detached, partial, or invalid Guard."""
        if not isinstance(status, dict):
            return None
        p = status.get("morning_continuity")
        if not isinstance(p, dict) or type(p.get("schema")) is not int or p["schema"] != 1:
            return None
        def integer(k):
            result = p.get(k)
            if type(result) is not int or not 0 <= result <= 2**63 - 1:
                raise ValueError(k)
            return result
        def flag(k):
            if type(p.get(k)) is not bool:
                raise ValueError(k)
            return p[k]
        try:
            epoch, inc = p.get("epoch"), p.get("guard_incarnation")
            if not isinstance(epoch, str) or not UUID.fullmatch(epoch):
                return None
            if not isinstance(inc, str) or not UUID.fullmatch(inc):
                return None
            start, deadline = integer("started_wall_ms"), integer("original_deadline_wall_ms")
            seen, coverage = integer("sampled_android_elapsed_ms"), integer("guard_covered_from_elapsed_ms")
            admission = integer("admission_android_elapsed_ms")
            sequence, at_admission, revision = (integer("paired_input_sequence"),
                                              integer("paired_sequence_at_admission"), integer("revision"))
            if not 0 < deadline - start <= START_LIMIT_MS or not coverage <= admission <= seen or revision < 1 or at_admission > sequence:
                return None
            video = p.get("selected_video")
            if video is not None and (not isinstance(video, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video)):
                return None
            reserved = flag("dispatch_reserved")
            if reserved and video is None:
                return None
            return GuardWitness(epoch, inc, start, deadline, seen, coverage, admission, sequence, at_admission, revision, flag("morning_hold_active"),
                                flag("independent_input_coverage"), flag("diagnostic"), video, reserved, flag("stopped"))
        except ValueError:
            return None


@dataclass(frozen=True)
class Rebind:
    admitted: GuardWitness
    began_android_elapsed_ms: int
    last_change_android_elapsed_ms: int
    generation: int

    @staticmethod
    def start(witness, epoch, android_elapsed_ms, wall_ms, topology_generation, cause,
              ordinary_startup_already_authenticated, existing_operator_stop, controller_phone_intent_clear):
        if (not isinstance(witness, GuardWitness) or epoch != witness.epoch
                or not ordinary_startup_already_authenticated or existing_operator_stop
                or not controller_phone_intent_clear or cause not in (*PHONE_ONLY, "owned_controller_replaced")
                or type(topology_generation) is not int or topology_generation < 0
                or not witness.hold_active or not witness.independent_input_coverage or witness.stop
                or witness.paired_navigation_sequence != witness.paired_at_admission
                or not witness.start_wall_ms <= wall_ms < witness.deadline_wall_ms
                or not 0 <= android_elapsed_ms - witness.sampled_android_elapsed_ms <= GUARD_FRESH_MS):
            return None
        # For a replaced worker the old PID cannot report its actual death time. Demand
        # independent Android coverage all the way from original signature admission.
        gap = witness.admission_android_elapsed_ms if cause == "owned_controller_replaced" else android_elapsed_ms
        if witness.covered_from_android_elapsed_ms > gap or gap > android_elapsed_ms:
            return None
        return Rebind(witness, gap, android_elapsed_ms, topology_generation)

    def changed(self, cause, later_generation, android_elapsed_ms):
        if (cause not in PHONE_ONLY or later_generation <= self.generation
                or android_elapsed_ms < self.last_change_android_elapsed_ms):
            return None
        return Rebind(self.admitted, self.began_android_elapsed_ms, android_elapsed_ms, later_generation)

    def decide(self, witness, *, wall_ms, android_elapsed_ms, observed_topology_generation,
               settled_android_elapsed_ms, native_sample_android_elapsed_ms, ordered_native_drain,
               current_phone_intent_clear, operator_stopped, media, media_android_elapsed_ms, actual_video):
        old = self.admitted
        if (operator_stopped or not current_phone_intent_clear
                or not old.start_wall_ms <= wall_ms < old.deadline_wall_ms):
            return Decision.STOP_THIS_EPOCH
        if not isinstance(witness,GuardWitness):
            return Decision.KEEP_CLOCK_LOCKED
        if (witness.epoch != old.epoch or witness.process_incarnation != old.process_incarnation
                or (witness.start_wall_ms,witness.deadline_wall_ms,witness.diagnostic)
                    != (old.start_wall_ms,old.deadline_wall_ms,old.diagnostic)
                or witness.stop or not witness.hold_active
                or witness.paired_navigation_sequence != old.paired_navigation_sequence
                or witness.paired_at_admission != old.paired_at_admission
                or witness.admission_android_elapsed_ms != old.admission_android_elapsed_ms
                or witness.revision < old.revision
                or (old.selected_video is not None and witness.selected_video != old.selected_video)
                or (old.first_dispatch_reserved and not witness.first_dispatch_reserved)):
            return Decision.STOP_THIS_EPOCH
        if (not witness.independent_input_coverage
                or witness.covered_from_android_elapsed_ms > self.began_android_elapsed_ms
                or not 0 <= android_elapsed_ms-witness.sampled_android_elapsed_ms <= GUARD_FRESH_MS
                or observed_topology_generation != self.generation or not ordered_native_drain
                or settled_android_elapsed_ms < self.last_change_android_elapsed_ms
                or native_sample_android_elapsed_ms-settled_android_elapsed_ms < QUIET_MS
                or not 0 <= android_elapsed_ms-native_sample_android_elapsed_ms <= NATIVE_FRESH_MS
                or not 0 <= android_elapsed_ms-media_android_elapsed_ms <= MEDIA_FRESH_MS):
            return Decision.KEEP_CLOCK_LOCKED
        if media == Media.EXACT_ADVANCING and witness.selected_video and actual_video == witness.selected_video:
            return Decision.OBSERVE_CONFIRMED_PLAYBACK
        if media != Media.NO_PLAYBACK_VERIFIED or actual_video is not None:
            return Decision.KEEP_CLOCK_LOCKED
        if witness.selected_video is None:
            return Decision.READ_SCOPED_HISTORY
        if witness.first_dispatch_reserved:
            return Decision.KEEP_CLOCK_LOCKED
        # This decision is a request to the Guard's same atomic reservation/dispatch operation,
        # not a reusable Python launch token and not permission to clear a durable hold.
        return Decision.ASK_GUARD_TO_DISPATCH
