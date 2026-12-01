package dev.yossi.onnkeyguard;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.SystemClock;
import android.util.Log;

/**
 * Maintains the existing controller's process liveness only. The fixed Termux
 * entry point respects disabled configuration and the supervisor's durable
 * operator stop. It cannot admit, resume or grant authority to a TV session.
 *
 * There is no exported component, incoming command payload, shell, wake lock,
 * activity launch, power command or playback operation in this helper.
 */
public final class ControllerKeeper {
    private static final String TAG = "OnnControllerKeeper";
    private static final String PERMISSION = "com.termux.permission.RUN_COMMAND";
    private static final String ROOT = "/data/data/com.termux/files/home/onn-policy-20261110";
    private static final long MIN_INTERVAL_MS = 60000L;
    private static Context applicationContext;
    private static long lastAttemptAtMs = -1L;

    private ControllerKeeper() {}

    /** Called by the system-connected accessibility service, never a receiver. */
    public static synchronized void connect(Context context) {
        if (context == null) return;
        applicationContext = context.getApplicationContext();
        pulse();
    }

    /** Called by the existing attached-only policy tick; never blocks on a child. */
    public static synchronized void pulse() {
        Context context = applicationContext;
        if (context == null) return;
        long now = SystemClock.elapsedRealtime();
        if (lastAttemptAtMs >= 0L && now >= lastAttemptAtMs
                && now - lastAttemptAtMs < MIN_INTERVAL_MS) return;
        // Failed permission/service attempts are throttled as well as success.
        lastAttemptAtMs = now;
        try {
            if (context.checkSelfPermission(PERMISSION) != PackageManager.PERMISSION_GRANTED) {
                Log.w(TAG, "ensure unavailable: Termux command permission not granted");
                return;
            }
            Intent command = new Intent("com.termux.RUN_COMMAND");
            command.setClassName("com.termux", "com.termux.app.RunCommandService");
            command.putExtra("com.termux.RUN_COMMAND_PATH", ROOT + "/venv/bin/python");
            command.putExtra("com.termux.RUN_COMMAND_ARGUMENTS", new String[] {
                    ROOT + "/controller/supervision/supervise.py",
                    "--config", ROOT + "/controller/supervision/service.json", "ensure" });
            command.putExtra("com.termux.RUN_COMMAND_WORKDIR", ROOT + "/controller");
            command.putExtra("com.termux.RUN_COMMAND_BACKGROUND", true);
            ComponentName started = context.startForegroundService(command);
            // Dispatch does not assert controller readiness. Existing fresh
            // native input proof remains the sole admission/liveness evidence.
            Log.i(TAG, started == null ? "ensure dispatch unavailable" : "ensure dispatched");
        } catch (RuntimeException failure) {
            // A maintenance failure must not interrupt the existing policy tick.
            // No exception messages, command output or credentials are logged.
            Log.w(TAG, "ensure dispatch failed: " + failure.getClass().getSimpleName());
        }
    }
}
