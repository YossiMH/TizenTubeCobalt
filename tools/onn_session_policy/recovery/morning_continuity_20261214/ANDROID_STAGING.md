# Android integration checkpoint

The Guard classes compile against the Android 35 platform JAR. The installed
primary DEX was disassembled and grafted at exact method anchors. After
rebuilding and disassembling it again, 135 of the 137 original classes were
unchanged; only KeyGuardService and SchoolBannerRuntime changed. The additive
classes are separate from the primary DEX, with no class names replacing
existing classes. No real device software, alarm or phone state is changed by
this source checkpoint.

The bridge qualifies a paired-device action through the original Android
KeyEvent and InputDevice (not Cast, UI automation, or an administrative
assertion). A short observation-only step offers evidence before enrollment.
Morning clock enrollment remains off until the existing DUMP-scoped owner
admin has a matching recent proof, and a shadow diagnostic has its own CPU,
phase, and persistence constraints. The existing user schedule and ordinary
app access remain untouched while unprovisioned.

The controller candidate reads only the bounded snapshot of a matching
signed epoch, requires the independent Guard incarnation and phone witnesses,
and does not grant authority based on unknown topology or a device-name list.
Its conditions are intentionally distinct from media/dispatch proof. This
checkpoint does not install or enable a controller rebind transition or assert
that the app is already reliable. The complete candidate must be exercised on
the actual TV across observed phone-node rebind and real owned controller loss.
