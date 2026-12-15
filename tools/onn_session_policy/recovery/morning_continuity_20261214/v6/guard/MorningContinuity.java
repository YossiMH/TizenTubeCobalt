package dev.yossi.onnkeyguard;

import java.time.LocalDate;
import java.time.ZoneId;
import java.time.Instant;
import static dev.yossi.onnkeyguard.MorningSafetyPolicy.*;

/**
 * Own this in the Android Guard, not in Termux. No polling, overlays, or process importance changes.
 * All writer calls are serialized on the Guard's existing event thread; the Store is private to it.
 * Approval, signed receiver verification, and Android launch remain at their existing boundaries.
 */
final class MorningContinuity {
    interface Store {
        Entry read(); // null means unreadable, not an empty or authorized record
        boolean compareAndCommit(Entry expected, Entry next);
    }

    static final class Entry {
        final long revision;
        final LocalDate phoneDay;
        final String epochId, incarnation, videoId;
        final long startedAt, launchBy;
        final boolean attempted, stopped;

        Entry(long revision, LocalDate phoneDay, String epochId, String incarnation, String videoId,
                long startedAt, long launchBy, boolean attempted, boolean stopped) {
            this.revision = revision; this.phoneDay = phoneDay; this.epochId = epochId;
            this.incarnation = incarnation; this.videoId = videoId; this.startedAt = startedAt;
            this.launchBy = launchBy; this.attempted = attempted; this.stopped = stopped;
        }

        static Entry empty() { return new Entry(1L, null, null, null, null, 0L, 0L, false, false); }

        Entry next(LocalDate phone, String epoch, String boot, String video, long since, long until,
                boolean launched, boolean stop) {
            if (revision < 1L || revision == Long.MAX_VALUE) return null;
            return new Entry(revision + 1, phone, epoch, boot, video, since, until, launched, stop);
        }

        Epoch toEpoch() {
            return epochId == null ? null : new Epoch(epochId, incarnation, videoId, startedAt, launchBy, true);
        }
    }

    private static final ZoneId LA = ZoneId.of("America/Los_Angeles");
    private final Store store;
    private final CalendarGate calendar;
    private final String boot;
    private long coverageStarted = -1L;
    private boolean pairedPathEnrolled;
    private boolean phoneCommitFailed;

    MorningContinuity(Store store, CalendarGate calendar, String processIncarnation) {
        if (store == null || calendar == null || processIncarnation == null
                || processIncarnation.isEmpty()) throw new IllegalArgumentException();
        this.store = store; this.calendar = calendar; this.boot = processIncarnation;
    }

    /** Call once after active Guard input-filter registration, not on every native sample. */
    synchronized void connected(long elapsed, boolean enrolled) {
        // Re-registering an existing monitor does not invent earlier coverage.
        coverageStarted = elapsed >= 0 ? elapsed : -1L;
        pairedPathEnrolled = enrolled && coverageStarted >= 0;
    }

    /** Also use on any invalidated input provenance, Guard disconnect, or key-filter failure. */
    synchronized void disconnected() {
        coverageStarted = -1L;
        pairedPathEnrolled = false;
    }

    private static boolean validId(String candidate) {
        return candidate != null && candidate.matches("[A-Za-z0-9_-]{11}");
    }

    private static boolean validRun(String candidate) {
        return candidate != null && candidate.matches("[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}");
    }

    private boolean set(Entry old, Entry next) {
        return next != null && store.compareAndCommit(old, next);
    }

    private LocalDate today(long wallMs) {
        return Instant.ofEpochMilli(wallMs).atZone(LA).toLocalDate();
    }

    /**
     * Hook only an accepted existing signature-admitted, non-diagnostic scheduled run.
     * No startup token or original deadline is extended here.
     */
    synchronized boolean acceptedScheduledRun(String run, long startWall, long deadlineWall,
            long wallNow, boolean signedAccepted, boolean diagnostic) {
        if (!signedAccepted || diagnostic || !validRun(run) || startWall <= 0 || wallNow < startWall
                || wallNow >= deadlineWall || deadlineWall - startWall > 300_000L) return false;
        Entry old = store.read();
        if (old == null || phoneCommitFailed || today(wallNow).equals(old.phoneDay)) return false;
        if (run.equals(old.epochId)) return boot.equals(old.incarnation) && old.launchBy == deadlineWall
                && old.startedAt == startWall && !old.stopped;
        // No replacement of a live epoch; no older/duplicate session after a real parent/stop marker.
        if (old.epochId != null && (wallNow < old.launchBy || startWall <= old.startedAt)) return false;
        return set(old, old.next(old.phoneDay, run, boot, null, startWall, deadlineWall, false, false));
    }

    /** Called from the existing signature-checked, epoch-bound allowed-video callback only. */
    synchronized boolean acceptedEpisode(String run, String video, long wallNow, boolean verified) {
        Entry old = store.read();
        if (!verified || old == null || !validId(video) || !live(old, run, wallNow)) return false;
        if (old.videoId != null) return old.videoId.equals(video);
        return set(old, old.next(old.phoneDay, old.epochId, old.incarnation, video,
                old.startedAt, old.launchBy, false, old.stopped));
    }

    private boolean live(Entry old, String run, long wallNow) {
        return run != null && run.equals(old.epochId) && boot.equals(old.incarnation)
                && wallNow >= old.startedAt && wallNow < old.launchBy
                && !old.stopped && !phoneCommitFailed && !today(wallNow).equals(old.phoneDay);
    }

    /** Only the existing actual InputDevice classifier may supply origin. No Cast, JSON, or ADB label. */
    synchronized boolean observedPairedNavigation(long wallNow, long uptimeNow,
            RemoteIdentity.Origin origin, int action, int keyCode, int repeatCount, long eventUptime) {
        if (!pairedPathEnrolled || repeatCount != 0) return false;
        LocalDate day = remoteOverrideDay(wallNow, calendar, origin, action, keyCode, eventUptime, uptimeNow);
        if (day == null) return false;
        Entry old = store.read();
        if (old != null && day.equals(old.phoneDay)) return true;
        // Commit before release. Failure also fences playback for the rest of this Guard incarnation.
        boolean saved = old != null && set(old, old.next(day, old.epochId, old.incarnation,
                old.videoId, old.startedAt, old.launchBy, old.attempted, old.stopped));
        if (!saved) phoneCommitFailed = true;
        return saved;
    }

    /** Only use for a stop owned by this exact run; never clear/change old stop to run a test. */
    synchronized boolean stop(String run) {
        Entry old = store.read();
        return old != null && run != null && run.equals(old.epochId)
                && (old.stopped || set(old, old.next(old.phoneDay, old.epochId, old.incarnation,
                    old.videoId, old.startedAt, old.launchBy, old.attempted, true)));
    }

    synchronized Gate decide(long wallNow, Route route, boolean verifiedHelper,
            boolean stillSignedActiveEpisode, String activeRun, String video) {
        Entry old = store.read();
        // Signed active episode authority must be freshly established by the existing Guard.
        boolean exact = old != null && !old.stopped && !phoneCommitFailed
                && boot.equals(old.incarnation) && stillSignedActiveEpisode && old.epochId != null
                && old.epochId.equals(activeRun) && today(wallNow).equals(today(old.startedAt));
        return check(wallNow, calendar, old == null ? null : old.phoneDay, route, verifiedHelper,
                old == null ? null : old.videoId, exact, video);
    }

    /**
     * The ordinary first launch and recovered first launch use the same durable slot.
     * A consumed slot is never cleared on ambiguous activity dispatch or process death.
     * Caller must dispatch inside the same serialized Guard operation, not send a generic
     * launch token to another process.
     */
    synchronized boolean reserveFirstLaunch(String run, String video, long revision, long wallNow) {
        Entry old = store.read();
        return old != null && old.revision == revision && live(old, run, wallNow)
                && old.videoId != null && old.videoId.equals(video) && !old.attempted
                && set(old, old.next(old.phoneDay, old.epochId, old.incarnation, old.videoId,
                    old.startedAt, old.launchBy, true, old.stopped));
    }

    synchronized boolean reserveAlreadyVerifiedEpisode(String run, String video, long wallNow) {
        Entry old = store.read();
        return old != null && reserveFirstLaunch(run,video,old.revision,wallNow);
    }

    synchronized Continuation recover(long wallNow, long elapsedNow, long controllerLostAt,
            long observerQuietSince, long observerAt, long playerSampleAt, Media media,
            String actualVideo, boolean supervisorOperatorStop) {
        if (supervisorOperatorStop) return Continuation.HOLD;
        Entry old = store.read();
        if (old == null || old.epochId == null || !live(old, old.epochId, wallNow)) return Continuation.HOLD;
        ProcessProof opts = new ProcessProof(coverageStarted, pairedPathEnrolled);
        Epoch epoch = old.toEpoch();
        Proof proof = new Proof(old.epochId, boot, actualVideo, old.revision, controllerLostAt,
                opts.started, opts.enrolled ? elapsedNow : -1L, observerQuietSince, observerAt, playerSampleAt,
                today(wallNow).equals(old.phoneDay) || phoneCommitFailed, old.stopped, opts.enrolled, media);
        return continuation(epoch, wallNow, elapsedNow, proof,
                (expected, revision) -> reserveFirstLaunch(expected.id, expected.selectedVideo, revision, wallNow));
    }

    synchronized Entry currentPrivateEntry() { return store.read(); }

    synchronized boolean hasSameDayPairedOverride(long policyWallMs) {
        Entry old=store.read();
        return old!=null && old.phoneDay!=null && today(policyWallMs).equals(old.phoneDay);
    }

    synchronized long continuousAndroidCoverageStart() {
        return pairedPathEnrolled ? coverageStarted : -1L;
    }

    private static final class ProcessProof {
        final long started;
        final boolean enrolled;
        ProcessProof(long started, boolean enrolled) { this.started = started; this.enrolled = enrolled; }
    }
}
