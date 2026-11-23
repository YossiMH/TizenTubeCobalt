# Scheduled morning after a completed test — 2026-11-23

## Incident and current status

The scheduled morning on November 23 began at 07:00:00.159 America/Los_Angeles
and was cancelled at 07:00:01.070 with `startup_auth_declined`. It never selected
or attempted to play an episode. The new signature-admitted banner was dismissed
with `session_disabled`. Later readback found the existing native observer healthy
and no newly recorded fault; it was not a separate native sample at 07:00.

The preceding overnight verification had stopped its bounded test episode and
released its physical input grab, but left Guard's administrative `session_mode`
as TEST. Our acceptance checked immediate release without checking that ordinary
scheduled admission still worked afterward. That incomplete cleanup caused this
morning's startup failure.

The terminal-scope repair is installed, ordinary scheduled readiness is restored,
and the installed lifecycle checks pass. A subsequent real signed-alarm check
passed STARTING admission, exact diagnostic-run authorization, and physical
restriction, then failed approximately 78 seconds into the run with
`account_selection_failed`. Its cleanup retained the durable hold and restored
the regular alarm. That attempt also exposed an independently reproduced
recovery-command defect. Both corrections are installed. A subsequent real
signed-alarm check passed all nine checks, including complete account history,
selected-episode playback advancement under physical restriction, parent-policy
release, and ordinary scheduled readiness afterward.

## Why a finished test disabled the next morning

`PolicyRuntime.syncSchoolBanner` required both an enabled rollout and SCHEDULED
mode. The previous canonical episode was already terminal, but its TEST mode
survived. The next signed STARTING admission therefore immediately encountered
`scheduledEnabled=false` and was dismissed. The existing successful-playback
confirmation would eventually set SCHEDULED mode, but startup could no longer
reach that confirmation. The controller also correctly refused ordinary
scheduled recovery while Guard reported TEST scope.

The [Guard repair](../../../onn_key_guard/recovery/probe_scope_20261123/README.md)
retires TEST and POWER_PROBE scope before banner synchronization whenever the
canonical episode is neither ACTIVE nor PHONE_PAUSED. It invalidates the existing
persistence cache so a mode-only change is saved even when the canonical ID,
phase, and expiry remain the same. Active and paused probes keep their original
limits. A terminal episode retains its identity and gains no playback authority.

The patch adds 52 DEX bytes to the single installed
`PolicyRuntime.syncSchoolBanner(long)` method. All 811 other methods and all 136
class inventories remain unchanged. Manifest, resources, player code, and media
payloads are retained. The [pinned builder](../../../onn_key_guard/recovery/probe_scope_20261123/patch_probe_scope.py)
and [build verification](../../../onn_key_guard/recovery/probe_scope_20261123/verification.json)
record the input/output hashes and exact method comparison. The resulting APK
requires the existing signing identity; the builder does not install it.

Installed signed APK SHA-256:

```text
6d26fed0fd59a22a8a6216f5525ed04bf0013de32f78a1005da7471ef6c1fc1d
```

## Recovery command rejected before reaching Android

During the first actual check, Android accepted the helper's primary player
launch. A Cast activity subsequently took the foreground, about 56 seconds after
the signed run began. The controller attempted morning recovery at approximately
58 and 70 seconds, but both requests failed at the adapter boundary. No recovery
broadcast reached Guard.

`Controller._recover()` already requested `morning_recover`, and the installed
Guard already implemented its bounded authenticated startup recovery. The
production `Android.admin()` allowlist omitted that command. The exact adapter
therefore raised `unsupported_admin_command` before invoking its shell boundary.
Earlier tests replaced `admin()` with a fake that accepted the command, concealing
this integration defect.

The repair adds only `morning_recover` to the existing exact command allowlist.
The existing protected receiver, native drain, authentication checks, signed
startup authorization, finite deadline, and parent cancellation remain in the
call path. The [permanent boundary regression](../../tests/test_android_admin_commands.py)
retains the actual `Android.admin()` method and substitutes only shell I/O. It
checks the exact broadcast, normal and escaped JSON replies, Guard rejection,
invalid replies, and arbitrary/modified command rejection. It fails on the
original adapter and passes all four test methods on the corrected adapter.

Installed adapter SHA-256:

```text
a7ad124cb7a5787fcbcd5ce7e4c78e7d55d2e366ed613e22ec7f5cd8de957de6
```

The primary launch and the blocked recovery requests are directly observed.
The first attempt did not capture whether the player completed its history
refresh before Cast took the foreground. The corrected actual check recorded
safe foreground, authentication and history-state transitions, plus a five-second
sample. It obtained complete history before episode selection. That run did not
need foreground recovery, so it does not establish that the adapter omission
was the sole cause of the first attempt's history loss. The dispatch defect is
independently reproduced and repaired.

## Verification evidence and its limits

| Check | Result | What it establishes |
| --- | --- | --- |
| Actual APK methods executed through DEX-to-JVM conversion | Same 92 checks: original APK fails 38 assertions; repaired APK fails 0 | Terminal scope retirement, mode-only persistence, same-boot restore, next signed admission, active/paused preservation, and parent veto |
| Additional actual APK restore checks | 24 checks pass | An already stopped episode restored after its original deadline stays terminal and cannot restart or renew under its old identity |
| Final integrated Python suite on the device | 143 tests pass, zero skips | Controller policy, diagnostic authority, event ordering, durable holds, and owned asynchronous cleanup |
| Production Android command boundary | Four new tests pass on host and device | The real adapter can send the existing protected morning recovery command and preserves rejection/error handling |
| Installed input lifecycle and mode acceptance | All 16 checks pass | Native topology handling and finite release remain functional; completed test scope returns to ordinary scheduling |
| Actual signed alarm after a terminal test | Startup and restriction pass; account selection fails | The repaired mode transition reaches the real startup path; this attempt does not establish successful episode playback |
| Actual signed alarm after the adapter correction | All nine checks pass | Complete history, actual selected playback advancement under the same finite restriction, parent-policy release, normal schedule and exact alarm restoration |
| Installed adapter outside an authorized morning | Guard returns `morning_recovery_not_authorized` | The corrected real adapter reaches the protected receiver, which preserves its inactive-state refusal |

The [permanent APK regression](../../../onn_key_guard/recovery/probe_scope_20261123/run_regression.py)
executes the supplied APK's real private synchronization, persistence, and restore
methods. Its fixtures replace the Android elapsed clock, preference I/O, and
renderer boundary. The [controller tests](../../tests/test_diagnostic_recovery.py)
exercise finite diagnostic authority and cancellation ownership, including delayed
cleanup that must leave a newer ordinary lease or task intact.

The first post-install assertion incorrectly required a saved
`PHONE_STOPPED/phone_power` receipt to keep exactly that phase and reason after a
restart beyond its original expiry. Existing, unchanged restore logic records
that expired episode as `COMPLETED/expired`. The failed assertion was retained in
the deployment evidence. The additional 24 checks exercised the actual restore
methods and confirmed the relevant invariant: the old identity, video, and
deadline remain unchanged; the old run has no grab or recovery authority and
cannot restart. The acceptance expectation was corrected to match that existing
terminal transition.

The later 147-test device invocation passed 144 tests, including all four new
adapter cases. Three native pipe tests stopped at their C fixture's `mkdtemp`
assertion because the invocation omitted a writable Android `TMPDIR`. The
unchanged three cases and four new adapter cases were then run with a private
writable temporary directory: all seven passed. Both the failed invocation and
the corrected result are retained; no production deadline or test assertion was
relaxed.

The successful signed run started at 11:19:47.401 America/Los_Angeles. Complete
history for 85 playlist entries was available by approximately 12.7 seconds.
The helper confirmed playback, and two fresh observations of the same selected
video advanced from 14.416401 to 16.424551 seconds over 2.007 seconds. Canonical
ACTIVE identity, the physical grab and the exact finite cutoff were checked
around those observations. The synthetic authenticated parent Power event then
released the episode and native grab. The durable hold remained byte-identical.

Final readback found the passive observer live, no physical grabs or recovery
work, the temporary diagnostic revoked, and SCHEDULED/ENABLED readiness. The
test's selected video was subsequently paused only after checking its exact
identity and visible player route. The prior Cast task no longer existed and
was not recreated. The next natural 07:00 run and actual handset presses remain
future observations; the observed signed-alarm test establishes the repaired
installed path's present behavior.

## Explicit, finite installed acceptance

[`verify_morning.py`](verify_morning.py) exercises the real helper SETUP/alarm
route after a known terminal bounded test. Running it changes playback and
requires `--allow-playback-test`. It also requires separate expected identities
for the terminal canonical test and the retained durable hold; these can name
different earlier runs. Supply those values privately from current device state.
Use a new private report path for every attempt.

The script records the regular helper alarm, schedules one alarm 30 seconds in
the future, and reads its exact RTC time. The existing DUMP-protected Guard test
command binds a 165-second window to that alarm and the installed helper's UID,
with fallback after 120 seconds. An owner-only controller socket then arms a
180-second diagnostic grant for the same alarm and expected hold.

The [diagnostic controller contract](../../README.md) requires fresh ordered
native drains when arming and claiming. Only the exact fresh signed STARTING run
can claim the grant. Its wall and monotonic deadlines and Guard's canonical
cutoff all apply. Parent input, topology changes, observer loss, terminal or
changed identity, clock rollback, and expiry revoke it. Restart discards it.
The ordinary production handoff rules remain in force, and the acceptance checks
that the durable hold's bytes remain unchanged.

The script requires observed STARTING restriction followed by canonical ACTIVE
state for the selected episode and two fresh advancing playback samples. It
then exercises an authenticated policy-level phone Power event and verifies
release. That event tests policy handling; the script does not press a physical
handset button. It checks that the canonical expiry is clamped to the authorized
window. Natural deadline expiry is a separate acceptance condition.

Cleanup independently drains the matching private grant's owned work, terminates
only the owned Guard diagnostic, closes the player reader, restores and verifies
the exact regular helper alarm, checks the hold's unchanged bytes, and reads back
ordinary scheduled readiness with no grab. An optional `--from-sleep` check also
returns the TV to sleep when ownership and parent-intent checks permit it. A
failed cleanup section does not prevent the other independent sections from
running. Mutations are not blindly retried after uncertain responses.

Both attempts preserved the regular alarm for November 24 at 07:00
America/Los_Angeles (`1795532400000` milliseconds since the epoch) and left their
diagnostics terminal. Raw run IDs, account observations, and device-specific
reports remain private.
