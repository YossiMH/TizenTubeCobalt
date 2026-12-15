package dev.yossi.onnkeyguard;

import android.accessibilityservice.AccessibilityService;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.net.Uri;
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
    private static volatile AccessibilityService owner;
    private static volatile MorningGuardSession regular, shadow;
    private static final Handler MAIN=new Handler(Looper.getMainLooper());
    private static volatile ScopedHelperPermit scopedHelper;
    private static volatile String authenticatedRun;
    private static String publishedEligibleRun, publishedPauseRun, publishedReadyRun;
    private static long publishedHelperDeadline, lastHelperSample, actualHelperDeadline;
    private static String actualHelperRun;

    static synchronized void noteLiveHelperFence(String run,long deadline) {
        if (run!=null && deadline>0L) {
            actualHelperRun=run; actualHelperDeadline=deadline;
            maybePublishRecoveryEligibility(run);
        }
    }

    /** Existing PolicyRuntime only, after a real successful already-allowed Android PIN entry. */
    static synchronized void noteSucceededStartupAuthentication(String run) {
        if (run!=null && run.equals(admitted)) {
            authenticatedRun=run;
            maybePublishRecoveryEligibility(run);
        }
    }
    private static void maybePublishRecoveryEligibility(String run) {
        if (run.equals(actualHelperRun) && !run.equals(publishedEligibleRun)
                && alreadyAuthenticatedPending(run)
                && sendExistingHelperFence(run,"controller_gap_eligible",actualHelperDeadline,lastHelperSample))
            publishedEligibleRun=run;
    }
    static boolean alreadyAuthenticatedPending(String run) {
        return run!=null && run.equals(authenticatedRun) && canRetainPendingEpoch(run);
    }
    private static boolean sendExistingHelperFence(String run,String state,long deadline,long at) {
        AccessibilityService a=owner;
        if (a==null || deadline<=System.currentTimeMillis()) return false;
        final long sampled=Math.max(Math.max(at+1L,lastHelperSample+1L),System.currentTimeMillis());
        final Intent note=new Intent("dev.yossi.morningsesame.STARTUP_FENCE")
            .setClassName("dev.yossi.morningsesame","dev.yossi.morningsesame.StartupFenceReceiver")
            .putExtra("run_generation",run).putExtra("state",state)
            .putExtra("expires_at_ms",deadline).putExtra("sample_wall_ms",sampled);
        try { a.sendBroadcast(note); lastHelperSample=sampled; return true; }
        catch (RuntimeException notDelivered) {return false;}
    }
    /** Only the exact original run plus unchanged native phone generation may pause a helper. */
    static synchronized boolean publishTransientHelperPause(String run,long expires,long priorSample) {
        if (!alreadyAuthenticatedPending(run) || !SchoolBannerRuntime.retainedSignedStartup()) return false;
        if (run.equals(publishedPauseRun)) return true;
        if (!sendExistingHelperFence(run,"controller_gap_quarantine",expires,priorSample)) return false;
        publishedHelperDeadline=expires;
        publishedPauseRun=run;
        return true;
    }
    private static final class ScopedHelperPermit {
        final String run; final long elapsedDeadline; final MorningGuardSession guard;
        ScopedHelperPermit(String run,long elapsedDeadline,MorningGuardSession guard) {
            this.run=run; this.elapsedDeadline=elapsedDeadline; this.guard=guard;
        }
    }
    private static void reportRealPhone(String run,boolean diagnostic) {
        scopedHelper=null; // The durable paired veto already took effect on this Android key.
        // Avoid lock reversal (School monitor -> Guard) from the input callback.
        MAIN.post(()->SchoolBannerRuntime.onRealMorningAndroidPhone(run,diagnostic));
    }
    private static boolean pairedProven;
    private static volatile String admitted;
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
                active, date->true, pairedProven, MorningInstalledBridge::reportRealPhone);
        else regular.onAndroidFilterAttached(active);
    }

    static synchronized void coverageLost(AccessibilityService maybeOwner) {
        if (owner!=maybeOwner) return;
        scopedHelper=null;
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

    /**
     * The existing native-health publisher still has actual input proof. It may briefly renew
     * an already-issued recovery work lease, not convert cancelled/phone work into ordinary LIVE.
     */
    static synchronized boolean retainScopedHelperAfterNativeReturn(String run) {
        if (run==null || !run.equals(publishedPauseRun) || !alreadyAuthenticatedPending(run)
                || !SchoolBannerRuntime.retainedSignedStartup()) return false;
        if (run.equals(publishedReadyRun) && permitsScopedHelper(run)
                && System.currentTimeMillis()-lastHelperSample>=700L)
            sendExistingHelperFence(run,"live",publishedHelperDeadline,lastHelperSample);
        return true;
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
                            pairedProven,MorningInstalledBridge::reportRealPhone,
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

    /**
     * Preserve only a Guard-owned pending STARTING epoch. This never substitutes for native
     * press ordering/physical grab and never carries forward after a real remote or stop.
     */
    static boolean canRetainPendingEpoch(String run) {
        if (owner==null || run==null) return false;
        final long now=System.currentTimeMillis();
        final MorningGuardSession rt=regular, diag=shadow;
        return (rt!=null && rt.canHoldPendingThroughNativeGap(run,now))
                    || (diag!=null && diag.canHoldPendingThroughNativeGap(run,now));
    }
    /** PolicyRuntime must also require actual native proof and the same original native phone generation. */
    static boolean permitsScopedHelper(String run) {
        final ScopedHelperPermit permit=scopedHelper;
        return owner!=null && run!=null && permit!=null && permit.run.equals(run)
                && SystemClock.elapsedRealtime()<permit.elapsedDeadline
                && permit.guard.canHoldPendingThroughNativeGap(run,System.currentTimeMillis());
    }

    /** Called from the existing DUMP-scoped override branch or verified Android key path. */
    static synchronized void stopAdmittedRun() {
        scopedHelper=null; authenticatedRun=null;
        publishedEligibleRun=null; publishedPauseRun=null; publishedReadyRun=null;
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


    /** This entry is reached only after existing ControllerProtocol authenticated the local request. */
    static synchronized JSONObject alreadyAuthenticatedNativeEvent(JSONObject event) {
        if (event == null) return null;
        String type=event.optString("type","");
        boolean pause="morning_rebind_suspend".equals(type);
        boolean decide="morning_rebind_consider".equals(type);
        boolean ready="morning_rebind_history_ready".equals(type);
        if (!pause && !decide && !ready) return null;
        JSONObject out=new JSONObject();
        try {
            out.put("schema",1); out.put("ok",false);
            final long wall=System.currentTimeMillis(), elapsed=SystemClock.elapsedRealtime();
            final MorningGuardSession c=activeClock(wall);
            final MorningGuardSession.Witness w=c==null?null:c.witnessForAuthenticatedController(wall);
            if (w==null || !w.holdActive || !w.independent || w.stopped
                    || !w.epoch.equals(event.optString("run_id",""))
                    || !w.incarnation.equals(event.optString("guard_incarnation",""))
                    || w.deadline!=event.optLong("original_deadline_wall_ms",-1)
                    || w.pairedInputSequence!=w.pairedAtAdmission) {
                out.put("result","guard_witness_not_current"); return out;
            }
            final long sequence=event.optLong("topology_generation",-1L);
            if (sequence<0 || sequence>0xffff_ffffL) {
                out.put("result","invalid_generation"); return out;
            }
            if (ready) {
                out.put("epoch",w.epoch);
                out.put("scope_cutoff_wall_ms",w.deadline);
                if (!permitsScopedHelper(w.epoch)) {out.put("result","no_fresh_scoped_history"); return out;}
                if (w.epoch.equals(publishedPauseRun) && !w.epoch.equals(publishedReadyRun)) {
                    if (!sendExistingHelperFence(w.epoch,"controller_gap_history_ready",publishedHelperDeadline,lastHelperSample)) {
                        out.put("result","history_handoff_unavailable"); return out;
                    }
                    publishedReadyRun=w.epoch;
                }
                out.put("ok",true);
                out.put("result","history_ready");
                return out;
            }
            final MorningRebind.Result result;
            if (pause) {
                scopedHelper=null;
                final MorningRebind.Cause reason;
                switch (event.optString("source_change","")) {
                case "phone_device_removed": reason=MorningRebind.Cause.PAIRED_DEVICE_REMOVED; break;
                case "phone_device_added": reason=MorningRebind.Cause.PAIRED_DEVICE_ADDED; break;
                case "owned_controller_replaced": reason=MorningRebind.Cause.CONTROLLER_REPLACED; break;
                default: out.put("result","not_a_phone_only_change"); return out;
                }
                result=c.onVerifiedNativeContinuityBreak(w.epoch,w.deadline,wall,elapsed,sequence,reason);
                if (result==MorningRebind.Result.KEEP_LOCK_AND_WAIT) {
                    if (w.epoch.equals(actualHelperRun) && !w.reserved)
                        publishTransientHelperPause(w.epoch,actualHelperDeadline,lastHelperSample);
                    out.put("native_quiet_anchor_elapsed_ms",c.nativeQuietAnchor());
                }
            } else {
                final MorningSafetyPolicy.Media observed;
                try { observed=MorningSafetyPolicy.Media.valueOf(event.optString("observed_media","")); }
                catch (IllegalArgumentException unknown) {out.put("result","unverified_media"); return out;}
                final String video=event.optString("actual_video","");
                final long observedAt=event.optLong("media_sample_android_elapsed_ms",-1L);
                final long nativeAt=event.optLong("native_sample_android_elapsed_ms",-1L);
                final long quietSince=event.optLong("native_settled_since_elapsed_ms",-1L);
                if (observedAt<0 || nativeAt<0 || quietSince<0
                        || event.optLong("paired_input_sequence",-1L)!=w.pairedInputSequence) {
                    out.put("result","stale_or_missing_native_proof"); return out;
                }
                result=c.considerObservedState(w.epoch,w.deadline,wall,elapsed,sequence,
                         event.optBoolean("ordered_native_drain_clear",false),quietSince,nativeAt,
                         observed,video.isEmpty()?null:video,observedAt,event.optBoolean("operator_stopped",true));
                if (result==MorningRebind.Result.READ_HISTORY) {
                    long limit=Math.min(12_000L,w.deadline-wall);
                    if (limit>0L) scopedHelper=new ScopedHelperPermit(w.epoch,elapsed+limit,c);
                }
                if (result==MorningRebind.Result.DISPATCH_EXACT_EPISODE_ONCE) {
                    // The same owning Guard operation reserved the exact persisted video.
                    // Never use a caller URL, and never retry an ambiguous Activity dispatch.
                    if (owner==null || w.selectedVideo==null) {
                        out.put("result","reserved_but_dispatch_unavailable"); return out;
                    }
                    Intent play = new Intent(Intent.ACTION_VIEW,
                                             Uri.parse("https://www.youtube.com/watch?v="+w.selectedVideo));
                    play.setClassName("io.gh.yossim.tizentube.cobalt","dev.cobalt.app.MainActivity");
                    play.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP
                                  |Intent.FLAG_ACTIVITY_SINGLE_TOP);
                    try { owner.startActivity(play); }
                    catch (RuntimeException unknownOutcome) {
                        out.put("result","reserved_dispatch_uncertain"); return out;
                    }
                }
            }
            out.put("ok",result!=MorningRebind.Result.DO_NOT_RESUME
                         && result!=MorningRebind.Result.NO_PENDING_REBIND);
            out.put("epoch",w.epoch);
            out.put("scope_cutoff_wall_ms",w.deadline);
            out.put("result",result.name().toLowerCase(java.util.Locale.ROOT));
        } catch (JSONException invalid) {
            // Absence is not authority; no credential/contents are logged.
        }
        return out;
    }

    /** Attach only to the existing authenticated controller status response. */
    static synchronized void appendAuthenticatedStatus(JSONObject original) {
        if (original==null) return;
        long now=System.currentTimeMillis();
        appendAuthenticatedPlayerClock(original,now);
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
    /** Read-only projection for the existing local authenticated controller/CDP route. */
    private static void appendAuthenticatedPlayerClock(JSONObject original,long wall) {
        if (regular==null || owner==null) return;
        try {
            final java.time.ZonedDateTime here=Instant.ofEpochMilli(wall).atZone(ZONE);
            final java.time.LocalDate day=here.toLocalDate();
            final long cutoff=day.atTime(9,30).atZone(ZONE).toInstant().toEpochMilli();
            final long start=day.atStartOfDay(ZONE).toInstant().toEpochMilli();
            final JSONObject o=new JSONObject();
            o.put("schema",1); o.put("enrolled",true);
            o.put("sampled_ms",wall);
            // Display only on the player's existing passive text, never an Android window.
            final MorningGuardSession diagnostic=shadow;
            o.put("maintenance_notice",diagnostic!=null && diagnostic.activeDiagnosticScope(wall));
            o.put("day",day.toString());
            o.put("window_open",wall>=start && wall<cutoff);
            if (wall>=start && wall<cutoff) {
                boolean override=regular.hasActualDayPairedOverride(wall);
                String signed=SchoolBannerRuntime.currentSignedMorningVideoForPlayer();
                o.put("video_id",signed==null?"":signed);
                o.put("paired_remote_override",override);
                // Day authority is persisted in Guard, not in the Termux process. Explicit
                // program authority is shorter, and never gives an ordinary allowlist exception.
                o.put("expires_ms",override?cutoff:Math.min(cutoff,wall+15_000L));
            }
            original.put("morning_player_clock",o);
        } catch (JSONException invalid) {
            // Existing clock policy and ordinary allowlist remain fail-closed on absent projection.
        }
    }

}
