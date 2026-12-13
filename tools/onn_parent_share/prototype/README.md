# Parent Play Once: isolated proposal, not a Cast implementation

This folder is **not packaged, registered or enabled** on either device. It
cannot grant a video in TizenTube+. No changes here should be interpreted as
approval for ordinary Cast intents, launch URLs, caller-supplied phone names,
playlist items or a browser API to bypass filtering.

If a linked TV cannot attest that a specific enrolled parent selected a
specific video, the fallback design is **Share → Play once on [paired TV]**
in YouTube on the parent phone. This preserves the decision on the phone,
but unlike normal Cast needs a separate phone share target, a receiver
integration, and a one-time owner-authorized pairing. Neither the official
YouTube sender nor the system Cast receiver supplies this custom protocol.

* ReviewPhone accepts only the text of a single allowed YouTube URL. A
  matching Android ClipData text mirror is fine. No streams, nested intents,
  queue, tracking fields, destination addresses, or routing extras are used.
* VisibleShare prepares a local confirmation. No offer, signature or delivery
  happens on receipt, preview, dismissal or automatic restoration. Granting
  requires the visible positive action on the enrolled, unlocked phone.
* ShareOnce binds an ephemeral challenge to a particular receiver and one
  video. Check local restrictions on both devices, not only at enrollment.
  No activity can resume permission after revocation, profile change,
  disconnect, timeout, navigation or a new item. Never persist a one-off
  exception as a library like or permit autoplay on its basis.

Before shipping: supply an owner-authenticated, mutually paired transport,
a nonexportable local signing key, a lifecycle-aware review UI, and a trusted
native player authorization boundary. Terminate on disconnect, pairing
revocation, school/parent controls, player errors and profile changes.
The app must stop the item before navigation or transition. Plain HTTP and
web-script assertions of the selected item are not substitutes. The
Channel and LocalPhone interfaces here only have **in-memory tests**.
Do not enable debug receivers or publish a generic player exception.

## Offline checks

Use JDK 8 or later. In this directory, with a temporary output directory:

    javac -Xlint:all -Werror -d "$out" ShareOnce*.java VisibleShare*.java
    java -cp "$out" dev.yossi.parentplay.ShareOnceTest
    java -cp "$out" dev.yossi.parentplay.VisibleShareTest

ReviewPhone.java additionally compiles against Android API 32 android.jar.
It does not have a device test yet. Fixtures use fresh test keys only.
