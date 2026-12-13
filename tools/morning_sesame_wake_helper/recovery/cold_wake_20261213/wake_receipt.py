"""Redacted, read-only morning receipts. This module has no device access.

Collect only public device status, official active-session metadata and
the foreground player's own SurfaceView presentation timestamps; never
titles, account credentials, thumbnails or screen/audio contents. No
one-shot snapshot, e.g. after the TV is powered on manually, proves a
scheduled wake. No receipt here claims a physical TV picture.
"""
import math
import re

from quiet_update import wake_evidence

PLAYER = "io.gh.yossim.tizentube.cobalt"


def frame_stamps(text, monotonic_ns):
    """Keep only actual presentation times of a single Android surface.

    The SurfaceFlinger FrameTracker dump is a ring, not a cumulative count.
    Android stores desired, actual and ready times, in that order:
    https://android.googlesource.com/platform/frameworks/native/+/master/services/surfaceflinger/FrameTracker.cpp
    Discard uninitialised rows and indefinite present fences. A stale,
    ambiguous or malformed capture is inconclusive.
    """
    rows = text.strip().splitlines()
    if (not rows or not re.fullmatch(r"[0-9]{1,12}", rows[0])
            or not 0 < int(rows[0]) <= 1_000_000_000
            or type(monotonic_ns) is not int or monotonic_ns <= 0):
        return ()
    seen = set()
    for row in rows[1:]:
        times = row.split()
        if not times:
            continue
        if len(times) != 3 or any(not re.fullmatch(r"-?[0-9]{1,19}", n) for n in times):
            return ()
        actual = int(times[1])
        if actual > 0 and 0 <= monotonic_ns - actual <= 2_000_000_000:
            seen.add(actual)
    return tuple(sorted(seen))


def reading(app, controller, scheduled_ms, wall, elapsed, foreground, hdmi):
    """For immediate comparison in memory only; do not log this raw result."""
    answer = dict(genuine=False, chosen_approved=False, playing=False, no_overlay=False,
                  expected_foreground=False, elapsed_ms=elapsed, external_picture_observed=False)
    try:
        if any(type(t) is not int or t <= 0 for t in (scheduled_ms, wall, elapsed)):
            return answer
        banner, session = app["school_banner"], app["session"]
        run, started = banner["run_id"], banner["started_at_ms"]
        if not (app["session_mode"] == "scheduled" and app["rollout"] == "enabled"
                and banner["scheduled_admission"] is True
                and banner["pipeline_diagnostic"] is False and banner["diagnostic"] is False
                and type(started) is int and scheduled_ms <= started <= scheduled_ms + 8000
                and started <= wall < banner["expires_at_ms"] <= started + 9_000_000
                and banner["startup_deadline_ms"] == started + 300_000
                and isinstance(run,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}",run)):
            return answer
        answer.update(run=run,genuine=True)
        for key in ("tv_power_report_on","active_port","connected","no_intervening_standby"):
            answer[key] = hdmi.get(key) is True
        history = banner["morning_history"]
        item = session["video_id"]
        if not (session["id"] == run == controller["session_id"]
                and session["phase"] == "active" == controller["session_phase"]
                and session["expires_at_ms"] > wall
                and banner["phase"] == "waiting"
                and item == banner["video_id"] and re.fullmatch(r"[a-zA-Z0-9_-]{11}",item)
                and history["run_id"] == run and history["started_at_ms"] == started
                and history["ok"] is True and history["state"] == "ready"
                and history["deadline_ms"] == banner["startup_deadline_ms"]
                and started <= history["sample_wall_ms"] <= min(wall,history["deadline_ms"])
                and type(history["covered_count"]) is int and history["covered_count"] > 0
                and controller["state_source"] == "live" and controller["controller"] == "running"
                and controller["input_observer"] == "live" and app["input_observer_status"] == "live"
                and controller["provenance_fence"] == "clear" and controller["phone_intent"] == "none"
                and controller["recovery_in_progress"] is False):
            return answer
        answer.update(item=item, chosen_approved=True,
                      expected_foreground=foreground == PLAYER == app["foreground_package"],
                      no_overlay=banner["overlay_visible"] is False and app["authentication"] == "clear")
        media = controller["playback"]
        p = media["position_seconds"]
        if (media["video_id"] == item and media["playing"] == "playing"
                and type(media["sample_wall_ms"]) is int
                and max(started, wall - 5000) <= media["sample_wall_ms"] <= wall
                and type(p) in (float,int) and math.isfinite(p) and 0 <= p <= 9000):
            answer.update(playing=True, position_ms=int(p*1000), sample_ms=media["sample_wall_ms"])
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        pass
    return answer


def redacted(first,last,layer_a,layer_b,frames_a,frames_b):
    """Export categories only. Require the same foreground layer and new frames."""
    a, b = dict(first), dict(last)
    fresh = (bool(layer_a) and layer_a == layer_b and PLAYER in layer_a
             and "SurfaceView" in layer_a and frames_a and frames_b
             and len(set(t for t in frames_b if t > max(frames_a))) >= 3)
    a["presented_frames"] = 0
    b["presented_frames"] = int(bool(fresh))
    a["external_picture_observed"] = b["external_picture_observed"] = False
    out = wake_evidence(a,b)
    advanced = (out["selected"] and a.get("playing") is True and b.get("playing") is True
                and b.get("position_ms",0)-a.get("position_ms",0) >= 1500
                and b.get("sample_ms",0)-a.get("sample_ms",0) >= 1500)
    out.update(position_advanced=advanced, layer_advanced=bool(fresh),
               playing=out["playing"] and advanced)
    return out
