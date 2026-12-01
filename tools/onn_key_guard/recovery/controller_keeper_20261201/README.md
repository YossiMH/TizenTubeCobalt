# Controller keeper — December 1, 2026

The current installed Onn Key Guard can remain alive after the external policy
controller stops. Without that controller, Android cannot maintain its native
physical-key lease. This patch requests idempotent process supervision when the
accessibility service connects and once a minute from its existing attached-only
policy tick.

The fixed Termux command executes only
`supervise.py --config service.json ensure`, using the existing private Python
environment and configuration. It respects disabled activation and the new
durable operator-stop marker. It does not wake the TV, start playback, alter
session authority, clear parent cancellation or recover a session whose observer
provenance was lost. Fresh native input proof remains required by the existing
admission logic.

## Exact patch boundary

Base installed APK SHA-256:
`6d26fed0fd59a22a8a6216f5525ed04bf0013de32f78a1005da7471ef6c1fc1d`.

Only `KeyGuardService.onServiceConnected()` and `PolicyRuntime$2.run()` gain
keeper calls. The only new class is `ControllerKeeper`. The manifest gains a
`com.termux.permission.RUN_COMMAND` uses-permission and a `com.termux` child of
the existing package queries. No component is added or exported. The binary
manifest patch preserves every original XML chunk other than its append-only
string pool, all old string indexes and every original declaration. All existing
methods except the two exact hooks, class headers, resources and media/player
assets are checked after DEX assembly and archive reconstruction.

The full checked-in Java app predates the installed APK; do not rebuild it.
`build_keeper.py` requires the exact current APK and smali/baksmali 2.5.2
classpath, an Android SDK `android.jar`/D8 and a JDK. It produces an unsigned APK.
Sign with the existing app identity, verify the certificate, then install in
place. Changing signatures would break the signed helper/Guard protocol.

## Device prerequisites and verification

Termux must already be installed, `allow-external-apps=true` must be set in its
private properties, and the new declared dangerous permission must be granted
to `dev.yossi.onnkeyguard`. The keeper checks that grant before dispatch. The
package query is required for the current target SDK 35. Background command mode
avoids creating or opening a terminal activity. A foreground-service dispatch
receipt does not establish actual controller readiness.

Run `run_regression.py` with the exact baseline, JDK and optional `aapt2`. These
host checks exercise the compiled helper against Android API stubs, fixed
arguments, denied permissions, exceptions, rate limits and independent manifest
decoding. They are not device acceptance.

On the device, verify a stopped supervisor is started once, healthy processes
are retained, intentional stop and disabled configuration stay stopped, and
fresh native observer proof appears while the TV state and session stay
unchanged. Verify actual system reconnection and at least one minute pulse,
including after a genuine controller failure. Preserve normal session and
schedule state after bounded tests.

## Startup race retained explicitly

The keeper prewarms supervision during normal idle operation. A total controller
failure immediately before the scheduled alarm still requires readiness before
the helper issues fresh startup authorization: existing observer warmup is eight
seconds, while the authorization's freshness bound is five seconds. This patch
does not lengthen that bound or retry a rejected run. A separate bounded
pre-authorization readiness step is required to prove that precise edge case.

Official integration references:

- https://github.com/termux/termux-app/wiki/RUN_COMMAND-Intent
- https://github.com/termux/termux-app/wiki/Termux-Libraries#target-sdk-30-package-visibility
- https://github.com/termux/termux-app/blob/master/app/src/main/java/com/termux/app/RunCommandService.java
