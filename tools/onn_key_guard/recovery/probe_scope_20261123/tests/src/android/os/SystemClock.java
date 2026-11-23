package android.os;
/** Host boundary: a stable elapsed clock, never a device clock change. */
public final class SystemClock {
    private SystemClock() {}
    public static long elapsedRealtime() { return 100000L; }
}
