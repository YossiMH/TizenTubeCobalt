# Onn Sesame session controller

## November 23 input-topology repair

Native protocol 4 separates finite physical restrictions from automatic
recovery. A phone input appearing/disappearing, or a bounded unresolved input
node transition, sends an ordered recovery-suspension event. The controller
keeps enforcing the existing authorized session deadline while immediately
cancelling automatic wake, input restoration, PIN entry, playback recovery,
morning-history publication, and new player leases. Previously dispatched player
leases are cleared when their bounded reply returns; their independent maximum
lifetime remains twelve seconds. Direct observation and authenticated phone-key
delivery continue. Actual phone Power/Home overrides retain their existing
terminal behavior. Input-descriptor, watcher, protocol, and liveness failures
still use the hard provenance-loss release path below.

The suspension is stored in private `recovery-hold.json` beside the controller
socket, using a mode `0600`, atomically replaced, fsynced record of at most 512
bytes. Schema 1 contains `hold: null` or a hold with `run_id`, `since_wall_ms`,
and an allowlisted `reason`; it contains no credential. Malformed/unreadable
state prevents automatic recovery. Before starting its tasks, each controller
process also fences recovery for any run admitted before that process launched.
This conservative startup rule applies even when the file is missing, contains
a valid cleared record, or contains an older hold: a failed write followed by
process death cannot silently restore same-run recovery from stale disk state.
Fresh status, fresh observer proof, and restarting the controller cannot alone
clear a hold for the same run. A new distinct signature-admitted scheduled morning
may clear it only when its start follows both the gap and controller launch, native topology is settled,
phone events are acknowledged, the grace period has passed, and a fresh ordered
input drain completes without intervening phone intent or a topology change.
This handoff works during the new `morning_starting` phase, before an episode
exists, so it does not deadlock that morning's authentication/history startup.
The clear is persisted before recovery authority is published in memory.

### December 1 same-run resumption after ordinary phone attachment

Opening or closing the paired phone remote without a key no longer has to leave
recovery disabled for the entire morning. The controller may retain an in-memory
continuity ticket when an already-authorized run encounters only
`phone_device_added`, `phone_device_removed`, or `topology_generation_advanced`.
The ticket is never persisted and cannot be reconstructed after a controller
restart, an unknown input-history gap, a native observer fault, or a parent key.
Later hotplug cannot relabel those stronger holds as ordinary attachment.

Retiring the topology hold requires eight seconds of wall-clock and monotonic
settling, a fresh settled protocol-4 watcher, the same actively grabbed finite
session, no queued or observed parent intent, and the same signed scheduled
admission. Each of two samples follows an ordered native input drain and a new
authenticated status read. Both must positively show the Onn awake, the TV
awake, and the Onn active on HDMI. The Sesame episode must be the same video,
playing in the foreground with advancing position. For the School loop, both
statuses must instead normalize the actually visible, protected active overlay;
an overlay is not required to own foreground. Unknown/off/paused observations
disqualify the ticket. A final ordered drain gives queued parent input priority
before the hold is durably cleared. Nothing in this procedure wakes or resumes
media to manufacture the required evidence.

A protocol-4 input watcher can prove a complete, settled empty phone-input set;
the parent need not keep the phone remote connected continuously. A newly known
phone input without its reader, pending classification, incomplete discovery,
watcher loss, or a changed topology generation prevents the native drain from
succeeding. Legacy protocol 3 still requires a positively identified phone input.
The regressions are in `tests/test_topology_resumption.py` and
`tests/test_topology_continuity.py`, together with the native drain tests.

`running` reports `recovery_suspended`, `recovery_suspension_reason`,
`recovery_suspension_run_id`, and the current `native_topology_generation`.
Session-transition diagnostics include the session ID. The behavioral and
real-file persistence regressions are in `tests/test_recovery_suspension.py`.

### Bounded diagnostic recovery while retaining a production hold

The private mode-`0600` control socket accepts one operator-authorized diagnostic
grant. This supports the existing DUMP-protected `test_morning_window` route and
the helper's actual signed alarm after hours. It does not clear or rewrite
`recovery-hold.json`; the normal scheduled-morning handoff above is unchanged.

Send one ASCII line containing `arm-morning-diagnostic ` followed by this JSON:

```json
{"schema":1,"scheduled_wall_ms":1795500000000,"duration_seconds":180,"expected_hold_run_id":"closed-physical-test"}
```

Use the actual next helper alarm's wall time and the current hold's run ID
(`null` is allowed for a hold with unknown identity). The alarm must be in the
next 60 seconds, and the duration must be 30–180 seconds. The controller requires
terminal canonical episode/window state, enabled rollout, available durable
storage, acknowledged phone events, elapsed phone grace, and fresh settled
protocol-4 input proof. Arming drains native input and revalidates the complete
hold and captured phone/observer/topology generations before returning `armed`.
Arming alone permits no automatic action.

The grant can be claimed once by the exact signed diagnostic STARTING run whose
UUID and `diagnostic_alarm_wall_ms` match the app's separate admission. It must
start within the protected alarm window, follow the held incident, have fresh
five-second startup authorization, and have a canonical cutoff inside the
operator grant. A second ordered native drain precedes the claim. An already
`succeeded` startup authorization can establish this admission within its original
five-second bounds; it grants no new PIN-entry permission. Startup authentication,
history, player leases, and recovery then remain scoped to that exact run.
Unrelated manual authentication remains subject to the production hold.

The grant's wall and monotonic deadlines both apply. A parent action, topology
change, observer fault, changed/terminal run, observed clock rollback, or expiry
revokes it permanently and cancels its recovery work. Owned player leases are
cleared through the existing bounded paths. Restart discards the in-memory grant
and retains the production recovery fence. `cancel-morning-diagnostic` is an
idempotent private-socket command that revokes this grant and waits for its owned
cleanup; it does not change the broader app session or the durable hold.

For actual acceptance, arm the app's shorter diagnostic first (for example,
165 seconds with fallback after 120 seconds), then the controller's 180-second
grant, using the same exact alarm time. This accounts for the two arming calls
without extending the app's canonical cutoff. Restore/verify the regular helper
alarm through its existing setup route after the bounded check.

`running.diagnostic_recovery` reports `phase`, `reason`, exact claimed `run_id`,
alarm time, both controller deadlines, and the canonical cutoff. During a claimed
diagnostic, `recovery_suspended` continues to describe the retained production
hold. Acceptance must check the claimed diagnostic separately and verify that
the hold bytes remain unchanged. Bounded `diagnostic_recovery` journal events
report phase/reason/run only. Separate `morning_status` events retain the banner's
own run, phase, and reason even when the canonical episode still names a prior
terminal session. Tests are in `tests/test_diagnostic_recovery.py`.

## November 17 school-banner integration

The Python package and native C sources in this directory match the recovered
controller baseline plus the reviewed banner integration. The controller consumes
the app's separate canonical `school_banner` authorization, requires a visible
overlay and fresh phone-source proof, and allows only power/input restoration
during the banner. An accepted phone action suppresses restrictions immediately.
The player lease is finite, is rechecked after debugger forwarding, and clears
in order after phone intent. A same-run episode-to-banner transition cancels
remaining episode recovery actions.

A waiting banner can retain actual-end observation after the episode's original
protection deadline; that does not renew expired episode recovery authority.
Status exposes the exact native lease state and physical grab inventory for
acceptance. See [integration/deployment status](../morning_school_banner_20261117/README.md)
and the 20 added regressions in `tests/test_school_banner.py`.


Python 3.10+ controller intended to run in private Termux storage. The Android
policy app owns the daily session and authorization state. This process is an
adapter: it supervises one native input helper, relays positively identified
phone keys, observes playback/power/input, and requests bounded recovery.

## Run

Keep `onn_session_policy/` beside `onn_session_controller.py`, or run the package
with `python3 -m onn_session_policy` from this directory. Select the existing
authorized ADB target explicitly. The example serial is the integration target;
use the serial shown by the Termux ADB installation on the actual device.

```sh
python3 onn_session_controller.py --serial emulator-5554 get-token
python3 onn_session_controller.py --serial emulator-5554 status
python3 onn_session_controller.py --serial emulator-5554 run \
  --native-path /data/local/tmp/onn-policy-20261110/onn_input_guard
```

The first command obtains the token through the protected admin receiver. It
saves the token atomically in a mode `0600` file inside a mode `0700` directory.
It prints only `token_saved`. Default state directory:
`~/.local/state/onn-session-policy`. `--state-dir` and `--token-file` can select
other private paths. Raw broadcast output, tokens, and HTTP bodies are never
logged. The HTTP client can send the bearer token only to `127.0.0.1`.

Recovery defaults to observation until real phone power classification and
integrated operation have been verified. Enable it explicitly afterward:

```sh
python3 onn_session_controller.py --serial emulator-5554 run \
  --native-path /data/local/tmp/onn-policy-20261110/onn_input_guard \
  --recovery-mode enabled
```

Both modes require canonical app status `rollout: "enabled"` before grabbing
hardware for scheduled sessions. Protected `session_mode: "test"` permits a
bounded test while rollout remains prepared, only when expiring within 60 seconds;
it never wakes, changes input, launches, or resumes playback. Missing rollout
authorization defaults to prepared. These commands do not enable app rollout.

The protected `session_mode: "power_probe"` is a separate disposable probe of at
most sixty seconds. With fresh observer proof, active phase, and explicit
`--recovery-mode enabled`, it permits wake and one-touch-play only after a fresh
asleep or inactive-source observation. It skips media sampling and never calls
app recovery or launches playback. Phone intent, observer loss, retry limits,
and expiry still stop it. It can remain under prepared rollout throughout; it
does not authorize scheduled enforcement.

The default native binary path without `--native-path` is
`/data/local/tmp/onn-policy/onn_input_guard`. The date-specific path above matches
the currently built integration binary; deployment should choose a stable path.

The [disabled startup package](supervision/README.md) supplies a separate owned
TermuxBoot supervisor for installation after acceptance. Its staged configuration
does not start anything, and no new Boot hook is installed. The controller runs
in the foreground, handles SIGINT/SIGTERM, and retains its private single-instance
lock. The existing tunnel supervisor and wake lock remain separately owned.

## Assistant controls

```sh
python3 onn_session_controller.py --serial emulator-5554 running
python3 onn_session_controller.py --serial emulator-5554 probe
python3 onn_session_controller.py --serial emulator-5554 override
python3 onn_session_controller.py --serial emulator-5554 stop
```

`running` uses the private controller Unix socket and reports live process and
state-source information. `status` reads fresh canonical app status. `probe`
uses the protected read-only app health command. `override` stops the current app
session and immediately requests a controller refresh; the future daily schedule
remains app-owned. `stop` attempts that same assistant override and then shuts
down this controller, including its owned native subprocess, even if the app
override request fails. It never kills processes by name or by an unverified PID.

Stopping is not an implicit rearm. A subsequent daily session follows the app's
normal schedule and rollout state. Starting the controller again does not create
a playback session.

## State and timing

The native protocol provides an ordered `STATUS` / `DRAIN <nonce>` check before every wake,
one-touch-play, and app-recovery command. The reader consumes preceding phone
events before accepting the marker, then rechecks session/mode/generation and
fresh state. Busy, unavailable, timed-out, or older helpers permit no command.
This covers queued input; future input still cancels remaining commands.

The actual Samsung TV can finish waking after Android's one-touch-play shell
callback deadline. Only the exact exit-1 callback-deadline outcome permits up to
six seconds of passive confirmation: explicit TV power ON, Onn exactly Awake,
and local active source are all required. Reads are fresh and bounded, with
session and phone checks before/after. No extra wake or CEC command is sent.
`power_probe_confirmed` retains the original command-error classification and
means observed restored state, distinct from `power_probe_requested`.
Scheduled playback still requires normal authentication and a fresh input
barrier before app recovery. Other command errors remain failures.

The complete November 11 live power test and its preceding failures are recorded
in [power-recovery-tests-20261111.json](power-recovery-tests-20261111.json).

- Only fresh, live canonical state can authorize hardware grabbing. Failed
  requests retain a snapshot labeled `cache`, which cannot authorize actions.
- Grabbing requires phase `active`, `phone_paused`, or a separately authorized
  `school_banner`/`morning_starting`, an unexpired session,
  enabled rollout (or a protected test of at most sixty seconds), a proven live
  input observer, and no locally observed phone
  power stop or unresolved provenance fault.
- Canonical status requests begin every four seconds during active/paused
  sessions and every second while idle. Idle polls use only loopback HTTP;
  they do not spawn ADB commands or wake the device. Phone POST completion wakes the
  status loop immediately. A status older than five seconds cannot authorize
  recovery or a lease renewal.
- One native helper passively observes input throughout the controller lifetime,
  including prepared and idle periods. Normal inactivity and service failures
  send `DISARM` while keeping the observer alive. Session changes reset the lease
  with `DISARM`, without interrupting phone observation. Only allowed sessions
  receive `ARM 12000 <session_end_unix_ms>`. Native process failure has a
  ten-second restart backoff.
- Every three seconds the controller requests actual native `STATUS`. A
  solicited reply must arrive within four seconds. Protocol 4 requires a live
  input watcher for physical restriction proof, plus complete settled topology
  before recovery drains can succeed, including an observed empty phone set. Legacy
  protocol 3 still requires the phone source for all observer proof. The startup
  `ready` message alone provides no proof. Local observer proof expires after
  five seconds; process existence and remembered health never extend it.
  Native read errors and missing/stale replies create an immediate hard
  provenance fence. Protocol 4 topology gaps instead create the durable recovery
  suspension described above; legacy source removal/replacement stays terminal.
- A provenance fault cancels recovery and disarms first. The controller POSTs
  `native_health:unavailable` to terminally stop the app's current run, using the
  protected assistant override only if the POST fails. Until terminal stop is
  acknowledged, no fresh native response can rearm or recover. Status responses
  begun before that acknowledgement are invalidated. The affected run id remains
  blocked even after observation recovers; a distinct normal run is required.
- Shutdown sends `DISARM`, `QUIT`, then closes stdin. It waits at most one second
  before terminating its owned ADB child, then one further second before killing
  that same child if necessary. Native EOF and the maximum twelve-second lease
  provide independent release paths if transport shutdown is delayed.
- Every phone key from a positively identified phone input is POSTed in order.
  A non-volume key press fences recovery synchronously before the HTTP request.
  Navigation remains pending until its POST is acknowledged, subsequent status
  is fresh, and positive post-key PLAYING evidence matches the expected video
  and foreground player. Recovery also observes a minimum eight-second grace.
  The resolving PLAYING sample must itself be taken after that grace and be at
  most three seconds old when considered; an early playing sample cannot clear
  intent and then silently age through a later pause or missing telemetry.
  Missing, paused, or unknown telemetry never times out into a blind resume.
  Prestart phone input is retained. Linux `KEY_POWER` (`116`) or `KEY_SLEEP` (`142`) latches a
  stop for the current session, surviving old active status responses.
- Phone key release/repeat events and all volume events are relayed. Unknown,
  CEC, network, and physical sources never become phone intent by inference.
- Recovery requires phase `active`, scheduled session mode, fresh canonical
  status, and no phone fence. Power/input observation uses one fresh combined
  dumpsys command with a five-second timeout. Wake, one-touch-play, and protected
  app recover commands each have a four-second timeout. Phone intent cancels
  in-flight owned recovery commands before any subsequent command is issued.
- An explicitly sleeping Onn/TV or inactive local playback4 CEC source permits
  `KEYCODE_WAKEUP` and `cmd hdmi_control onetouchplay`. A paused matching video or
  a known different foreground package can request normal app recovery. Missing
  player markers and idle XML alone do not imply completion or launch playback.
- Recovery attempts are separated by at least ten seconds, limited to three in
  sixty seconds, followed by a sixty-second cooldown after the third attempt.
  Protected app recovery requires positively clear authentication status.
  Unknown or required authentication prevents app recovery. Power/input
  restoration may finish for an existing active session and reports
  `auth_required` or `auth_unknown`, leaving authentication to the normal app flow.

The controller never changes pairing, Bluetooth, global HDMI/CEC settings,
accessibility settings, or input-device configuration. The native helper owns
physical-device identification, selective grabbing, volume forwarding, and its
independent fail-open lease.

## Actual media telemetry

`--media-source auto` (default) tries the existing Cobalt debugger and DIAL
concurrently. CDP is optional and requires `websocket-client==1.9.2` in the
controller's Python environment (`requirements-cdp.txt`). With that dependency
unavailable, auto mode continues using DIAL. `--media-source dial` disables CDP;
`--media-source cdp` requires it. `--debugger-port` defaults to `9222` and
`--player-port` to `8012`.

The CDP adapter discovers one YouTube TV page at `127.0.0.1:9222/json` or
`/json/list`, validates a loopback-only websocket URL at the same port, and reuses
the connection. Websocket redirects are disabled (`redirect_limit=0`) so the
loopback allowlist also holds after connection setup. Each whole sample has a
two-second budget. It sends only
`Runtime.evaluate` with this fixed read-only expression and `returnByValue:true`:

```javascript
JSON.stringify((function(){var a=window.__ttAllowedOnly,s=a&&a.state,m=s&&s.morningMedia;return m&&a.routeVideoId()===s.morningTrackedVideo?{video_id:s.morningTrackedVideo,position_seconds:Number(m.currentTime),duration_seconds:Number(m.duration),playing:m.ended?'ended':m.paused?'paused':'playing',sample_wall_ms:Date.now()}:null})())
```

Only actual `HTMLMediaElement.ended` evidence is sent as `playing:"ended"`.
Reaching a duration or seeing paused/idle/missing state never synthesizes ended.
Missing/invalid/stale samples are ignored. An ended sample suppresses recovery
while the app incorporates completion.

DIAL samples read only `ms_state`, `ms_playing`, `ms_playing_at`, and
`ms_position` from `/apps/YouTube`. Freshness is at most five seconds with at most
one second of future clock tolerance. DIAL reports duration as null and cannot
report ended. The default player package is `io.gh.yossim.tizentube.cobalt`.

## App HTTP protocol

All requests use `Authorization: Bearer <private token>` on the local app port
`8768`. GET `/status` requires schema `1` and these fields:

```json
{
  "schema": 1,
  "rollout": "enabled",
  "session_mode": "scheduled",
  "authentication": "clear",
  "session": {
    "id": "daily-session-id",
    "video_id": "abcdefghijk",
    "phase": "active",
    "expires_at_ms": 1800000100000,
    "duration_seconds": null,
    "position_seconds": null
  },
  "foreground_package": "io.gh.yossim.tizentube.cobalt",
  "native_lease_status": "unknown"
}
```

Phases: `inactive`, `active`, `phone_paused`, `phone_stopped`, `completed`.
Rollout: `prepared`, `enabled`. Session mode: `scheduled`, `test`, `power_probe`.
Authentication: `unknown`, `clear`, `required`. Other app diagnostic fields are
ignored without changing the canonical app data.

POST `/event` sends JSON bodies no larger than 4096 bytes:

```json
{"type":"phone_key","linux_code":116,"value":1,"wall_ms":1800000000000}
{"type":"playback","video_id":"abcdefghijk","position_seconds":12.5,"duration_seconds":30.0,"playing":"playing","sample_wall_ms":1800000000000}
{"type":"recovery","result":"requested","reason":"input"}
{"type":"native_health","status":"physical_grabbed"}
{"type":"native_health","status":"monitoring","proof":"native_status","sample_wall_ms":1800000000000}
```

Playback state values: `playing`, `paused`, `ended`, `unknown`. Native health
values: `stopped`, `starting`, `lease_armed`, `physical_grabbed`, `disarmed`,
`unavailable`, `monitoring`. Only `monitoring` or `physical_grabbed` with explicit
`proof:native_status` and the actual fresh response receipt time establishes an
app heartbeat. Identical proof heartbeats are sent again after each STATUS reply;
remembered state is never replayed as proof. Other transitions are coalesced.
The app permits startup only with fresh proof and terminally stops active/paused
sessions when proof is lost or older than twelve seconds. Recovery reasons:
`power`, `input`, `playback`; results include `requested`, `auth_required`,
`cancelled`, `failed`, `auth_unknown`.

Protected admin receiver:

```sh
adb -s SERIAL shell am broadcast \
  -a dev.yossi.onnkeyguard.POLICY_ADMIN \
  -n dev.yossi.onnkeyguard/.PolicyAdminReceiver \
  --es command controller_token
```

The token command returns resultData JSON
`{"schema":1,"token":"<64 hexadecimal characters>","port":8768}`.
The controller also uses `status`, `probe`, `override`, and `recover` commands
according to their documented app behavior.

## Native protocol

Start one owned subprocess:

```sh
adb -s SERIAL shell -T /data/local/tmp/onn-policy/onn_input_guard --run
```

Write newline-delimited commands on its stdin:

```text
ARM 12000 <session_end_unix_ms>
DISARM
STATUS
QUIT
```

TTL must be from `1` through `15000` milliseconds; this controller uses `12000`.
Native JSON key lines use `kind:"key"`, `source:"phone"|"physical"|...`,
`input_id`, `code`, `value`, `wall_ms`, plus native diagnostic clocks. This
controller additionally accepts the source aliases `software` and `hardware`
and a `linux_code` alias. It forwards only positively identified phone/software
events. `cec`, `other_power`, `other`, `volume_bridge`, and unknown source labels
stay unknown to the phone policy.

## Verification

```sh
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

Tests exercise the real pure reducers/parsers, the sanitized actual HDMI
playback4 dump, real private token files, and a real local HTTP test server.
The controller smoke test starts the actual coordinator in inactive/prepared
state, reads its private socket, and shuts it down using an unavailable Android
executable so it cannot reach a real device. That
test skips specifically when host policy forbids AF_UNIX; a Termux smoke test
is then still required. This suite does not prove physical remote behavior,
real phone source classification, real Cobalt websocket/media access, TV wake,
or playback through an authentication gate.

