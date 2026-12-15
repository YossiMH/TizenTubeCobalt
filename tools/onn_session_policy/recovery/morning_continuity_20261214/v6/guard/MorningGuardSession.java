package dev.yossi.onnkeyguard;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.view.KeyEvent;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;
import static dev.yossi.onnkeyguard.MorningSafetyPolicy.*;

/**
 * Entry point for the existing Guard service and existing signed receiver. No broadcast, exported
 * Activity, extra foreground process or new network credential is introduced by this adapter.
 * The runtime owner must pass its verified daily calendar and canonical session, not Intent extras.
 */
final class MorningGuardSession {
    interface Events {
        /** On the Guard's event thread, persist the real phone action against the existing
         * canonical epoch and cancel only its scheduled/overlay work. Never grant Cast. */
        void onRealPairedControl(String exactAdmittedRun, boolean diagnostic);
    }

    private final MorningContinuity policy;
    private final MorningAndroidKeys keys;
    private MorningRebind rebind;
    private final Events events;
    private final boolean enrolledForThisGuardBuild;
    private final MorningAndroidKeys.Time time;
    private final DiagnosticClock diagnostic;
    private static final MorningAndroidKeys.Time REAL = new MorningAndroidKeys.Time() {
        public long wallMs() { return System.currentTimeMillis(); }
        public long elapsedRealtimeMs() { return android.os.SystemClock.elapsedRealtime(); }
        public long uptimeMs() { return android.os.SystemClock.uptimeMillis(); }
    };
    private boolean activeInputFilter;
    private String admittedRun;
    private long admittedRealStart, admittedRealDeadline, admittedPairedSequence, admittedAndroidElapsed;

    MorningGuardSession(AccessibilityService service, CalendarGate dailyConfiguredSchedule,
            boolean appOwnedPairingReceiptForThisBuild, Events events) {
        this(service,dailyConfiguredSchedule,appOwnedPairingReceiptForThisBuild,events,
                new MorningPrivateLedger(service.getNoBackupFilesDir().toPath()),REAL,null);
    }

    MorningGuardSession(AccessibilityService service, CalendarGate schedule, boolean enrolled,
            Events events, MorningContinuity.Store ledger, MorningAndroidKeys.Time real, DiagnosticClock shadow) {
        if (events == null) throw new IllegalArgumentException("Guard event sink required");
        if (shadow != null && !(ledger instanceof VolatileShadowLedger))
            throw new IllegalArgumentException("A diagnostic must not modify the normal private ledger");
        this.events = events;
        this.enrolledForThisGuardBuild = enrolled;
        this.diagnostic = shadow;
        this.time = shadow == null ? real : shadow;
        this.policy = new MorningContinuity(ledger,
                day -> (shadow == null || shadow.live(real.wallMs(),real.elapsedRealtimeMs()))
                        && schedule.protectedMorning(day),UUID.randomUUID().toString());
        this.keys = new MorningAndroidKeys(policy,time);
        this.rebind = new MorningRebind(policy);
        onAndroidFilterAttached(service);
    }

    /** Only the existing Guard admin grant PLUS the actual signed helper admission may construct a shadow. */
    static MorningGuardSession afterVerifiedDiagnosticAdmission(AccessibilityService service, CalendarGate schedule,
            boolean enrolled, Events events, long actualScheduled, long actualEnd, long syntheticBoundaryAnchor) {
        DiagnosticClock shadow = new DiagnosticClock(REAL,actualScheduled,actualEnd,syntheticBoundaryAnchor);
        return new MorningGuardSession(service,schedule,enrolled,events,new VolatileShadowLedger(),REAL,shadow);
    }

    static final class VolatileShadowLedger implements MorningContinuity.Store {
        private final AtomicReference<MorningContinuity.Entry> value =
                new AtomicReference<>(MorningContinuity.Entry.empty());
        public MorningContinuity.Entry read() { return value.get(); }
        public boolean compareAndCommit(MorningContinuity.Entry expected, MorningContinuity.Entry next) {
            return value.compareAndSet(expected,next);
        }
    }

    /** Virtual calendar clock, not a change to Android time. All real permission deadlines still bind. */
    static final class DiagnosticClock implements MorningAndroidKeys.Time {
        private final MorningAndroidKeys.Time real;
        private final long actualTrigger, actualEnd, anchor, startedMono, openingWall, openingMono;
        DiagnosticClock(MorningAndroidKeys.Time real, long actualTrigger, long actualEnd, long anchor) {
            this.real = real;
            this.openingWall = real.wallMs();
            this.openingMono = real.elapsedRealtimeMs();
            if (actualTrigger <= 0 || actualEnd <= actualTrigger
                    || actualEnd - actualTrigger > 180_000L
                    || anchor < 946684800000L || anchor > 4102444800000L
                    || Math.abs(openingWall - actualTrigger) > 5000L
                    || actualEnd <= openingWall || openingMono < 0)
                throw new IllegalArgumentException("Current one-shot signed Guard grant required");
            this.actualTrigger = actualTrigger; this.actualEnd = actualEnd; this.anchor = anchor;
            this.startedMono = Math.max(0L, openingMono-(openingWall-actualTrigger));
        }
        boolean live(long now, long elapsed) {
            return now >= openingWall && now < actualEnd && elapsed >= openingMono
                    && elapsed - startedMono < actualEnd - actualTrigger;
        }
        long policyWall(long realWall) { return anchor + (realWall - actualTrigger); }
        public long wallMs() { return policyWall(real.wallMs()); }
        public long elapsedRealtimeMs() { return real.elapsedRealtimeMs(); }
        public long uptimeMs() { return real.uptimeMs(); }
    }

    private long policyWall(long actualWall) {
        return diagnostic == null ? actualWall : diagnostic.policyWall(actualWall);
    }

    private boolean inScope(long actualWall) {
        return diagnostic == null || diagnostic.live(actualWall,diagnostic.elapsedRealtimeMs());
    }

    synchronized void onAndroidFilterAttached(AccessibilityService service) {
        AccessibilityServiceInfo info = service.getServiceInfo();
        activeInputFilter = info != null && (info.flags
                         & AccessibilityServiceInfo.FLAG_REQUEST_FILTER_KEY_EVENTS) != 0
                && (info.getCapabilities()
                         & AccessibilityServiceInfo.CAPABILITY_CAN_REQUEST_FILTER_KEY_EVENTS) != 0;
        if (activeInputFilter) keys.connected(enrolledForThisGuardBuild);
        else keys.coverageLost();
    }

    /** Call from the existing KeyGuardService interrupt/unbind path. */
    synchronized void onAndroidFilterInterrupted() {
        activeInputFilter = false;
        keys.coverageLost();
    }

    /** The existing accessibility callback supplies the exact, untouched Android object. */
    synchronized boolean onKeyEvent(KeyEvent e) {
        long nowInPolicy = time.wallMs();
        boolean before = heldAtPolicyTime(nowInPolicy);
        long sequence = keys.pairedSequence();
        boolean consumed = keys.onKeyEvent(e);
        if (before && keys.justReleasedMorningHold() && !heldAtPolicyTime(nowInPolicy) && keys.pairedSequence() > sequence) {
            // The private day override is committed before ordinary Android control is released.
            // A trusted Guard event is not emulated through the controller's /event endpoint.
            if (admittedRun != null) events.onRealPairedControl(admittedRun,diagnostic != null);
        }
        return consumed;
    }

    private boolean heldAtPolicyTime(long policyWallMs) {
        return policy.decide(policyWallMs,Route.OTHER_APP_LAUNCH,false,false,null,null) == Gate.HOLD_OTHER_MEDIA;
    }


    synchronized boolean held(long realWall) {return inScope(realWall) && heldAtPolicyTime(policyWall(realWall));}
    synchronized boolean activeDiagnosticScope(long realWall) { return diagnostic != null && inScope(realWall); }

    synchronized boolean hasActualDayPairedOverride(long realWall) {
        return diagnostic==null && policy.hasSameDayPairedOverride(realWall);
    }


    /** Call only after the existing morning receiver verifies signer, same pending run and deadline. */
    synchronized boolean admitAlreadyVerifiedMorning(String run, long startWall, long endWall, long wallNow,
            boolean isDiagnostic) {
        if (isDiagnostic != (diagnostic != null) || !inScope(wallNow)) return false;
        if (diagnostic != null && endWall > diagnostic.actualEnd) endWall = diagnostic.actualEnd;
        boolean accepted = policy.acceptedScheduledRun(run,policyWall(startWall),policyWall(endWall),
                                                       policyWall(wallNow),true,false);
        if (accepted && !run.equals(admittedRun)) {
            admittedPairedSequence = keys.pairedSequence();
            admittedAndroidElapsed = time.elapsedRealtimeMs();
            admittedRun = run;
            rebind = new MorningRebind(policy);
            admittedRealStart = startWall;
            admittedRealDeadline = endWall;
        }
        return accepted;
    }

    /** Same signature-owned selection path. Not reachable through Cast, Search or player URLs. */
    synchronized boolean selectedAlreadyVerifiedEpisode(String run, String video, long wallNow) {
        return inScope(wallNow) && policy.acceptedEpisode(run,video,policyWall(wallNow),true);
    }

    /** Called by the signed receiver immediately before dispatching the ordinary first activity. */
    synchronized boolean authorizeOrdinarySignedDispatch(String run, String video, long wallNow) {
        return inScope(wallNow) && policy.reserveAlreadyVerifiedEpisode(run,video,policyWall(wallNow));
    }

    /** Store a genuine canonical stop against this exact epoch. */
    synchronized boolean existingVerifiedStop(String run) { return policy.stop(run); }

    synchronized Gate route(long wallNow, Route requestedRoute, boolean existingVerifiedHelper,
            boolean existingSignedActiveEpisode, String exactCanonicalRun, String video) {
        if (!inScope(wallNow)) return Gate.ORDINARY_RULES;
        return policy.decide(policyWall(wallNow),requestedRoute,existingVerifiedHelper,
                             existingSignedActiveEpisode,exactCanonicalRun,video);
    }


    static final class Witness {
        final String epoch, incarnation, selectedVideo;
        final long started, deadline, sampled, coveredFrom, admittedElapsed, pairedInputSequence, pairedAtAdmission, revision;
        final boolean holdActive, independent, diagnostic, reserved, stopped;
        Witness(MorningContinuity.Entry record, String epoch, long started, long deadline,
                long sampled, long coveredFrom, long admittedElapsed, long pairedInputSequence, long pairedAtAdmission,
                boolean holdActive, boolean independent, boolean diagnostic) {
            this.epoch = epoch; this.started = started; this.deadline = deadline;
            this.incarnation = record.incarnation;
            this.selectedVideo = record.videoId;
            this.sampled = sampled; this.coveredFrom = coveredFrom; this.admittedElapsed = admittedElapsed;
            this.pairedInputSequence = pairedInputSequence; this.pairedAtAdmission = pairedAtAdmission;
            this.revision = record.revision;
            this.holdActive = holdActive; this.independent = independent;
            this.diagnostic = diagnostic; this.reserved = record.attempted; this.stopped = record.stopped;
        }
    }

    /**
     * Used only by the existing authenticated controller status path.
     * Both evidence stamps share Android elapsed realtime, even after sleep.
     */
    synchronized Witness witnessForAuthenticatedController(long actualWall) {
        MorningContinuity.Entry entry = policy.currentPrivateEntry();
        if (!inScope(actualWall) || entry == null || admittedRun == null
                || !admittedRun.equals(entry.epochId) || actualWall >= admittedRealDeadline)
            return null;
        long coveredFrom = policy.continuousAndroidCoverageStart();
        if (!activeInputFilter || !enrolledForThisGuardBuild || coveredFrom < 0) return null;
        return new Witness(entry,admittedRun,admittedRealStart,admittedRealDeadline,
                time.elapsedRealtimeMs(),coveredFrom,admittedAndroidElapsed,keys.pairedSequence(),admittedPairedSequence,held(actualWall),
                true,diagnostic!=null);
    }

    /**
     * Native controller transport authenticates the order and source classification. Guard
     * checks its own independently observed phone sequence and never promotes a generic event
     * to parent intent. It preserves the hold while the verified phone nodes settle.
     */
    synchronized MorningRebind.Result onVerifiedNativeContinuityBreak(String run, long originalDeadline,
            long wallNow,long elapsed, long nativeGeneration, MorningRebind.Cause reason) {
        if (!inScope(wallNow) || admittedRun == null || !admittedRun.equals(run)
                || keys.pairedSequence() != admittedPairedSequence) return MorningRebind.Result.DO_NOT_RESUME;
        if (diagnostic != null && originalDeadline > diagnostic.actualEnd)
            originalDeadline = diagnostic.actualEnd;
        return rebind.changed(run,policyWall(originalDeadline),policyWall(wallNow),elapsed,keys.pairedSequence(),
                              nativeGeneration,reason,admittedAndroidElapsed);
    }

    synchronized long nativeQuietAnchor() { return rebind.latestChangeElapsed(); }

    /** False is not converted into native proof: only the already admitted STARTING phase may be retained. */
    synchronized boolean canHoldPendingThroughNativeGap(String run,long now) {
        Witness own=witnessForAuthenticatedController(now);
        return own!=null && own.epoch.equals(run) && own.holdActive && own.independent && !own.stopped
                && own.coveredFrom<=own.admittedElapsed && own.pairedInputSequence==own.pairedAtAdmission;
    }

    synchronized MorningRebind.Result considerObservedState(String run, long originalDeadline, long wallNow,
            long elapsedNow, long nativeGeneration, boolean barrierClear, long quietSince,
            long nativeSample, Media media, String actualVideo, long mediaSample, boolean operatorStopped) {
        if (!inScope(wallNow)) return MorningRebind.Result.DO_NOT_RESUME;
        if (diagnostic != null && originalDeadline > diagnostic.actualEnd)
            originalDeadline = diagnostic.actualEnd;
        return rebind.evaluate(run,policyWall(originalDeadline),policyWall(wallNow),elapsedNow,keys.pairedSequence(),
                barrierClear,nativeGeneration,quietSince,nativeSample,
                activeInputFilter && enrolledForThisGuardBuild,held(wallNow),
                media,actualVideo,mediaSample,operatorStopped);
    }
}
