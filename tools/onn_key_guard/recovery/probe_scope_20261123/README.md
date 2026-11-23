# Finished probe scope and scheduled morning repair — 2026-11-23

## Observed failure

The 07:00 scheduled run was signature admitted, then cancelled within 910 ms
with `startup_auth_declined`. No candidate was selected or played. Guard retained
the terminal `phone_stopped` episode from the overnight twelve-second acceptance
check with `session_mode: test`. The new morning became `dismissed` with
`reason: session_disabled`. Native input observation remained healthy.

The previous acceptance released its grab and stopped its own test episode but
left the administrative TEST scope behind. `syncSchoolBanner` required both an
enabled rollout and SCHEDULED mode. It therefore disabled the newly admitted
STARTING window. Confirmation would normally set SCHEDULED mode only after
playback, which this cancelled startup could no longer reach. The Python
controller independently and correctly rejects scheduled recovery and a long
morning restriction under TEST mode.

## Correction and ownership

The patch changes only `PolicyRuntime.syncSchoolBanner(long)` in the exact
installed Guard APK. Immediately after obtaining the canonical episode snapshot,
it retires TEST or POWER_PROBE scope when the episode is no longer ACTIVE or
PHONE_PAUSED. It sets the current scope to SCHEDULED and clears the existing
`lastPersistedTransition` cache so the normal persistence path writes a mode-only
change even when the canonical ID, phase and expiry are unchanged.

Both existing callers use that method before banner synchronization. The normal
status/persistence path therefore heals a retained terminal scope before it can
disable another morning. The first sync after same-boot restoration does the
same. A crash before the asynchronous preference write leaves a terminal record
that is normalized again on the next sync.

The canonical episode ID, phase, deadline and reason, plus `last_start_result`,
remain unchanged. ACTIVE and PHONE_PAUSED probes retain their bounded scope.
Rollout, input observation, signature admission, startup deadlines and same-day
parent cancellation retain their existing checks. A closed episode acquires no
playback authority when its administrative scope is retired. No Python authority
check is relaxed by this patch.

The older complete Java tree omits later installed startup integrations. The
build therefore applies a pinned, one-method DEX patch instead of rebuilding that
tree. It adds no class, method, field, permission, component or resource.

## Reproduce the package

The private installed APK input must have SHA-256
`cab3f6c55786e56d7f7bf5c5cc3a5379bc71e5c6d5df0482d4647af851827b47`.
The builder also pins its DEX and the exact target method. Use smali/baksmali
3.0.9 and JDK 21. The classpath file contains the colon-separated absolute paths
to those tools and their runtime dependency JARs.

```sh
python patch_probe_scope.py \
  --base /path/to/verified-installed-guard.apk \
  --smali-classpath-file /path/to/assembler-classpath.txt \
  --output /path/to/empty-build-directory
```

The builder assembles and disassembles the candidate, then compares every class
header, method inventory, and method body. Only the pinned target method may
change, and its readback must match the exact intended instruction sequence.
All 811 other methods and all 136 class inventories remain unchanged. DEX version,
header signature, size and checksum are verified. The manifest, resources, player
script/checksum and media metadata are retained byte for byte. Only `classes.dex`
changes; the three obsolete `META-INF` signature files are removed. The resulting
APK is unsigned and requires the existing signing identity. This builder neither
signs nor installs it.

## Permanent regression

`run_regression.py` converts the supplied APK's DEX to JVM classes using dex2jar
2.4.28. It executes the actual private `syncSchoolBanner`,
`persistSessionTransition` and `restoreSameBootSession` methods and the actual
APK's session, observer and banner policies. Fixtures replace only Android's
elapsed clock, preference I/O and renderer boundary. The renderer fixture passes
the actual synchronization arguments into the actual pure banner policy.

```sh
python run_regression.py \
  --apk /path/to/original-or-candidate.apk \
  --android-jar /path/to/android-36/android.jar \
  --dex2jar-classpath-file /path/to/dex2jar-classpath.txt \
  --json-jar /path/to/json-20240303.jar \
  --output /path/to/empty-test-directory
```

The same 92 checks fail 38 assertions on the original APK and pass on the
candidate. They cover terminal TEST/POWER_PROBE state, mode-only persistence,
actual expiry, same-boot restoration, the next admitted morning, disabled rollout,
unchanged active/paused probes, canonical receipt preservation and parent veto.
The runner uses strict Java warnings and records source, APK, DEX, converted JAR
and dependency hashes alongside the result.

The executable host regression establishes the runtime transition and persistence
boundary. Android package verification, real administrative test completion and a
subsequent signed helper admission remain separate installed acceptance steps.
The existing input-topology correction and episode/history selection are unchanged.

[Build and host verification receipt](verification.json)
