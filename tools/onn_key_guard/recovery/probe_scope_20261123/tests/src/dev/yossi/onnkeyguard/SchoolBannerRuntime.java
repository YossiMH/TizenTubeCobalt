package dev.yossi.onnkeyguard;
/** Host rendering boundary; the actual APK's pure banner policy remains in use. */
public final class SchoolBannerRuntime {
    static SchoolBannerPolicy policy;
    static boolean enabled;
    static long now;
    private SchoolBannerRuntime() {}
    public static void sync(SesameSessionPolicy.Snapshot session, boolean scheduledEnabled,
            boolean observerLive, long wallMs) {
        enabled = scheduledEnabled;
        now = wallMs;
        if (policy != null) policy.observeSession(session.id, session.videoId,
                session.phase.name().toLowerCase(java.util.Locale.ROOT), session.reason,
                scheduledEnabled, observerLive, wallMs);
    }
    public static boolean physicalProtectionActive() {
        return policy != null && policy.snapshot(now).startupProtectionReady;
    }
}
