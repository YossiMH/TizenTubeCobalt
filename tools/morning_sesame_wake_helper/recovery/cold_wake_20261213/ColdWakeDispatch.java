package dev.yossi.morningsesame;

import android.content.Context;
import android.hardware.display.DisplayManager;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.view.Display;

/**
 * A cold wake and a startup grant are different operations. Observe the
 * ORIGINAL run before its wake lock, then let the Android display path
 * settle BEFORE requesting a grant. Never renew, replace or retry a grant.
 * Called only from AlarmReceiver on the main looper. The existing genuine
 * alarm check, scheduleNext, wake lock, startup fence, authorize/decline
 * logic, expiry, phone priority and pending result are still authoritative.
 */
final class ColdWakeDispatch implements Runnable {
    private static final long RUN_MS = 300000L;
    private static final long POLL = 100L, SETTLE = 2400L, STABLE = 300L, CAP = 2800L;
    // Main-thread, single-use observation, not an authority. A newer begin
    // invalidates an older observation; checkpoint rejects superseded work.
    private static String observedRun;
    private static boolean observedCold;
    private static long observedAt;
    private final Context context;
    private final String run;
    private final Runnable accepted, done;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final long observed, startedWall;
    private long stableSince = -1;
    private boolean ended, wasInteractive;

    static String begin(Context ctx, String source) {
        observedRun = null;
        observedAt = SystemClock.elapsedRealtime();
        observedCold = !interactive(ctx);
        String id = RunCoordinator.begin(ctx, source);
        observedRun = id;
        return id;
    }

    static void request(Context ctx, String id, Runnable accepted, Runnable done) {
        if (id == null || !id.equals(observedRun)) {
            done.run();
            return;
        }
        observedRun = null;
        if (!observedCold) {
            StartupAuthenticationCoordinator.request(ctx, id, accepted, done);
            return;
        }
        new ColdWakeDispatch(ctx, id, accepted, done, observedAt).run();
    }

    private ColdWakeDispatch(Context ctx, String id, Runnable accepted, Runnable done, long observed) {
        this.context = ctx.getApplicationContext();
        this.run = id;
        this.accepted = accepted;
        this.done = done;
        this.observed = observed;
        this.startedWall = RunCoordinator.startupDeadlineWall(context, id) - RUN_MS;
    }

    private static boolean interactive(Context ctx) {
        try {
            PowerManager pm = (PowerManager)ctx.getSystemService(Context.POWER_SERVICE);
            return pm != null && pm.isInteractive();
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    private boolean screenOn() {
        // Android's display becoming stable is useful for cold UI timing.
        // This is NOT CEC proof of the TV's actual picture or selected HDMI.
        try {
            DisplayManager dm = (DisplayManager)context.getSystemService(Context.DISPLAY_SERVICE);
            Display display = dm == null ? null : dm.getDisplay(Display.DEFAULT_DISPLAY);
            return display != null && display.getState() == Display.STATE_ON;
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    private boolean current() {
        if (!RunCoordinator.checkpoint(context, run) ||
            RunCoordinator.startupDeadlineWall(context, run) != startedWall + RUN_MS ||
            !interactive(context) || !screenOn()) return false;
        long age = SystemClock.elapsedRealtime() - observed;
        long wall = System.currentTimeMillis() - startedWall;
        return startedWall > 0 && age >= 0 && age <= CAP && wall >= 0 && wall <= CAP;
    }

    private void decline() {
        ended = true;
        try {
            if (RunCoordinator.isActive(context, run))
                RunCoordinator.finish(context, run, "cancelled", "cold_display_not_ready");
        } finally {
            done.run();
        }
    }

    @Override public void run() {
        if (ended) return;
        boolean awake = interactive(context);
        if (wasInteractive && !awake) { decline(); return; }
        wasInteractive |= awake;
        boolean ready = awake && screenOn();
        long now = SystemClock.elapsedRealtime();
        if (!ready) stableSince = -1;
        else if (stableSince < 0) stableSince = now;
        if (ready && now - observed >= SETTLE && now - stableSince >= STABLE) {
            // Re-read both clocks and the live run AFTER any slow calls.
            // No previous proof can enter the original, single dispatch.
            if (!current()) { decline(); return; }
            ended = true;
            StartupAuthenticationCoordinator.request(context, run, accepted, done);
        } else if (now < observed || now - observed >= CAP ||
                   !main.postDelayed(this, Math.min(POLL, CAP - (now - observed)))) {
            decline();
        }
    }
}
