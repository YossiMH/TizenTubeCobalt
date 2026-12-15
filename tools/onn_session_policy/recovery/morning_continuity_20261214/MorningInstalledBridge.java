package dev.yossi.onnkeyguard;

import android.accessibilityservice.AccessibilityService;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.SystemClock;
import android.view.InputDevice;
import java.util.UUID;
import android.view.KeyEvent;
import java.time.Instant;
import java.time.ZoneId;
import org.json.JSONObject;
import org.json.JSONException;

/** Physical-package bridge. Entry points are reached only from grafted existing Guard methods. */
final class MorningInstalledBridge {
    private static final String PROTOCOL="morning-guard-input-v1";
    private static final ZoneId ZONE=ZoneId.of("America/Los_Angeles");
    private static AccessibilityService owner;
    private static MorningGuardSession regular, shadow;
    private static boolean pairedProven;
    private static String admitted;
    private static boolean diagnosticRun;
    private static String proofNonce;
    private static long proofDeadline;
    private static boolean pairedKeySeen;

    private MorningInstalledBridge() {}

    static synchronized void attach(AccessibilityService active) {
        if (active == null || !active.getPackageName().equals("dev.yossi.onnkeyguard")) return;
        if (owner!=null && owner!=active) coverageLost(owner);
        owner=active;
        SharedPreferences p=active.getSharedPreferences("morning_guard_enrollment_v1",Context.MODE_PRIVATE);
        if (!p.getBoolean("clock_enrolled",false)) return;
        pairedProven=p.getBoolean("observed_paired_route",false)
                && PROTOCOL.equals(p.getString("paired_proof_protocol",""))
                && Build.FINGERPRINT.equals(p.getString("paired_proof_firmware",""));
        if (regular==null) regular=new MorningGuardSession(
                active, date->true, pairedProven, SchoolBannerRuntime::onRealMorningAndroidPhone);
        else regular.onAndroidFilterAttached(active);
    }

    static synchronized void coverageLost(AccessibilityService maybeOwner) {
        if (owner!=maybeOwner) return;
        if (regular!=null) regular.onAndroidFilterInterrupted();
        if (shadow!=null) shadow.onAndroidFilterInterrupted();
    }

    static synchronized void detached(AccessibilityService maybeOwner) {
        if (owner!=maybeOwner) return;
        coverageLost(maybeOwner);
        owner=null;
    }

    private static MorningGuardSession activeClock(long now) {
        if (regular!=null && regular.held(now)) return regular;
        if (shadow!=null && shadow.activeDiagnosticScope(now)) return shadow;
        return regular;
    }

    static synchronized boolean filter(KeyEvent actual) {
        capturePairedProof(actual);
        MorningGuardSession c=activeClock(System.currentTimeMillis());
        return c!=null && c.onKeyEvent(actual);
    }

    static synchronized boolean containWindow(String pkg) {
        MorningGuardSession c=activeClock(System.currentTimeMillis());
        if (pkg==null || pkg.isEmpty() || c==null || !c.held(System.currentTimeMillis())) return false;
        if ("com.android.systemui".equals(pkg) || "com.google.android.apps.tv.launcherx".equals(pkg)
                || "dev.yossi.onnkeyguard".equals(pkg) || "dev.yossi.morningsesame".equals(pkg)) return false;
        return !("io.gh.yossim.tizentube.cobalt".equals(pkg)
                && SchoolBannerRuntime.currentSignedCobaltWindowForMorning());
    }

    /** Reached after existing SchoolBannerRuntime accepted both the signed epoch and persistence. */
    static synchronized boolean acceptVerifiedAdmission(String run,long start,long deadline,boolean diagnostic,
            long testScheduled,long testCutoff) {
        if (regular==null) return true; // Existing behavior until explicitly enabled.
        if (owner==null) return false;
        if (run==null) return false;
        long now=System.currentTimeMillis();
        MorningGuardSession c=regular;
        if (diagnostic) {
            if (regular.held(now)) return false;
            if (shadow==null || !run.equals(admitted) || !shadow.activeDiagnosticScope(now)) {
                long anchor=Instant.ofEpochMilli(start).atZone(ZONE).toLocalDate().atTime(7,0)
                        .atZone(ZONE).toInstant().toEpochMilli();
                try {
                    shadow=MorningGuardSession.afterVerifiedDiagnosticAdmission(owner,date->true,
                            pairedProven,SchoolBannerRuntime::onRealMorningAndroidPhone,
                            testScheduled,testCutoff,anchor);
                } catch (IllegalArgumentException expiredOrUnowned) {return false;}
            }
            c=shadow;
        }
        boolean ok=c.admitAlreadyVerifiedMorning(run,start,deadline,now,diagnostic);
        if (ok) { admitted=run; diagnosticRun=diagnostic; }
        return ok;
    }

    /** Same signed call and exact candidate already accepted by SchoolBannerPolicy. */
    static synchronized boolean reserveVerifiedCandidate(String run,String video,long wallNow) {
        if (regular==null) return true;
        if (owner==null) return false;
        MorningGuardSession c=activeClock(wallNow);
        return c!=null && run!=null && run.equals(admitted)
                && c.selectedAlreadyVerifiedEpisode(run,video,wallNow)
                && c.authorizeOrdinarySignedDispatch(run,video,wallNow);
    }

    /** Called from the existing DUMP-scoped override branch or verified Android key path. */
    static synchronized void stopAdmittedRun() {
        MorningGuardSession c=diagnosticRun?shadow:regular;
        if (c!=null && admitted!=null) c.existingVerifiedStop(admitted);
        if (diagnosticRun) shadow=null;
        admitted=null;
    }


    private static void expireProof() {
        if (proofNonce!=null && SystemClock.elapsedRealtime()>=proofDeadline) {
            proofNonce=null; pairedKeySeen=false; proofDeadline=0;
        }
    }

    private static void capturePairedProof(KeyEvent exactAndroidEvent) {
        expireProof();
        if (owner==null || proofNonce==null || pairedKeySeen || exactAndroidEvent==null
                || exactAndroidEvent.getAction()!=KeyEvent.ACTION_DOWN
                || exactAndroidEvent.getRepeatCount()!=0) return;
        long delta=SystemClock.uptimeMillis()-exactAndroidEvent.getEventTime();
        int code=exactAndroidEvent.getKeyCode();
        if (delta<0 || delta>1500 || !(code==3 || code==4 || (code>=19 && code<=23))) return;
        InputDevice d=exactAndroidEvent.getDevice();
        if (d!=null && RemoteIdentity.classify(exactAndroidEvent.getDeviceId(),d.getName(),d.getVendorId(),
                d.getProductId(),d.getDescriptor())==RemoteIdentity.Origin.SOFTWARE_REMOTE) pairedKeySeen=true;
    }

    /** Inherit the already existing manifest DUMP guard. No new exported entry point. */
    static synchronized JSONObject alreadyDumpProtectedAdmin(Intent i) {
        if (i==null) return null;
        String command=i.getStringExtra("command");
        if (!"prepare_morning_input_proof".equals(command)
                && !"read_morning_input_proof".equals(command)
                && !"enroll_verified_morning_clock".equals(command)) return null;
        JSONObject o=new JSONObject();
        try {
            o.put("schema",1);
            expireProof();
            if (owner==null) {
                o.put("ok",false); o.put("reason","guard_accessibility_not_attached"); return o;
            }
            if ("prepare_morning_input_proof".equals(command)) {
                if (proofNonce!=null) {
                    o.put("ok",false); o.put("reason","proof_already_pending"); return o;
                }
                pairedKeySeen=false;
                proofDeadline=SystemClock.elapsedRealtime()+75_000L;
                proofNonce=UUID.randomUUID().toString();
            } else if ("enroll_verified_morning_clock".equals(command)) {
                if (proofNonce==null || !proofNonce.equals(i.getStringExtra("nonce")) || !pairedKeySeen
                        || admitted!=null || SchoolBannerRuntime.currentSignedCobaltWindowForMorning()) {
                    o.put("ok",false); o.put("reason","no_safe_current_paired_proof"); return o;
                }
                proofNonce=null; pairedKeySeen=false; proofDeadline=0;
                SharedPreferences p=owner.getSharedPreferences("morning_guard_enrollment_v1",Context.MODE_PRIVATE);
                boolean saved=p.edit().putBoolean("clock_enrolled",true).putBoolean("observed_paired_route",true)
                        .putString("paired_proof_protocol",PROTOCOL)
                        .putString("paired_proof_firmware",Build.FINGERPRINT).commit();
                if (saved) {
                    regular=null; shadow=null; attach(owner);
                }
                o.put("ok",saved); if (!saved) o.put("reason","cannot_persist_enrollment");
                return o;
            }
            o.put("ok",proofNonce!=null);
            if (proofNonce!=null) {
                o.put("nonce",proofNonce); o.put("paired_android_navigation_observed",pairedKeySeen);
                o.put("remaining_ms",Math.max(0L,proofDeadline-SystemClock.elapsedRealtime()));
            }
        } catch (JSONException ignored) {
            // Do not log userdata, secrets, or the enrollment nonce.
        }
        return o;
    }

    /** Attach only to the existing authenticated controller status response. */
    static synchronized void appendAuthenticatedStatus(JSONObject original) {
        if (original==null) return;
        long now=System.currentTimeMillis();
        MorningGuardSession c=activeClock(now);
        MorningGuardSession.Witness w=c==null?null:c.witnessForAuthenticatedController(now);
        if (w==null) return;
        try {
            JSONObject out=new JSONObject();
            out.put("schema",1);
            out.put("epoch",w.epoch);
            out.put("guard_incarnation",w.incarnation);
            out.put("started_wall_ms",w.started);
            out.put("original_deadline_wall_ms",w.deadline);
            out.put("sampled_android_elapsed_ms",w.sampled);
            out.put("guard_covered_from_elapsed_ms",w.coveredFrom);
            out.put("admission_android_elapsed_ms",w.admittedElapsed);
            out.put("paired_input_sequence",w.pairedInputSequence);
            out.put("paired_sequence_at_admission",w.pairedAtAdmission);
            out.put("revision",w.revision);
            out.put("morning_hold_active",w.holdActive);
            out.put("independent_input_coverage",w.independent);
            out.put("diagnostic",w.diagnostic);
            if (w.selectedVideo!=null) out.put("selected_video",w.selectedVideo);
            out.put("dispatch_reserved",w.reserved);
            out.put("stopped",w.stopped);
            original.put("morning_continuity",out);
        } catch (JSONException malformed) {
            // Absence is not authorization. The prior controller behavior stays in force.
        }
    }
}
