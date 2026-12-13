# Onn physical input helper

This small Linux/Android process observes the known Onn, phone, CEC, hardware
power and Assistant input devices.
The daily playback controller can give it a short lease to take exclusive
ownership of enrolled non-phone kernel input streams. Phone, the owned volume
bridge and unclassified input devices are never grabbed. Volume keys pass through a dedicated
volume-only virtual input device, without launching processes per key.

## Build

The Onn already has Termux clang. No additional packages are required.

```sh
clang -std=c11 -Wall -Wextra -Werror -Wconversion -Wshadow -pedantic -O2 \
  onn_input_guard.c policy.c -o onn_input_guard
clang -std=c11 -Wall -Wextra -Werror -pedantic -O2 -I. \
  tests/test_policy.c policy.c -o test_policy
./test_policy
clang -std=c11 -Wall -Wextra -Werror -Wconversion -Wshadow -pedantic -O2 -I. \
  tests/test_drain.c policy.c -o test_drain
./test_drain
clang -std=c11 -Wall -Wextra -Werror -Wconversion -Wshadow -pedantic -O2 -I. \
  tests/test_grab_sources.c policy.c -o test_grab_sources
./test_grab_sources
clang -std=c11 -Wall -Wextra -Werror -Wconversion -Wshadow -pedantic -O2 -I. \
  tests/test_volume_warmup.c policy.c -o test_volume_warmup
./test_volume_warmup
```

The resulting ARM Android PIE depends only on system `libc.so` and `libdl.so`.
Place it in `/data/local/tmp/onn-policy-20261110/onn_input_guard` and run it as
the shell user through the already authenticated local ADB connection.

## Controller protocol

Start an owned subprocess with `adb -s emulator-5554 shell -T
/data/local/tmp/onn-policy-20261110/onn_input_guard --run`. Keep its stdin and
stdout pipes open. The inherited stdin is the only control channel; there is no
network listener or externally writable control file.

Send one complete line per command:

| Command | Effect |
| --- | --- |
| `ARM <ttl_ms> <session_end_unix_ms>` | Grants 1–15000 ms of protection, bounded by the daily session end. |
| `DISARM` | Immediately releases hardware input and clears the current session. |
| `STATUS` | Returns lease, volume-device, watcher, topology generation and current phone-fd status. |
| `DRAIN <nonce>` | Emits an ordered phone-input barrier for positive decimal nonce 1–2147483647. |
| `QUIT` | Releases input and exits. |

Renew every five seconds with the same session end. Changing a session end
without `DISARM` first is rejected and releases input. A six-hour upper bound
guards against an erroneous distant end time. TTL uses Android boot time,
including suspend, and the session end is also converted into a fixed boot-time
deadline so a backward wall-clock change cannot extend it.

JSON lines on stdout include:

- `ready`: process PID, protocol version 4 and maximum lease.
- `device`: confirmed identity and source (`physical`, `phone`, `cec`,
  `other_power`, or `assistant`). `input_id` means the Linux `eventN` number, not Android's
  independently assigned InputDevice ID.
- `key`: Linux `EV_KEY` code and value (0 release, 1 press, 2 repeat), source,
  monotonic/boot/wall timestamps and action (`observed`, `blocked`, or
  `volume_forwarded`). All phone keys are observed and passed through.
- `volume_ready`, `grabbed`, `released`, `lease`, `disarmed`, `error`, `stopped`:
  transitions for the controller to verify and record.
- `recovery_suspended`: increasing integer `topology_generation`, the affected
  `input_id`, and an allowlisted lifecycle reason. This precedes subsequent
  keys or proofs and suspends automatic recovery for the current run.
- `status`: `input_watch: "healthy"`, `topology` (`settled` or `pending`),
  `topology_generation`, and `phone_inputs` containing the currently open,
  verified phone `eventN` numbers, alongside the lease and volume state.
- `drain`: integer `nonce`, `result` (`clear`, `busy`, or `unavailable`), and
  `topology_generation`, following all phone-key records read for that barrier.

Protocol 4 separates physical input protection from recovery authority. A
phone node appearing or disappearing, or a short-lived unidentified input
node, increments the topology generation and emits `recovery_suspended`.
The existing physical grabs and finite lease remain in effect. A pending
identity suspends recovery immediately, before Android finishes applying node
permissions. Readable queued keys from a disappearing phone are delivered after
the suspension and before closing its fd, so positively observed parent input
still takes precedence. The controller records the suspension before consuming
later keys. Resuming recovery requires its explicit same-run policy transition,
fresh canonical session state and a new ordered settled-topology barrier;
a later status report alone cannot erase the suspension.

A healthy, settled watcher with completed initial discovery can prove an empty
phone input set. This does not require a parent to leave a phone remote connected.
Pending identities stay pending until inspected or their deletion is observed;
elapsed time cannot silently classify them as unrelated. A known phone whose
reader is not yet open makes the topology pending for recovery. Watch loss, input overflow,
unexpected fd/read failures, protocol loss and output backpressure still stop
the helper and release its grabs. A protocol-3 producer retains the old terminal
behavior on phone topology loss. A protocol-4 consumer without a recovery
suspension handler fails safely instead of continuing recovery.

The helper's own volume bridge is identified from `UI_GET_SYSNAME` on its owned
uinput fd and the exact corresponding sysfs event link. This allows Android's
normal permission-setting delay without suspending recovery for the helper's
own device. A missing or mismatched identity receives no exemption. The actual
physical grab still waits for the existing exact evdev bridge identity and its
settling interval.

The controlled observer registers the same volume-only bridge once after
initial discovery settles, rather than requiring Android to enumerate it while
the TV wakes. No ARM, key forwarding or hardware grab occurs from this warm-up.
The passive monitor mode never creates it. An unsuccessful registration leaves
the observer disarmed and able to use the usual ARM-time creation path. A
registration still pending after five seconds is destroyed if disarmed and
stops the helper if armed. These are readiness bounds, not lease extensions.

Before a power-recovery decision, send `STATUS` then `DRAIN <nonce>` in one
pipe write. The controller must process every preceding event and await the
matching marker. `DRAIN` reads each currently known, verified phone descriptor
using the normal bounded input reader (at most four batches of 32 records per
device), then polls those descriptors with a zero timeout. An unread backlog
returns `busy`; incomplete discovery, pending topology, a changed generation, disappearance,
EOF, or a poll error returns `unavailable`. Terminal input loss or output
backpressure may end the helper without a marker. None of those outcomes
authorizes recovery. The consumer accepts only the implemented protocol-3 and
protocol-4 barrier formats. With protocol 4, the generation must remain unchanged
from before the request through the solicited `STATUS` and matching `DRAIN`.
A zero-phone `clear` requires the same live watcher and two-sided topology checks;
it is evidence of no pending parent input in the observed set, never a parent
override. Protocol-3 consumers retain their original positive-phone requirement.

`clear` describes the known descriptors at that instant. It does not promise
that no later key or newly connected device will arrive. Recheck the controller
mode, session generation, and fresh state immediately before each wake or HDMI
action. Malformed nonces fail open through the normal invalid-command path;
signs, extra whitespace, and trailing tokens are rejected.

### Exact source enrollment (December 1, 2026)

`should_grab_source` is shared by the runtime acquisition loop, the bounded
grab/release probe and the key policy. It admits only these exact classifications:

| Input name | Bus | Vendor | Product | Source | Restricted during the finite lease |
| --- | --- | --- | --- | --- | --- |
| `Onn-Remote Keyboard` | `0005` | `0957` | `0031` | `physical` | Yes |
| `cec_input` | `0010` | `1b8e` | `0cec` | `cec` | Yes |
| `input_ethrcu`, `input_btrcu`, `vad_keypad` | `0010` | `0001` | `0001` | `other_power` | Yes |
| `virtual-search` | `0006` | `18d1` | `0100` | `assistant` | Yes |
| `virtual-remote` | `0006` | `18d1` | `0100` | `phone` | Never |
| `Onn Policy Volume` | `0006` | `1209` | `1110` | `volume_bridge` | Never |

The CEC and additional hardware-power tuples were read from the actual Onn's
`dumpsys input` on December 1. They were formerly observed but never grabbed.
The Assistant name is established by the installed Remote Service inspection in
[assistant-power-origin-20261111.md](../assistant-power-origin-20261111.md).
[AOSP's TV input bridge](https://android.googlesource.com/platform/frameworks/base/+/1072a5ea1efc/services/core/jni/com_android_server_tv_TvUinputBridge.cpp)
creates caller-named remote bridges with bus `0006`, vendor `18d1`, product `0100`.
No live `virtual-search` node was present in the December 1 read-only inventory;
that exact branch still requires installed observation when Assistant creates it.
Names with other tuples and unrecognized names remain unclassified. Discovery
repeats so event-number changes do not change source identity.

Every enrolled non-phone source follows the same balanced volume exception and
existing finite-lease release paths. Grab diagnostics retain the actual source
instead of labeling CEC or Assistant as physical. The new boundary test exercises
the production acquisition and key-reader code using real pipes and a recording
evdev-ioctl boundary. It verifies phone/bridge/unknown exemption, held-key safety,
power suppression, explicit release and cross-source volume balance. It is not
an actual remote-button or spoken-command acceptance test.

This filter covers evdev keys after their source has been grabbed. Direct TV IR,
direct Binder/HDMI standby and commands racing a newly created input node remain
outside that interception boundary; the controller and platform power controls
must handle those routes separately.

The helper waits for a volume device and for released physical keys before
grabbing. Hardware volume presses maintain paired down/up events, including
overlapping presses from identical devices. Physical device disconnect, disarm,
expiry, controller EOF, signal, input overflow, volume failure, and output
backpressure release the grab. Kernel file descriptor cleanup releases it after forced termination.
The single-instance lock prevents competing guard processes.

`--probe` performs an immediate grab/release for each enrolled non-phone source
and a volume virtual-device create/destroy, without sending keys.
`--monitor-ms N` (1–30000) observes only.

## Tests

The permanent pure-C behavior tests cover exact identity matching, TTL and
session expiry, clock shifts, paired volume events, disconnect cleanup, and
phone/unknown input bypass. They run on host GCC and on the actual Onn clang.

`tests/test_drain.c` uses ordinary anonymous pipes containing real Linux
`input_event` records, the production command parser/input reader, zero-time
polling, and an actual stdout pipe. It verifies queued power keys precede the
barrier, bounded backlogs cannot acknowledge clear, every known phone is read,
missing/disconnected/overflowed sources deny recovery, nonce validation, and
safe handling of a closed device from an older poll snapshot. Real inotify
create/delete events verify that finite physical protection survives lifecycle
gaps, queued parent keys retain ordering, pending identity suspends immediately,
and genuine watcher/input failures remain terminal. These tests make
no writes to actual input devices and perform no device grabs.

For cross-language reader tests, the same test executable accepts
`--protocol-stream`. A verified-phone fixture uses an anonymous input pipe
with one queued power key; stdin goes through the production command reader,
parser, input reader, and output writer. `STATUS`, `DRAIN <nonce>`, and `QUIT`
therefore exercise actual C protocol output rather than a substitute peer. The
fixture remains disarmed, creates no volume device, and exits within ten seconds.

`--topology-protocol-stream` adds a real inotify lifecycle gap and queued Home
key to an anonymous-pipe fixture carrying a finite lease. The Python
`test_topology_continuity.py` consumer verifies the suspension callback arrives
before keys and new watcher proof, rejects a generation-changing barrier, and
retains the physical lease state. These fixtures establish protocol behavior;
real-device validation separately checks kernel grabs and the owned bridge's
sysfs identity.

The real-device checks require explicit coordination with the main controller:

```sh
python tests/test_live.py --allow-bounded-grab --report live-results.json
```

They briefly activate real kernel grabs to check TTL expiry, controller EOF,
SIGTERM cleanup, and a fresh successful probe after every process has exited.
They generate no keypresses. Actual hardware-volume and phone-control checks
belong to the integrated playback tests; the pure-C tests alone do not establish
TV behavior.

