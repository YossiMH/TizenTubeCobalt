package dev.yossi.morningsesame;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.SystemClock;

/** Only the existing signature-protected StartupFenceReceiver calls this extension. */
final class StartupRebindHandoff {
    private static final String RUN="startup_fence_run", STATE="startup_fence_state";
    private static final String SAMPLE="startup_fence_sample_wall", ARRIVAL="startup_fence_received_elapsed";
    private static final String DEADLINE="startup_fence_deadline_wall";
    private static final String ELIGIBLE="same_signed_run_replacement_eligible";
    private static final String QUARANTINE="same_signed_run_quarantined";
    private static final String RETRIED="same_signed_run_resent_history";
    private static final String HISTORY="same_signed_run_waiting_for_history";

    private StartupRebindHandoff() {}

    static boolean keepsDeniedWorkPending(Context c,String run) {
        synchronized (RunCoordinator.class) {
            final SharedPreferences p=RunCoordinator.prefs(c);
            return run!=null && run.equals(p.getString(RUN,null))
                && (run.equals(p.getString(ELIGIBLE,null)) || run.equals(p.getString(QUARANTINE,null)))
                && RunCoordinator.isActive(c,run) && !terminal(p.getString(STATE,""))
                && p.getLong(DEADLINE,0L)>System.currentTimeMillis();
        }
    }

    static boolean holdsSelectionForSignedHistory(Context c,String run,boolean accountSampleMissing) {
        synchronized (RunCoordinator.class) {
            final SharedPreferences p=RunCoordinator.prefs(c);
            if (run==null || !run.equals(p.getString(RUN,null))
                    || !RunCoordinator.isActive(c,run)
                    || p.getLong(DEADLINE,0L)<=System.currentTimeMillis()
                    || terminal(p.getString(STATE,""))) return false;
            // Only an already bound, still-live same signed attempt may park. If a replacement
            // already used its one handoff, ordinary failure remains terminal rather than looping.
            if (!accountSampleMissing) {
                // Before calling the selector, establish sole ownership across late old work
                // and the deferred signed restart. Keep the existing checkpoint behavior.
                final long arrived=p.getLong(ARRIVAL,-1L), elapsed=SystemClock.elapsedRealtime();
                if (!"live".equals(p.getString(STATE,"")) || arrived<0L || elapsed<arrived
                        || elapsed-arrived>3000L) return true; // Never claim stale history while pending.
                if (run.equals(p.getString("same_signed_run_selection_claim",null))) return true;
                return !p.edit().putString("same_signed_run_selection_claim",run).commit();
            }
            // If the resumed read is also unavailable, the native original timeout ends
            // this run. A second broadcast is not scheduled and no fallback episode is guessed.
            return keepsDeniedWorkPending(c,run) && p.edit().putString(HISTORY,run).commit();
        }
    }

    static boolean distinctAuthorizedFence(Context c,Intent incoming) {
        final String raw=incoming.getStringExtra("state");
        final boolean eligible="controller_gap_eligible".equals(raw);
        final boolean quarantine="controller_gap_quarantine".equals(raw);
        final boolean resume="controller_gap_history_ready".equals(raw);
        if (!eligible && !quarantine && !resume) return false;
        synchronized (RunCoordinator.class) {
            final SharedPreferences p=RunCoordinator.prefs(c);
            final String run=incoming.getStringExtra("run_generation");
            final long deadline=p.getLong(DEADLINE,-1), now=System.currentTimeMillis(),
                       sample=incoming.getLongExtra("sample_wall_ms",-1L);
            final String prior=p.getString(STATE,"");
            if (run==null || !run.equals(p.getString(RUN,null))
                    || !RunCoordinator.isActive(c,run) || terminal(prior)
                    || deadline<=now || deadline!=incoming.getLongExtra("expires_at_ms",-2L)
                    || sample<=p.getLong(SAMPLE,-1L) || sample>now+1000 || now-sample>3000)
                return true;
            if (eligible) {
                // Optional early marker from exact prior Guard authentication. No work is granted.
                // Do not advance SAMPLE; ordinary LIVE broadcasts retain their own ordering.
                p.edit().putString(ELIGIBLE,run).commit();
                return true;
            }
            if (quarantine) {
                // Persist the exact day/run and remove work permission. Do not mark cancelled,
                // extend any deadline, clear a real stop, or create a timer.
                p.edit().putString(STATE,"pending").putLong(ARRIVAL,-1L)
                  .putString(QUARANTINE,run).putLong(SAMPLE,sample).commit();
                return true;
            }
            if (!run.equals(p.getString(QUARANTINE,null))
                    || run.equals(p.getString(RETRIED,null))) return true;
            // Reuse the original admitted work fence accepted by the existing same-signer receiver.
            final Intent ordinary=new Intent(incoming).putExtra("state","live");
            RunCoordinator.acceptStartupFence(c,ordinary);
            if (!"live".equals(p.getString(STATE,"")) || sample!=p.getLong(SAMPLE,-1L)) return true;
            if (!p.edit().putString(RETRIED,run).remove(QUARANTINE).commit()) return true;
            // Existing private, non-exported AlarmReceiver entry; no new alarm or watchdog.
            // Existing RunCoordinator guards exact pending work again before selection and launch.
            if (!run.equals(p.getString("same_signed_run_selection_claim",null))) {
                final Intent verify=new Intent(c,AlarmReceiver.class)
                    .setAction(WakeAndPlayActivity.ACTION_VERIFY)
                    .putExtra(RunCoordinator.EXTRA_RUN,run);
                try { c.sendBroadcast(verify); }
                catch (RuntimeException noRetry) { /* do not duplicate an uncertain dispatch */ }
            }
            return true;
        }
    }

    private static boolean terminal(String state) {
        return "cancelled".equals(state)||"completed".equals(state)||"expired".equals(state);
    }
}

