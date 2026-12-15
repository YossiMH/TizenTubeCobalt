package dev.yossi.onnkeyguard;

import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import java.util.HashSet;
import java.util.Set;
import static dev.yossi.onnkeyguard.MorningSafetyPolicy.*;

/** Android Guard entry point. No service, window, timer, wake lock, or input injection is created. */
final class MorningAndroidKeys {
    private final MorningContinuity guard;
    private final Set<String> consumedDowns = new HashSet<>();
    private final Time time;
    private boolean connected;
    private boolean certified;
    private long pairedSequence;
    private boolean releasedOnLastKey;

    interface Time {
        long wallMs();
        long elapsedRealtimeMs();
        long uptimeMs();
    }

    private static final Time SYSTEM_TIME = new Time() {
        public long wallMs() { return System.currentTimeMillis(); }
        public long elapsedRealtimeMs() { return SystemClock.elapsedRealtime(); }
        public long uptimeMs() { return SystemClock.uptimeMillis(); }
    };

    MorningAndroidKeys(MorningContinuity guard) { this(guard, SYSTEM_TIME); }
    MorningAndroidKeys(MorningContinuity guard, Time clock) {
        this.guard = guard; this.time = clock;
    }

    /** KeyGuardService calls this after registering the actual Android event filter. */
    void connected(boolean independentlyCertifiedPairedRoute) {
        connected = true;
        certified = independentlyCertifiedPairedRoute;
        // Android owns this coverage. Never key it to Termux PID or a static evdev node list.
        guard.connected(time.elapsedRealtimeMs(), independentlyCertifiedPairedRoute);
    }

    /** On service interruption or invalid Android coverage; not a phone key or override. */
    void coverageLost() {
        connected = false;
        certified = false;
        guard.disconnected();
    }

    long pairedSequence() { return pairedSequence; }
    boolean justReleasedMorningHold() { return releasedOnLastKey; }

    /** Before returning false (pass-through) for a real parent key, persist its day-level override. */
    boolean onKeyEvent(KeyEvent actual) {
        releasedOnLastKey = false;
        if (actual == null) return false;
        final int action = actual.getAction(), code = actual.getKeyCode();
        final InputDevice osDevice = actual.getDevice();
        final String descriptor = osDevice == null ? "" : osDevice.getDescriptor();
        // Numbered event nodes can be reused during CEC wake. Keep the pairing scoped
        // to the actual input source, not a static instance id or a list signature.
        final String identity = actual.getDeviceId() + ":" + code + ":" + descriptor;
        if (action == KeyEvent.ACTION_UP && consumedDowns.remove(identity)) return true;
        if (action == KeyEvent.ACTION_DOWN) {
            if (actual.getRepeatCount() > 0 && consumedDowns.contains(identity)) return true;
            if (actual.getRepeatCount() == 0) consumedDowns.remove(identity);
        }
        final RemoteIdentity.Origin origin = RemoteIdentity.classify(actual.getDeviceId(),
                osDevice == null ? "" : osDevice.getName(), osDevice == null ? 0 : osDevice.getVendorId(),
                osDevice == null ? 0 : osDevice.getProductId(), osDevice == null ? "" : osDevice.getDescriptor());
        final long wall = time.wallMs(), nowUptime = time.uptimeMs();
        if (volume(code)) return false; // Existing native and Android volume/mute exception.
        final boolean validDownFromPairedRoute = connected && certified
                && origin == RemoteIdentity.Origin.SOFTWARE_REMOTE
                && action == KeyEvent.ACTION_DOWN && actual.getRepeatCount() == 0
                && actual.getEventTime() >= 0 && nowUptime >= actual.getEventTime()
                && nowUptime - actual.getEventTime() <= 1500;
        if (validDownFromPairedRoute && pairedSequence == Long.MAX_VALUE) {
            // Unknown sequence continuity must never be used to resume a signed epoch.
            coverageLost();
        } else if (validDownFromPairedRoute) {
            // A positive non-volume parent action vetoes a pending continuation even if it
            // isn't one of the intentional navigation keys that releases the morning clock hold.
            pairedSequence++;
            if (guard.observedPairedNavigation(wall, nowUptime, origin, action, code,
                    actual.getRepeatCount(), actual.getEventTime())) {
                releasedOnLastKey = true;
                return false;
            }
        }
        if (guard.decide(wall, Route.SYSTEM_BACK, false, false, null, null) != Gate.HOLD_OTHER_MEDIA)
            return false;
        // Everything not proven to be parent navigation remains restricted in this layer.
        // Consume balanced down/up pairs even when the clock/override changes between them.
        if (action == KeyEvent.ACTION_DOWN) {
            consumedDowns.add(identity);
            return true;
        }
        return action == KeyEvent.ACTION_MULTIPLE;
    }

    private static boolean volume(int key) { return key == 24 || key == 25 || key == 91 || key == 164; }
}
