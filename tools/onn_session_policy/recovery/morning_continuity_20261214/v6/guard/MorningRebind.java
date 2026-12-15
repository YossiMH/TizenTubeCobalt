package dev.yossi.onnkeyguard;

import static dev.yossi.onnkeyguard.MorningSafetyPolicy.*;

/**
 * Quarantines a phone-only topology change without lifting the independent morning hold.
 * An upstream topology notification is not a parent key. It is also not authority to act.
 * Drive this from the existing ordered native event stream plus the independent Guard session
 * and real Android KeyEvent path. No local-file or network request can claim phone provenance.
 */
final class MorningRebind {
    enum Cause {
        PAIRED_DEVICE_REMOVED, PAIRED_DEVICE_ADDED, CONTROLLER_REPLACED,
        UNKNOWN_INPUT, NATIVE_PIPE_LOSS, OPERATOR_STOP, REAL_PAIRED_NAVIGATION
    }

    enum Result {
        NO_PENDING_REBIND,
        KEEP_LOCK_AND_WAIT,
        READ_HISTORY,
        OBSERVE_RUNNING,
        DISPATCH_EXACT_EPISODE_ONCE,
        DO_NOT_RESUME
    }

    private static final int MIN_QUIET_MS = 8000;
    private static final int MAX_NATIVE_SAMPLE_MS = 2000;
    private final MorningContinuity guard;

    private String epoch;
    private long gapStarted = -1;
    private long latestRebind = -1;
    private long originalDeadline;
    private long phoneSequence;
    private long lastNativeGeneration;
    private boolean terminal;
    private boolean latestCauseWasReplacement;

    MorningRebind(MorningContinuity guard) { this.guard = guard; }

    /**
     * The epoch and deadline come from the already-verified same signed Guard session.
     * Record the generation BEFORE relying on any later observation; no watchdog or read
     * changes the original deadline or stops a live physical-grab in this method.
     */
    synchronized Result changed(String signedEpoch, long signedDeadline, long wallNow, long elapsed,
            long androidPhoneSequence, long topologyGeneration, Cause cause) {
        return changed(signedEpoch,signedDeadline,wallNow,elapsed,androidPhoneSequence,
                       topologyGeneration,cause,elapsed);
    }

    synchronized long latestChangeElapsed() { return latestRebind; }

    synchronized Result changed(String signedEpoch,long signedDeadline,long wallNow,long elapsed,
            long androidPhoneSequence,long topologyGeneration,Cause cause,long firstAdmissionElapsed) {
        if (firstAdmissionElapsed<0 || firstAdmissionElapsed>elapsed) return Result.DO_NOT_RESUME;
        if (cause == null || elapsed < 0 || androidPhoneSequence < 0 || topologyGeneration < 0
                || signedEpoch == null || wallNow >= signedDeadline) {
            terminal = true;
            return Result.DO_NOT_RESUME;
        }
        if (terminal) return Result.DO_NOT_RESUME;
        if (epoch == null) {
            epoch = signedEpoch;
            originalDeadline = signedDeadline;
            gapStarted = cause==Cause.CONTROLLER_REPLACED ? firstAdmissionElapsed : elapsed;
            phoneSequence = androidPhoneSequence;
        } else if (!epoch.equals(signedEpoch) || originalDeadline != signedDeadline
                || phoneSequence != androidPhoneSequence || elapsed < latestRebind
                || (cause!=Cause.CONTROLLER_REPLACED && topologyGeneration < lastNativeGeneration)) {
            terminal = true;
            return Result.DO_NOT_RESUME;
        }
        if (cause == Cause.REAL_PAIRED_NAVIGATION || cause == Cause.OPERATOR_STOP
                || cause == Cause.UNKNOWN_INPUT || cause == Cause.NATIVE_PIPE_LOSS) {
            terminal = true;
            return Result.DO_NOT_RESUME;
        }
        if (cause==Cause.CONTROLLER_REPLACED) {
            // Termux replacement gets a new native generation domain. Guard still needs
            // continuous real input coverage back to its own earlier signed admission.
            gapStarted=Math.min(gapStarted,firstAdmissionElapsed);
        }
        // A lost reply may retransmit the exact notification. It cannot shorten settling
        // and must not push the existing quiet period forward indefinitely.
        boolean replacement=cause==Cause.CONTROLLER_REPLACED;
        if (topologyGeneration!=lastNativeGeneration || latestRebind<0
                || replacement!=latestCauseWasReplacement) latestRebind=elapsed;
        latestCauseWasReplacement=replacement;
        lastNativeGeneration = topologyGeneration;
        return Result.KEEP_LOCK_AND_WAIT;
    }

    synchronized Result evaluate(String sameGuardSignedEpoch, long sameGuardDeadline, long wallNow,
            long elapsedNow, long androidPhoneSequence, boolean orderedNativeDrainIsClear,
            long topologyGeneration, long healthyNativeSince, long nativeSample,
            boolean independentGuardContinuouslyCoveredKeys, boolean timedHoldStillEnforced,
            Media actualMedia, String actualVideo, long mediaSample, boolean operatorStopped) {
        if (terminal) return Result.DO_NOT_RESUME;
        if (epoch == null) return Result.NO_PENDING_REBIND;
        if (!epoch.equals(sameGuardSignedEpoch) || sameGuardDeadline != originalDeadline
                || wallNow >= originalDeadline || elapsedNow < latestRebind
                || androidPhoneSequence != phoneSequence || topologyGeneration < lastNativeGeneration
                || operatorStopped || !timedHoldStillEnforced) {
            terminal = true;
            return Result.DO_NOT_RESUME;
        }
        // Never interpret a generation advance as "just a phone". It must be delivered first
        // as a positively classified lifecycle event, with the independent hold still active.
        if (topologyGeneration != lastNativeGeneration || !orderedNativeDrainIsClear
                || !independentGuardContinuouslyCoveredKeys || healthyNativeSince < latestRebind
                || nativeSample < healthyNativeSince || nativeSample > elapsedNow
                || elapsedNow - nativeSample > MAX_NATIVE_SAMPLE_MS
                || nativeSample - healthyNativeSince < MIN_QUIET_MS) return Result.KEEP_LOCK_AND_WAIT;

        Continuation result = guard.recover(wallNow, elapsedNow, gapStarted, healthyNativeSince, nativeSample,
                mediaSample, actualMedia, actualVideo, operatorStopped);
        if (result == Continuation.READ_SCOPED_HISTORY) return Result.READ_HISTORY;
        if (result == Continuation.OBSERVE_EXISTING_EPISODE) return Result.OBSERVE_RUNNING;
        if (result == Continuation.START_ONCE) return Result.DISPATCH_EXACT_EPISODE_ONCE;
        return Result.KEEP_LOCK_AND_WAIT;
    }
}
