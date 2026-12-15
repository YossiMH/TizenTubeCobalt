package dev.yossi.onnkeyguard;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.concurrent.atomic.AtomicReference;
import static dev.yossi.onnkeyguard.MorningSafetyPolicy.*;

public final class MorningContinuityTest {
    private static final String RUN = "868518a0-7d15-4ec5-a493-10f2bc48152f";
    private static final String VIDEO = "SesameID001";
    private static final long START = wall(7, 0, 0);
    private static final long NOW = START + 30_000L;
    private static int assertions;
    private static long wall(int h, int m, int s) {
        return LocalDateTime.of(2026, 12, 15, h, m, s)
            .atZone(ZoneId.of("America/Los_Angeles")).toInstant().toEpochMilli();
    }
    private static class Store implements MorningContinuity.Store {
        final AtomicReference<MorningContinuity.Entry> record =
            new AtomicReference<>(MorningContinuity.Entry.empty());
        boolean broken;
        public MorningContinuity.Entry read() { return record.get(); }
        public boolean compareAndCommit(MorningContinuity.Entry a, MorningContinuity.Entry b) {
            return !broken && record.compareAndSet(a, b);
        }
    }
    private static void same(Object expected, Object got) {
        ++assertions;
        if (expected == null ? got != null : !expected.equals(got))
            throw new AssertionError("expected " + expected + "; got " + got);
    }
    private static MorningContinuity guard(Store store, String process, boolean pairedInputCoverage) {
        MorningContinuity g = new MorningContinuity(store, day -> true, process);
        if (pairedInputCoverage) g.connected(100, true);
        return g;
    }
    private static void admit(MorningContinuity g) {
        same(true, g.acceptedScheduledRun(RUN, START, START + 300_000L, NOW, true, false));
    }
    private static Continuation decide(MorningContinuity g, Media media, String id) {
        return g.recover(NOW, 15_000, 5_000, 6_000, 14_500, 14_600, media, id, false);
    }
    private static Gate before(MorningContinuity g, Route route) {
        return g.decide(wall(9, 29, 59), route, false, false, null, null);
    }
    private static RemoteIdentity.Origin realInput(String name, int vendor, int product, String desc) {
        return RemoteIdentity.classify(24, name, vendor, product, desc);
    }
    private static final RemoteIdentity.Origin PHONE =
        realInput("virtual-remote", 0x18d1, 0x0100, RemoteIdentity.PHONE_DESCRIPTOR);
    private static final RemoteIdentity.Origin PHYSICAL =
        realInput("Onn-Remote Keyboard", 0x0957, 0x0031, RemoteIdentity.PHYSICAL_DESCRIPTOR);

    public static void main(String[] args) throws java.io.IOException {
        Store durable = new Store();
        MorningContinuity live = guard(durable, "guard-boot-a", true);
        same(0L, durable.read().startedAt);
        for (Route route : new Route[]{Route.OTHER_APP_LAUNCH, Route.SYSTEM_BACK, Route.TILE,
                Route.SEARCH, Route.SHUFFLE, Route.PLAY_MIX, Route.CAST, Route.PLAYER}) {
            same(Gate.HOLD_OTHER_MEDIA, before(live, route)); // no episode, before any synthetic wake
            same(Gate.ORDINARY_RULES, live.decide(wall(9,30,0), route, false, false, null, null));
        }
        same(Gate.VOLUME_ONLY, before(live, Route.VOLUME));
        same(Gate.HELPER_ONLY, live.decide(NOW,Route.SIGNED_HELPER,true,false,null,null));
        same(false, live.acceptedScheduledRun(RUN, START, START+300_000L,NOW,true,true));
        same(false, live.acceptedScheduledRun(RUN, START, START+300_001L,NOW,true,false));
        same(false, live.acceptedScheduledRun(RUN, START, START+300_000L,NOW,false,false));
        admit(live);
        same(Continuation.READ_SCOPED_HISTORY, decide(live,Media.NO_PLAYBACK_CONFIRMED,null));
        same(false, live.acceptedEpisode(RUN,VIDEO,NOW,false));
        same(true, live.acceptedEpisode(RUN,VIDEO,NOW,true));
        same(false, live.acceptedEpisode(RUN,"Different01",NOW,true));
        same(Gate.EXACT_EPISODE_ONLY, live.decide(NOW,Route.PLAYER,false,true,RUN,VIDEO));
        same(Gate.HOLD_OTHER_MEDIA, live.decide(NOW,Route.PLAYER,false,true,"other-run",VIDEO));
        same(Continuation.HOLD, live.recover(NOW,15_000,5_000,4_999,14_500,14_600,
                                             Media.NO_PLAYBACK_CONFIRMED,null,false));
        same(Continuation.HOLD, live.recover(NOW,15_000,5_000,6_000,14_500,14_600,
                                             Media.NO_PLAYBACK_CONFIRMED,null,true));
        same(Continuation.HOLD, decide(live,Media.PAUSED_OR_OTHER,VIDEO));
        same(Continuation.START_ONCE, decide(live,Media.NO_PLAYBACK_CONFIRMED,null));
        same(true, durable.read().attempted);
        same(Continuation.HOLD, decide(live,Media.NO_PLAYBACK_CONFIRMED,null));
        same(Continuation.OBSERVE_EXISTING_EPISODE, decide(live,Media.EXACT_ADVANCING,VIDEO));
        live.disconnected();
        same(Gate.HOLD_OTHER_MEDIA, before(live,Route.CAST));
        same(Continuation.HOLD, decide(live,Media.EXACT_ADVANCING,VIDEO));
        live.connected(6_000,true); // Coverage restarted after the original controller loss.
        same(Continuation.HOLD, decide(live,Media.EXACT_ADVANCING,VIDEO));
        MorningContinuity afterGuardDeath = guard(durable,"guard-boot-b",true);
        same(Gate.HOLD_OTHER_MEDIA,before(afterGuardDeath,Route.OTHER_APP_LAUNCH));
        same(Continuation.HOLD,decide(afterGuardDeath,Media.NO_PLAYBACK_CONFIRMED,null));
        same(false,afterGuardDeath.observedPairedNavigation(NOW,10_000,PHYSICAL,0,3,0,9_990));
        same(false,afterGuardDeath.observedPairedNavigation(NOW,10_000,PHONE,0,24,0,9_990));
        same(false,afterGuardDeath.observedPairedNavigation(NOW,10_000,PHONE,1,4,0,9_990));
        same(false,afterGuardDeath.observedPairedNavigation(NOW,10_000,PHONE,0,4,1,9_990));
        same(false,afterGuardDeath.observedPairedNavigation(NOW,10_000,
            realInput("virtual-remote",0x18d1,0x0100,"unknown-descriptor"),0,4,0,9_990));
        same(true,afterGuardDeath.observedPairedNavigation(NOW,10_000,PHONE,0,4,0,9_990));
        same(Gate.ORDINARY_RULES,before(afterGuardDeath,Route.OTHER_APP_LAUNCH));
        // Clearing the morning hold only returns to ordinary whitelist logic; no trusted Cast grant.
        same(Gate.ORDINARY_RULES,before(guard(durable,"guard-boot-c",false),Route.CAST));
        same(Continuation.HOLD,decide(afterGuardDeath,Media.EXACT_ADVANCING,VIDEO));
        Store missing = new Store();
        MorningContinuity broken = guard(missing,"guard-boot-d",true);
        admit(broken);
        same(true,broken.acceptedEpisode(RUN,VIDEO,NOW,true));
        missing.broken = true;
        same(false,broken.observedPairedNavigation(NOW,10_000,PHONE,0,4,0,9_990));
        same(Gate.HOLD_OTHER_MEDIA,before(broken,Route.OTHER_APP_LAUNCH));
        same(Continuation.HOLD,decide(broken,Media.NO_PLAYBACK_CONFIRMED,null));

        java.nio.file.Path sandbox = java.nio.file.Files.createTempDirectory("onn-guard-durable-ledger-");
        java.nio.file.Path marker = sandbox.resolve("morning-continuity-v1.state");
        try {
            MorningPrivateLedger disk = new MorningPrivateLedger(sandbox);
            MorningContinuity d = new MorningContinuity(disk,day -> true,"guard-durable");
            d.connected(100, true);
            admit(d);
            same(true,d.acceptedEpisode(RUN,VIDEO,NOW,true));
            same(Continuation.START_ONCE,decide(d,Media.NO_PLAYBACK_CONFIRMED,null));
            MorningPrivateLedger afterWorkerCrashed = new MorningPrivateLedger(sandbox);
            same(true,afterWorkerCrashed.read().attempted);
            MorningContinuity dAfter = new MorningContinuity(afterWorkerCrashed,day -> true,"guard-durable");
            dAfter.connected(100,true);
            same(Continuation.HOLD,decide(dAfter,Media.NO_PLAYBACK_CONFIRMED,null));
            same(Continuation.OBSERVE_EXISTING_EPISODE,decide(dAfter,Media.EXACT_ADVANCING,VIDEO));
            same(true,dAfter.observedPairedNavigation(NOW,10_000,PHONE,0,4,0,9_990));
            same(Gate.ORDINARY_RULES,before(new MorningContinuity(new MorningPrivateLedger(sandbox),
                day -> true,"guard-rebooted"),Route.OTHER_APP_LAUNCH));
            same(false,d.stop(RUN)); // Obsolete writer reads fresh bytes and cannot replace the phone choice.
            java.nio.file.Files.write(marker,new byte[]{1,2,3});
            MorningPrivateLedger brokenDisk = new MorningPrivateLedger(sandbox);
            same(null, brokenDisk.read());
            same(Gate.HOLD_OTHER_MEDIA,before(new MorningContinuity(brokenDisk,day -> true,"last"),
                Route.PLAYER));
            same(3L, java.nio.file.Files.size(marker));
        } finally {
            java.nio.file.Files.deleteIfExists(marker);
            java.nio.file.Files.delete(sandbox);
        }
        System.out.println("Morning Guard continuity assertions passed: " + assertions);
    }
}
