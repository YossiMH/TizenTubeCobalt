# Controller supervision and liveness

The checked-in configuration is a disabled template. `service.json` has `activation: "disabled"`
and `recovery_mode: "observe"`. The Boot candidate lives here, outside
`~/.termux/boot`. Validation and a disabled run cannot start the controller,
contact the policy app, acquire a token, or wake the television.

## Observed Termux setup, November 11

The actual device has one Boot entry, `00-openai-tunnel`. It already acquires the
Termux wake lock and executes the existing tunnel supervisor. Its SHA-256 at
inspection was
`1c1888652ca46ea6aef7b38c8ad053bdb07dd65843a90f292f3837674ea2b666`.
This package does not edit that entry or tunnel code, and it does not acquire a
second wake lock.

The `crond`, `ssh-agent`, and `sshd` service directories exist. `runit` and
`termux-services` are not installed, and `sv`, `runsv`, `runsvdir`, and `svlogd`
are unavailable. This implementation therefore uses a separate stdlib Python
supervisor launched by TermuxBoot after acceptance. It neither installs runit
nor adds a second supervisor around the tunnel.

## Lifecycle and ownership

The supervisor has a private single-instance file lock and private Unix control
socket. The controller retains its own separate lock. A manually running
controller is not adopted or killed; a duplicate child exits through the
controller's existing lock and restart attempts back off.

Before each child start, the supervisor performs only a four-second bounded
`adb -s emulator-5554 get-state` check. It does not reconnect, pair, change ADB
settings, or run an input/power command. A missing transport or failed child
start backs off for 5, 10, 20, 40, then at most 60 seconds. A child that runs for
at least two minutes resets the crash counter. No restart creates a canonical
Sesame session or changes rollout authorization.

One controller child owns its native helper. The helper remains in passive,
disarmed observation outside an authorized session; the existing controller's
fresh phone-source proofs, terminal source-loss fence, finite native lease, and
canonical app authorization govern grabbing and recovery. Restarting supervision
does not resume a run that lost continuous input provenance.

Stop sends SIGTERM to the exact owned controller handle. The controller can
release its native helper normally. After eight seconds, a noncooperative child
and its verified owned process group are killed, with a further two-second reap
bound. There is no PID-file kill, process-name kill, adoption, or global ADB stop.
Native EOF/lease expiry remains an independent fail-open path.

A config change, including setting activation back to disabled, ends the current
supervisor cleanly. `stop` records a private durable `operator-stop.json` marker
before stopping the owner. The configuration remains as written, but automatic
`ensure` checks and boot `run` checks respect that marker. Only an explicit
`start` removes it. The normal app `override` command remains the appropriate
way to end one TV session while retaining observation; supervision never clears
that canonical session decision.

## Restart after supervisor loss

The child-restart loop cannot repair the supervisor's own death. A boot-only
launch can therefore leave the guard unavailable for days after Android kills
that process, even though Termux itself remains open. `ensure` is an idempotent
liveness operation for an independent Android keeper and the boot hook:

```sh
"$PY" "$SUP/supervise.py" --config "$SUP/service.json" ensure
```

It first asks the private live control socket for status. If the socket is
stale, it checks the supervisor's exclusive ownership lock. It launches a new
supervisor only when no owner exists. A separate `ensure.lock` serializes
concurrent checks; the supervisor's original lock still arbitrates a concurrent
manual run. An unresponsive live owner is reported without killing or adopting
it. Cached PIDs and cached status never establish process ownership.

The operation waits at most six seconds for the new supervisor to answer. Its
result is `started`, `already_running`, `start_in_progress`, `start_pending`,
`owner_unresponsive`, `start_failed`, `disabled`, or `operator_stopped`. A live
supervisor response proves only supervisor liveness; the separate controller and
native observer still need their normal readiness/provenance checks. It does not
authorize playback, wake the TV, obtain a new token, clear a parent cancellation,
or modify controller session state. `ensure-controller.sh` is a fixed no-argument
entry point for the Android keeper.

The boot template now calls `ensure`. **An independent liveness caller is still
required** after boot: placing only this script in TermuxBoot does not cause it
to run again after a future process kill. The Android guard may invoke the fixed
script through Termux's permission-protected RUN_COMMAND service at a bounded
cadence, and before morning startup when observer readiness is missing. The
caller must use `ensure`, never `start`, and must wait for normal native readiness
before issuing a fresh, short-lived startup authorization.

## Bounded diagnostics

The private supervision state directory contains ownership and ensure locks, one live socket, a
cached status snapshot, and two journals of at most three 64-KiB files each.
An intentional service stop adds the small private operator-stop marker.
`service.jsonl`, `.1`, and `.2` include the once-per-minute status audit.
`events.jsonl`, `.1`, and `.2` retain startup, exit, backoff, session and input
events without those routine audits. Each journal rotates independently, so
routine heartbeats cannot discard a prior lockout failure. The total journal
size is bounded at 384 KiB; a large volume of actual events can still rotate
the oldest events. Both journals survive a normal supervisor restart.
Only a fixed list of diagnostic fields is retained, including the session ID
and native topology generation needed to correlate a lockout transition.
Unexpected child output is
recorded as a byte count, without its contents. Tokens, environment contents,
HTTP bodies, and raw command output are not copied into logs. Cached status is
explicitly labeled `cache`; `status` reads the live private socket.

## Validation before activation

On the actual Onn, using the existing isolated Python environment:

```sh
PY=/data/data/com.termux/files/home/onn-policy-20261110/venv/bin/python
SUP=/data/data/com.termux/files/home/onn-policy-20261110/controller/supervision
"$PY" "$SUP/supervise.py" --config "$SUP/service.json" validate
"$PY" "$SUP/supervise.py" --config "$SUP/service.json" run
"$PY" -m unittest discover -s "$SUP" -p 'test_*.py' -v
```

The second command reports `disabled` and exits. Tests exercise private config,
bounded logs, restart delays, owned subprocess cleanup, and an isolated Unix
control socket with an intentionally unavailable ADB executable. The isolated
supervisor and ensure tests cannot start the production controller or contact a
real Android device. They exercise concurrent ensure calls, an actual SIGKILL
of an owned test supervisor with a stale socket left behind, automatic restart,
and preservation of an intentional service stop. A separate existing
signal-boundary test uses the real ADB transport for a read-only readiness check
when available. Unix-socket tests are skipped on hosts whose sandbox forbids
AF_UNIX; run those tests on Termux before deployment.

After the separate real-input/playback/power/audio acceptance work succeeds,
review the exact paths and existing private token in `service.json`. Activation
requires explicitly changing `activation` to `enabled`, choosing the accepted
recovery mode, and installing the Boot candidate as an executable file named
`20-onn-policy`. Keep the config mode `0600` and the Boot hook mode `0700`.
Perform one supervised manual start and verify fresh passive phone-source
heartbeats, no unauthorized grab, single-instance behavior, and clean stop
before relying on reboot startup. This task does not perform those activation
steps.

Once installed, live service controls use:

```sh
"$PY" "$SUP/supervise.py" --config "$SUP/service.json" status
"$PY" "$SUP/supervise.py" --config "$SUP/service.json" stop
"$PY" "$SUP/supervise.py" --config "$SUP/service.json" start
```

## Input-origin evidence and allowed remaining checks

Read-only `getevent -lp` on November 11 reported eight devices:

| Current node | Device | Attribution used by existing native policy |
| --- | --- | --- |
| event0 | cec_input | CEC; actor unknown |
| event1 | gpio_keypad | Other; never inferred to be phone |
| event2 | adc_keypad | Other; never inferred to be phone |
| event3 | virtual-remote | Google TV phone candidate; native exact identity still required |
| event4 | input_ethrcu | Other power; actor unknown |
| event5 | input_btrcu | Other power; actor unknown |
| event6 | vad_keypad | Other power; actor unknown |
| event7 | Onn-Remote Keyboard | Physical candidate; native exact identity still required |

The virtual remote advertises Power, volume/mute, navigation, Home/Back,
playback, and Assistant capabilities. The Onn device independently advertises
those families of keys. `virtual-remote-2` is not currently present. Event numbers
are dynamic and are not identity rules. A capability list proves available keys,
not that a real phone action generated them.

The read attempt for `/proc/bus/input/devices` was denied and was not retried.
The successful capability query uses the ordinary read-only input metadata
interface. No input write, pairing, settings change, or synthetic key was used.
The prior ordinary `sendevent` denial remains a hard test boundary; this package
adds no alternate injection path.

Autonomous checks can verify fresh native STATUS responses, exact discovered
device identities, passive lease state, isolated authenticated HTTP policy,
bounded TEST grab/release without keys, and owned shutdown. They cannot prove
that a person's Google TV phone Power button or direct-TV SmartThings command
has a particular origin. Complete that final attribution by observing an actual
authorized phone action with the passive monitor, separately for Google TV and
every direct-TV remote path. Unattributed direct-TV/voice/CEC power events remain
unknown and do not gain the phone exemption. No physical-impossibility exception
is asserted.


## Android idle operation on the enrolled Onn

The controller and its local ADB server must retain loopback network access
while the display sleeps. A Termux wake lock alone does not establish that
access. On December 11, 2026 the Onn was in deep IDLE and Android's
`dumpsys netpolicy` reported Termux's UID effectively blocked by DOZE;
the local ADB server was listening but timed out, and Guard declined the
ordinary 07:00 startup because input observation was stale.

On an owner-authorized maintenance connection to the exact enrolled device,
inspect `cmd deviceidle get deep`, the Termux battery-optimization allowlist
entry, and its effective UID network policy. If Doze blocks Termux, exempt
only that app with the normal Android battery-optimization setting (the
equivalent authorized ADB command is `cmd deviceidle whitelist +com.termux`).
Do not disable global idle mode. Verify that the effective block is NONE
while the display remains asleep, then verify the existing local ADB
transport, current Guard observer sample, and ordinary next wake alarm.

An already-enrolled sole transport may still require a targeted reconnect
after an extended network interruption. Do not approve a new key or change
ADB authorization; unexpected, unauthorized, or ambiguous transports require
inspection. The keeper intentionally repairs only a sole explicitly offline
enrolled transport. A healthy process or listening port is not evidence of
a current observer sample. Preserve the operator stop marker and all normal
session admission and parent cancellation rules.
