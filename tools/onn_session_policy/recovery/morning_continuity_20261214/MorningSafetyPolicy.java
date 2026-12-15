package dev.yossi.onnkeyguard;

import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;

/** Source-only Guard policy. Inputs must be read from the owning Android service. */
public final class MorningSafetyPolicy {
    private static final ZoneId ZONE = ZoneId.of("America/Los_Angeles");
    private static final LocalTime START = LocalTime.of(7, 0);
    private static final LocalTime END = LocalTime.of(9, 30);
    private static final long FRESH_KEY_MS = 1500;
    private static final long STARTUP_MAX_MS = 300_000;
    private static final long FRESH_OBSERVER_MS = 4_000;
    private static final long QUIET_PROOF_MS = 8_000;
    private static final long FRESH_MEDIA_MS = 3_000;

    private MorningSafetyPolicy() {}

    public interface CalendarGate {
        /** The existing authorized household calendar, not episode/observer status. */
        boolean protectedMorning(LocalDate date);
    }

    public enum Route {
        VOLUME, SIGNED_HELPER, OTHER_APP_LAUNCH, SYSTEM_BACK, TILE, SEARCH,
        SHUFFLE, PLAY_MIX, CAST, PLAYER
    }
    public enum Gate { ORDINARY_RULES, VOLUME_ONLY, HELPER_ONLY, EXACT_EPISODE_ONLY, HOLD_OTHER_MEDIA }

    private static boolean onWindow(ZonedDateTime now, CalendarGate calendar) {
        LocalTime clock = now.toLocalTime();
        return calendar.protectedMorning(now.toLocalDate()) && !clock.isBefore(START) && clock.isBefore(END);
    }

    public static Gate check(long wallMs, CalendarGate calendar, LocalDate authorizedRemoteDay,
                             Route route, boolean verifiedHelper, String canonicalEpisode,
                             boolean currentSignedEpisodeAuthority, String requestedVideoId) {
        ZonedDateTime now = Instant.ofEpochMilli(wallMs).atZone(ZONE);
        if (!onWindow(now, calendar) || now.toLocalDate().equals(authorizedRemoteDay)) {
            // Never change the ordinary account allowlist or authorize Cast.
            return Gate.ORDINARY_RULES;
        }
        if (route == Route.VOLUME) return Gate.VOLUME_ONLY;
        if (route == Route.SIGNED_HELPER && verifiedHelper) return Gate.HELPER_ONLY;
        if (route == Route.PLAYER && currentSignedEpisodeAuthority && videoId(canonicalEpisode)
                && canonicalEpisode.equals(requestedVideoId)) return Gate.EXACT_EPISODE_ONLY;
        return Gate.HOLD_OTHER_MEDIA;
    }

    /**
     * Call only from the Guard's real Android onKeyEvent/InputDevice path.
     * Never construct the observed origin from a Cast, intent, key label or client claim.
     * Persist this day in the same private veto state before honoring the override.
     */
    public static LocalDate remoteOverrideDay(long wallMs, CalendarGate calendar,
                                             RemoteIdentity.Origin androidOrigin, int action,
                                             int keyCode, long originalEventElapsedMs, long elapsedNowMs) {
        ZonedDateTime now = Instant.ofEpochMilli(wallMs).atZone(ZONE);
        if (!onWindow(now, calendar) || androidOrigin != RemoteIdentity.Origin.SOFTWARE_REMOTE
                || action != 0 || originalEventElapsedMs < 0 || originalEventElapsedMs > elapsedNowMs
                || elapsedNowMs - originalEventElapsedMs > FRESH_KEY_MS || !navigationKey(keyCode)) return null;
        return now.toLocalDate();
    }

    private static boolean navigationKey(int key) {
        // Actual deliberate remote navigation/power keys, not volume, mute or arbitrary codes.
        return key == 3 || key == 4 || (key >= 19 && key <= 23) || key == 26
                || key == 66 || key == 82 || key == 178;
    }

    private static boolean videoId(String id) { return id != null && id.matches("[A-Za-z0-9_-]{11}"); }

    /** Read the exact immutable admitted record from the Guard, not a client URL or log. */
    public static final class Epoch {
        public final String id, guardIncarnation, selectedVideo;
        public final long startedWallMs, deadlineWallMs;
        public final boolean signedScheduled;

        public Epoch(String id, String guardIncarnation, String selectedVideo, long startedWallMs,
                     long deadlineWallMs, boolean signedScheduled) {
            this.id = id; this.guardIncarnation = guardIncarnation; this.selectedVideo = selectedVideo;
            this.startedWallMs = startedWallMs; this.deadlineWallMs = deadlineWallMs;
            this.signedScheduled = signedScheduled;
        }
        boolean valid(long wallNow) {
            return signedScheduled && id != null && !id.isEmpty()
                    && guardIncarnation != null && !guardIncarnation.isEmpty()
                    && startedWallMs > 0 && startedWallMs <= wallNow && wallNow < deadlineWallMs
                    && deadlineWallMs - startedWallMs <= STARTUP_MAX_MS
                    && (selectedVideo == null || videoId(selectedVideo));
        }
    }

    public enum Media { NO_PLAYBACK_CONFIRMED, EXACT_ADVANCING, PAUSED_OR_OTHER, UNCONFIRMED }

    public static final class Proof {
        public final String admittedEpochId, sameGuardIncarnation, actualVideoId;
        public final long revision, controllerLostAt, guardCoveredFrom, guardCoveredThrough,
                nativeQuietSince, nativeSampleAt, mediaAt;
        public final boolean parentVeto, operatorStop, guardCanAttestEveryPairedRemoteAction;
        public final Media media;
        public Proof(String admittedEpochId, String sameGuardIncarnation, String actualVideoId,
                     long revision, long controllerLostAt, long guardCoveredFrom, long guardCoveredThrough,
                     long nativeQuietSince, long nativeSampleAt, long mediaAt, boolean parentVeto,
                     boolean operatorStop, boolean guardCanAttestEveryPairedRemoteAction, Media media) {
            this.admittedEpochId = admittedEpochId; this.sameGuardIncarnation = sameGuardIncarnation;
            this.actualVideoId = actualVideoId; this.revision = revision; this.controllerLostAt = controllerLostAt;
            this.guardCoveredFrom = guardCoveredFrom; this.guardCoveredThrough = guardCoveredThrough;
            this.nativeQuietSince = nativeQuietSince; this.nativeSampleAt = nativeSampleAt; this.mediaAt = mediaAt;
            this.parentVeto = parentVeto; this.operatorStop = operatorStop;
            this.guardCanAttestEveryPairedRemoteAction = guardCanAttestEveryPairedRemoteAction;
            this.media = media;
        }
    }

    public enum Continuation { HOLD, OBSERVE_EXISTING_EPISODE, READ_SCOPED_HISTORY, START_ONCE }
    public interface ClaimLedger {
        /**
         * Atomic operation in the owning Guard: compare the exact current revision/signed epoch/window
         * and durable veto, then persist the first launch attempt before allowing Android activity launch.
         * Ordinary first launch and continuation must consume the same per-epoch slot.
         * An unavailable ledger, uncertain outcome or a previous attempt must return false.
         */
        boolean reserveIfUnchanged(Epoch epoch, long proofRevision);
    }

    public static Continuation continuation(Epoch epoch, long wallNow, long elapsedNow, Proof p, ClaimLedger ledger) {
        if (epoch == null || p == null || !epoch.valid(wallNow)
                || !epoch.id.equals(p.admittedEpochId) || !epoch.guardIncarnation.equals(p.sameGuardIncarnation)
                || p.parentVeto || p.operatorStop || !p.guardCanAttestEveryPairedRemoteAction
                || p.controllerLostAt < 0 || p.guardCoveredFrom < 0 || p.guardCoveredFrom > p.controllerLostAt
                || p.controllerLostAt > p.guardCoveredThrough || p.revision <= 0
                || p.nativeQuietSince < p.controllerLostAt || p.nativeQuietSince > p.nativeSampleAt
                || p.nativeSampleAt - p.nativeQuietSince < QUIET_PROOF_MS
                || !fresh(elapsedNow, p.guardCoveredThrough, FRESH_OBSERVER_MS)
                || !fresh(elapsedNow, p.nativeSampleAt, FRESH_OBSERVER_MS)
                || !fresh(elapsedNow, p.mediaAt, FRESH_MEDIA_MS)) return Continuation.HOLD;

        if (p.media == Media.EXACT_ADVANCING) {
            return videoId(epoch.selectedVideo) && epoch.selectedVideo.equals(p.actualVideoId)
                    ? Continuation.OBSERVE_EXISTING_EPISODE : Continuation.HOLD;
        }
        if (p.media != Media.NO_PLAYBACK_CONFIRMED || p.actualVideoId != null) return Continuation.HOLD;
        if (epoch.selectedVideo == null) return Continuation.READ_SCOPED_HISTORY;
        return ledger != null && ledger.reserveIfUnchanged(epoch, p.revision)
                ? Continuation.START_ONCE : Continuation.HOLD;
    }

    private static boolean fresh(long now, long sample, long limit) {
        return sample >= 0 && sample <= now && now - sample <= limit;
    }
}
