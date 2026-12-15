# Guard-owned morning clock and same-epoch continuation (candidate)

This is a source checkpoint, not an enrolled or installed Guard, and does not
change the existing alarm, release workflow, APKs, or parental settings.

The scheduled wake and the morning hold are separate authorities:

* The household clock restricts other content from 07:00 through 09:29:59
  America/Los_Angeles on configured mornings, even if no episode or input
  observer can start. At 09:30 it returns to the ordinary allowlist.
* Only an actual Android key from the already enrolled paired remote route can
  grant a durable override for the local day. Volume, Cast, a user-supplied key
  label, unknown sources, or generic system input cannot grant it. The ordinary
  Cast/allowlist is unchanged.
* Signed startup admission and the original deadline remain immutable. The
  same Guard must have independently covered the paired-input path during a
  controller break or a positively classified phone-device rebind. Hold
  other shows while waiting for a fresh ordered native drain and fresh
  actual-player evidence. A new phone key or an operator stop is a veto.
* A real already-advancing selected episode is observed, not reopened.
  Uninitialized/unknown, other media, and paused media never count as proof of
  a safe launch. The first ordinary launch and first recovered launch share
  a single atomic reservation. A consumed or uncertain reservation does not
  send another launch. A crashed Guard cannot claim it captured input
  during its absence.
* A known phone node can be removed/re-added without lifting the hold. A
  topology generation with unknown provenance is not silently classified as
  a harmless phone rebind. No new polling loop or watchdog is introduced.

## Build and test

Compile these production and test classes together with the existing
`RemoteIdentity.java` and `PhysicalKeyGate.java` from
`tools/onn_key_guard/src/dev/yossi/onnkeyguard` using Java 8 compatibility.
Run `MorningSafetyPolicyTest`, `MorningContinuityTest`, and
`MorningRebindTest`. The tests use the exact existing Android input identity
classifier with Java fixtures, and exercise an atomic private file store on
the host. They do not generate Android input.

## Device integration gates

1. Wire the key event into the already installed Guard accessibility service,
   distinct from ordinary Cast and the existing native phone event POST.
   Require a real paired-remote provenance test before treating this
   independent watcher as continuous.
2. Wire the clock guard to native input/app containment and the signed Cobalt
   player decision across direct launch, back, tile, Search, Shuffle, Play
   Mix and Cast. Use the existing signed app boundary rather than a public
   localhost approval endpoint. Do not change stock app identity or ordinary
   whitelist semantics.
3. Wire the admission, selected episode, actual player observations and
   one-start reservation to the existing signed epoch and both ordinary and
   resumed launch paths. Keep the old deadline, test grant, and irreversible
   operator vetoes intact.
4. Measure a real cold wake and visible advancing selected episode; then
   separately force loss of the owned controller and observe recovery on the
   actual TV. Verify the independent 09:30 boundary and try a physical
   remote and an already paired phone remote. A Java test or a signed alarm
   receipt alone is not that acceptance evidence.
