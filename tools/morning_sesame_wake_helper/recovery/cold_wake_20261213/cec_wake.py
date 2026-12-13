"""Passive evidence from Android's CEC history, not a TV control interface.

Supply a local wall-clock interval for ONE independently verified run, e.g.
from the recorded scheduled alarm. A later manual power cycle, a cached device
name or our own outgoing ACK cannot establish that run's actual TV picture.
No device access, scheduling, event injection, or output of raw history here.
"""
from datetime import datetime
import re


EVENT = re.compile(r"^\s*\[([RSH])\] time=(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.*)$")
MSG = re.compile(r"^message=<[^>]+> ([\dA-F]{2}(?::[\dA-F]{2})+)(?: \(([^)]*)\))?$", re.I)
HPD = re.compile(r"^hotplug port=(\d+) connected=(true|false)$")
LOCAL = re.compile(r"(?m)^\s*mDeviceInfo: CEC: logical_address: (0x[\da-f]+) device_type: 4 "
                   r"[^\n]* physical_address: (0x[\da-f]+) port_id: (\d+)\s*$", re.I)
ACTIVE = re.compile(r"(?m)^\s*mActiveSource:\s*\((0x[\da-f]+),\s*(0x[\da-f]+)\)\s*$", re.I)


def wall(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


def summarize(dump, begin, end, *, captured):
    start, stop, actual = map(wall, (begin, end, captured))
    if not 0 <= (stop - start).total_seconds() <= 120 or actual < stop:
        raise ValueError("use one completed wake interval of at most two minutes")
    local = LOCAL.findall(dump)
    if len(local) != 1:
        raise ValueError("missing or ambiguous local playback device")
    address, path, port = (int(v, 0) for v in local[0])
    if address not in (4, 8, 11) or not 0 < path < 65535:
        raise ValueError("unknown playback or HDMI address")

    # The dump's active-source snapshot is usable only for a simultaneous
    # observation. It is the source's opinion, not the TV's confirmation.
    focus = ACTIVE.findall(dump)
    active = actual == stop and len(focus) == 1 and tuple(int(v, 0) for v in focus[0]) == (address, path)
    tv_reports, cable, last_source = [], [], None
    last_wake, last_change, last_plug = None, None, None
    multiple_wakes = False
    veto = False
    for row in dump.splitlines():
        match = EVENT.match(row)
        if not match:
            continue
        direction, tag, info = match.groups()
        when = wall(tag)
        if not start <= when <= stop:
            continue
        age = int((when - start).total_seconds())
        if last_change is not None and age < last_change:
            raise ValueError("CEC timeline moved backwards")
        last_change = age
        if direction == "H":
            hot = HPD.match(info)
            if hot and int(hot[1]) == port:
                cable.append((age, hot[2] == "true"))
                last_source = None
                last_plug = age
            continue
        msg = MSG.match(info)
        if not msg:
            continue
        octets = bytes.fromhex(msg[1].replace(":", ""))
        sender, target, opcode = octets[0] >> 4, octets[0] & 15, octets[1]
        body = octets[2:]
        out = direction == "S" and sender == address and msg[2] == "ACK"
        tv = direction == "R" and sender == 0 and target in (address, 15)
        if out and target == 0 and opcode in (4, 13) and not body:
            multiple_wakes |= last_wake is not None
            last_wake = age
        if out and target == 15 and opcode == 0x82 and body == path.to_bytes(2, "big"):
            last_source = age
        if tv and opcode == 0x90 and len(body) == 1:
            tv_reports.append((age, body[0]))
            # Initial standby replies before the first ON can be normal.
            if body[0] != 0 and any(status == 0 for _, status in tv_reports):
                veto = True
        if (out or tv) and opcode in (0x36, 0x9d):
            veto = True
        if direction == "R" and opcode == 0x82 and sender != address:
            veto = True
        if tv and opcode in (0x80, 0x81, 0x86) and body[-2:] != path.to_bytes(2, "big"):
            veto = True

    # A missing hotplug event is unknown, not a reason to toggle power.
    connected = bool(cable and cable[-1][1])
    on = bool(tv_reports and tv_reports[-1][1] == 0)
    source_after_plug = connected and last_source is not None and last_source >= last_plug
    linked = bool(on and last_wake is not None and not multiple_wakes and tv_reports[-1][0] >= last_wake)
    fresh_on = linked and (stop - start).total_seconds() - tv_reports[-1][0] <= 10
    if connected and on and tv_reports[-1][0] < last_plug:
        fresh_on = False
    return dict(wake_acked_at_s=last_wake, multiple_wakes=multiple_wakes, source_acked_after_connection=source_after_plug,
                tv_reports=tv_reports, cable_events=cable, logical_source_at_capture=active,
                tv_power_report_on=fresh_on, connected=connected,
                active_port=active and source_after_plug and linked and not veto,
                no_intervening_standby=not veto and linked,
                external_picture_observed=False)
