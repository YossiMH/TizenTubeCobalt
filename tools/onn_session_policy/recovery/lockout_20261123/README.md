# Phone input lifecycle lockout repair — 2026-11-23

## Diagnosis

The protocol-3 input helper treated a new or disappearing phone input node as
terminal loss of provenance. Even a zero-key transient node released the
physical remote grab and stopped the helper. The controller then terminally
ended the admitted morning. This mechanism is present in retained device logs
and was reproduced against the original source.

The precise action during the reported November 19/20 incident is not retained.
A separate morning account-history selection failure was recorded, but the
existing signed STARTING admission already preserves finite protection through
that failure while the input observer remains live.

## Installed correction

Protocol 4 separates the finite physical restriction from automatic recovery.
Phone attachment/removal and bounded transient identity changes produce an
ordered recovery-suspension generation while retaining the current physical
grab and its original deadline. Positively observed parent keys still take
precedence. Watch loss, input overflow, unexpected read failures, protocol or
pipe loss, and expired leases retain their release behavior.

The controller cancels automatic wake, HDMI-input, playback and startup
authentication actions for the affected run and records a bounded private hold.
A controller restart cannot restore recovery for a previously admitted run,
including when a previous persistence write failed. Only a later distinct,
signature-admitted scheduled morning with fresh settled native proof, an ordered
drain, acknowledged parent input and unchanged generations may clear the hold.

The helper's own volume device is exempted only through the kernel identity of
its owned uinput descriptor and matching sysfs link. This prevents ordinary
volume-bridge creation from suspending recovery.

Supervision now keeps significant events in an independently rotated journal.
Minute heartbeats cannot evict them. The existing service journal plus the new
event journal use at most six 64-KiB files in total.

## Verification

[Machine-readable verification](verification.json) records the exact installed
source and ARM executable hashes.

- The identical real-inotify zero-key lifecycle regression failed against the
  original native code and passed against the repair. The original stopped
  with result 37 and released protection; the repair retained its finite lease.
- The journal's original writer failed the significant-event retention check.
  The repaired writer passed, including a restart and 5,000 routine heartbeats.
- All 115 integrated controller tests passed on Onn Termux with no skips.
  The host run passed 114 with one unavailable Unix-socket test.
- All nine supervision tests passed on Onn Termux. Strict native builds,
  policy tests, real-pipe ordering tests, ASan and UBSan passed. Host leak
  detection was unavailable under ptrace and was disabled for that run.
- All 15 installed acceptance checks passed. Actual physical input event3
  stayed grabbed during zero-key phone attachment and removal under the same
  twelve-second authorization. Topology generations were 0, 1 and 3; 7,934 ms
  remained after removal. Own-volume-bridge creation kept generation 0.
- An authenticated synthetic parent Power policy event stopped the test session
  and released all grabs. Separate real native tests verified lease expiry,
  controller EOF, SIGTERM release and a subsequent fresh grab/release probe.
- Final readback confirmed the installed hashes, live passive observer, single
  supervisor start, private event journal, unchanged boot hook and ordinary
  07:00 alarm. The observed sleep and media state were preserved.

The controller has 21 new permanent recovery/persistence regressions and passed
independent review. A separate controller pre-repair behavioral run was not
performed; the native and journal Red/Green receipts are the behavioral baseline
evidence. Review found and corrected a failed-write/restart counterexample.

## Reproducing bounded device acceptance

Build `phone_lifecycle.c` with the Android NDK ARMv7 API-24 compiler using
`-std=c11 -Wall -Wextra -Werror -Wconversion -Wshadow -pedantic -O2`.
The fixture owns one temporary phone-shaped uinput device, sends no input events,
and destroys it on stdin closure, signal, or after three seconds.

With the reviewed controller already supervised and no existing protected
episode or morning window, run:

```sh
python verify_device.py \
  --controller-root /path/to/installed/controller \
  --state-dir /path/to/private/integration-state \
  --fixture /data/local/tmp/phone_lifecycle \
  --adb /path/to/adb --serial emulator-5554 \
  --report /path/to/private/device-acceptance.json \
  --allow-bounded-grab
```

The verifier admits at most twelve seconds through the existing protected TEST
API, checks real physical grabs across the fixture lifecycle, validates private
hold storage, and submits a synthetic authenticated policy Power event. It does
not establish actual handset-button attribution. Its marker read and cleanup
are bounded, and only its own active test session is cleaned up.

`native/tests/test_live.py` requires the supervised controller to be stopped
first because it starts its own native helper. Ordinary controller and
supervision unit tests use isolated fixtures. On Termux set `TMPDIR` to its
short standard private temporary directory
`/data/data/com.termux/files/usr/tmp`; a missing directory breaks the C fixture,
and a long staging path exceeds the kernel Unix-socket path limit.

## Operational record

The native binary is versioned separately, and only the existing service
configuration's native path changed. Exact preimages of the changed Python
modules, supervisor and configuration were retained for rollback. The APKs,
calendar exclusions, morning timing and profile authentication configuration
were not changed.

Natural next-morning behavior, physical/handset button presses and spoken voice
commands remain observations for a later real use. This repair establishes the
specific lockout continuity defect and its installed correction.
