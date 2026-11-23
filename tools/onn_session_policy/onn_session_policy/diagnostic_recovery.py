"""One-use operator authorization for a signed, finite morning diagnostic.

This record is deliberately process-local. It never replaces a production hold.
"""
from dataclasses import dataclass
from enum import Enum
import json
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .policy import RecoveryHold


class DiagnosticPhase(str, Enum):
    ARMED = "armed"
    CLAIMED = "claimed"
    REVOKED = "revoked"


@dataclass(frozen=True)
class DiagnosticRecoveryGrant:
    scheduled_wall_ms: int
    armed_wall_ms: int
    armed_mono_ms: int
    deadline_wall_ms: int
    deadline_mono_ms: int
    expected_hold: "RecoveryHold"
    phone_generation: int
    observer_generation: int
    recovery_generation: int
    initial_session_id: str | None
    initial_morning_run_id: str | None
    phase: DiagnosticPhase = DiagnosticPhase.ARMED
    run_id: str | None = None
    cutoff_wall_ms: int = 0
    run_started_wall_ms: int = 0
    reason: str = "operator_armed"
    checked_wall_ms: int = 0
    checked_mono_ms: int = 0

    def clock_fault(self, now_ms, wall_ms):
        if (now_ms < max(self.armed_mono_ms, self.checked_mono_ms)
                or wall_ms < max(self.armed_wall_ms, self.checked_wall_ms)):
            return "clock_rollback"
        if (now_ms >= self.deadline_mono_ms or wall_ms >= self.deadline_wall_ms
                or (self.phase == DiagnosticPhase.CLAIMED and wall_ms >= self.cutoff_wall_ms)):
            return "expired"
        return None


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate_diagnostic_field")
        out[key] = value
    return out


def parse_arm_request(encoded):
    value = json.loads(encoded, object_pairs_hook=_unique_pairs)
    if (not isinstance(value, dict) or set(value) != {
            "schema", "scheduled_wall_ms", "duration_seconds", "expected_hold_run_id"}
            or type(value["schema"]) is not int or value["schema"] != 1
            or type(value["scheduled_wall_ms"]) is not int
            or not 0 <= value["scheduled_wall_ms"] <= 2**63 - 1
            or type(value["duration_seconds"]) is not int
            or not 30 <= value["duration_seconds"] <= 180):
        raise ValueError("invalid_diagnostic_request")
    identity = value["expected_hold_run_id"]
    if identity is not None and (not isinstance(identity, str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", identity) is None):
        raise ValueError("invalid_diagnostic_hold")
    return value


def _fresh(state, now_ms):
    from .policy import Availability, STATUS_MAX_AGE_MS
    return (state.availability == Availability.LIVE and state.snapshot is not None
            and 0 <= now_ms - state.fetched_at_ms <= STATUS_MAX_AGE_MS)


def _fences(state, now_ms, grant=None):
    from .policy import FaultFence, Intent, RecoveryStorage, observer_fresh
    return (state.recovery_hold is not None and state.recovery_storage == RecoveryStorage.READY
            and state.intent == Intent.NONE and now_ms >= state.phone_grace_until_ms
            and state.posted_generation >= state.phone_generation
            and state.recovery_proof_generation == state.recovery_generation
            and state.fault_fence == FaultFence.CLEAR and observer_fresh(state, now_ms)
            and (grant is None or (state.recovery_hold == grant.expected_hold
                and state.phone_generation == grant.phone_generation
                and state.observer_generation == grant.observer_generation
                and state.recovery_generation == grant.recovery_generation)))


def arm_allowed(state, request, now_ms, wall_ms):
    from .policy import Phase, Rollout
    snapshot, grant = state.snapshot, state.diagnostic_grant
    return (_fresh(state, now_ms) and _fences(state, now_ms)
            and state.recovery_hold.run_id == request["expected_hold_run_id"]
            and wall_ms < request["scheduled_wall_ms"] <= wall_ms + 60_000
            and (grant is None or grant.phase == DiagnosticPhase.REVOKED)
            and snapshot.rollout == Rollout.ENABLED
            and snapshot.session.phase in (Phase.INACTIVE, Phase.COMPLETED, Phase.PHONE_STOPPED)
            and (snapshot.school_banner is None or snapshot.school_banner.phase
                 not in ("starting", "waiting", "active", "awaiting_observer")))


def banner_matches(state, grant):
    from .policy import Rollout, SessionMode
    snapshot = state.snapshot
    banner = snapshot.school_banner if snapshot else None
    return (snapshot is not None and snapshot.rollout == Rollout.ENABLED
            and snapshot.session_mode == SessionMode.SCHEDULED
            and banner is not None and banner.scheduled_admission
            and banner.pipeline_diagnostic and not banner.diagnostic
            and banner.diagnostic_alarm_wall_ms == grant.scheduled_wall_ms
            and banner.diagnostic_run_id == banner.run_id
            and re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", banner.run_id) is not None
            and banner.run_id not in (grant.expected_hold.run_id, state.blocked_session_id)
            and grant.scheduled_wall_ms - 1000 <= banner.started_at_ms <= grant.scheduled_wall_ms + 5000
            and banner.started_at_ms > max(grant.expected_hold.since_wall_ms, state.phone_key_wall_ms)
            and banner.expires_at_ms <= grant.deadline_wall_ms)


def claim_allowed(state, now_ms, wall_ms, request_generation, observer_generation,
                  request_posted_generation, request_recovery_generation):
    from .policy import Phase, StartupGrantState
    grant = state.diagnostic_grant
    if (grant is None or grant.phase != DiagnosticPhase.ARMED or grant.clock_fault(now_ms, wall_ms)
            or not _fresh(state, now_ms) or not _fences(state, now_ms, grant)
            or not banner_matches(state, grant)):
        return False
    snapshot, banner = state.snapshot, state.snapshot.school_banner
    startup = snapshot.startup_authentication
    return (snapshot.session.phase == Phase.MORNING_STARTING
            and snapshot.session.id == banner.run_id and banner.phase == "starting"
            and banner.started_at_ms <= wall_ms + 1000 and wall_ms < banner.expires_at_ms
            and startup is not None and startup.run_id == banner.run_id
            and startup.state in (StartupGrantState.PENDING, StartupGrantState.CONSUMED, StartupGrantState.SUCCEEDED)
            and banner.started_at_ms <= startup.issued_wall_ms <= wall_ms + 1000
            and 0 < startup.expires_at_ms - startup.issued_wall_ms <= 5000
            and wall_ms < startup.expires_at_ms
            and request_generation == grant.phone_generation
            and observer_generation == grant.observer_generation
            and request_posted_generation is not None
            and request_posted_generation >= state.phone_generation
            and request_recovery_generation == grant.recovery_generation)


def authorized(state, now_ms, wall_ms, run_id):
    from .policy import Phase
    grant = state.diagnostic_grant
    if (now_ms is None or wall_ms is None or grant is None
            or grant.phase != DiagnosticPhase.CLAIMED or grant.clock_fault(now_ms, wall_ms)
            or run_id != grant.run_id or not _fresh(state, now_ms)
            or not _fences(state, now_ms, grant) or not banner_matches(state, grant)):
        return False
    snapshot, banner = state.snapshot, state.snapshot.school_banner
    return (snapshot.session.id == grant.run_id == banner.run_id
            and snapshot.session.phase in (Phase.MORNING_STARTING, Phase.ACTIVE, Phase.PHONE_PAUSED, Phase.SCHOOL_BANNER)
            and banner.phase in ("starting", "waiting", "active")
            and banner.started_at_ms == grant.run_started_wall_ms
            and banner.expires_at_ms == grant.cutoff_wall_ms)


def revocation_reason(state, now_ms, wall_ms):
    from .policy import Phase
    grant = state.diagnostic_grant
    if grant is None or grant.phase == DiagnosticPhase.REVOKED:
        return None
    fault = grant.clock_fault(now_ms, wall_ms)
    if fault:
        return fault
    if not _fences(state, now_ms, grant):
        return "authority_changed"
    if not _fresh(state, now_ms):
        return "status_unavailable"
    if grant.phase == DiagnosticPhase.CLAIMED:
        return None if authorized(state, now_ms, wall_ms, grant.run_id) else "run_changed"
    snapshot = state.snapshot
    morning_id = snapshot.morning_status.run_id if snapshot.morning_status else None
    if (snapshot.session.id == grant.initial_session_id
            and snapshot.session.phase in (Phase.INACTIVE, Phase.COMPLETED, Phase.PHONE_STOPPED)
            and morning_id == grant.initial_morning_run_id
            and (snapshot.morning_status is None or snapshot.morning_status.phase
                 in ("inactive", "dismissed", "expired", "skipped"))):
        return None
    if banner_matches(state, grant) and snapshot.school_banner.phase == "starting":
        return None
    return "unexpected_run"
