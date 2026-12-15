package dev.yossi.onnkeyguard;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.concurrent.atomic.AtomicReference;
import static dev.yossi.onnkeyguard.MorningSafetyPolicy.*;
import static dev.yossi.onnkeyguard.MorningRebind.*;

public final class MorningRebindTest {
    private static final String RUN = "1a0b9be8-665f-4788-bf86-93b519647320";
    private static final String VIDEO = "SesameID001";
    private static final long DAY = LocalDateTime.of(2026,12,15,7,0)
        .atZone(ZoneId.of("America/Los_Angeles")).toInstant().toEpochMilli();
    private static final long DEADLINE = DAY + 300_000L;
    private static final long REMOVED = 7360;
    private static final long ADDED = 9190;
    private static final long SETTLED = 9800;
    private static final long FRESH = 18400;
    private static int assertions;

    private static MorningContinuity guard(boolean pairedWitness, boolean picked) {
        final AtomicReference<MorningContinuity.Entry> state =
            new AtomicReference<>(MorningContinuity.Entry.empty());
        MorningContinuity g = new MorningContinuity(new MorningContinuity.Store() {
            public MorningContinuity.Entry read() { return state.get(); }
            public boolean compareAndCommit(MorningContinuity.Entry a, MorningContinuity.Entry b) {
                return state.compareAndSet(a,b);
            }
        }, d -> true, "guard-before-awake");
        g.connected(200, pairedWitness);
        eq(true, g.acceptedScheduledRun(RUN,DAY,DEADLINE,DAY+3000,true,false));
        if (picked) eq(true,g.acceptedEpisode(RUN,VIDEO,DAY+3300,true));
        return g;
    }

    private static void eq(Object expected, Object got) {
        assertions++;
        if (!expected.equals(got)) throw new AssertionError("expected " + expected + ", got " + got);
    }

    private static MorningRebind coldRebind(MorningContinuity guard) {
        MorningRebind r = new MorningRebind(guard);
        eq(Result.KEEP_LOCK_AND_WAIT, r.changed(RUN,DEADLINE,DAY+REMOVED,REMOVED,4,61,
                                               Cause.PAIRED_DEVICE_REMOVED));
        eq(Result.KEEP_LOCK_AND_WAIT, r.changed(RUN,DEADLINE,DAY+ADDED,ADDED,4,62,
                                               Cause.PAIRED_DEVICE_ADDED));
        return r;
    }

    private static Result check(MorningRebind r, long phone, long generation, boolean drain,
            boolean independent, boolean ownHold, String run, long elapsed, long quietStart,
            long sample, Media media, String video, boolean stopped) {
        return r.evaluate(run,DEADLINE,DAY+elapsed,elapsed,phone,drain,generation,quietStart,sample,
                          independent,ownHold,media,video,elapsed-100,stopped);
    }

    public static void main(String[] args) {
        MorningContinuity live = guard(true,true);
        MorningRebind r = coldRebind(live);
        eq(Gate.HOLD_OTHER_MEDIA,live.decide(DAY+ADDED,Route.OTHER_APP_LAUNCH,false,false,null,null));
        eq(Result.KEEP_LOCK_AND_WAIT,check(r,4,62,false,true,true,RUN,FRESH,SETTLED,FRESH-100,
                                          Media.NO_PLAYBACK_CONFIRMED,null,false));
        eq(Result.KEEP_LOCK_AND_WAIT,check(r,4,63,true,true,true,RUN,FRESH,SETTLED,FRESH-100,
                                          Media.NO_PLAYBACK_CONFIRMED,null,false));
        eq(Result.KEEP_LOCK_AND_WAIT,check(r,4,62,true,false,true,RUN,FRESH,SETTLED,FRESH-100,
                                          Media.NO_PLAYBACK_CONFIRMED,null,false));
        eq(Result.KEEP_LOCK_AND_WAIT,check(r,4,62,true,true,true,RUN,FRESH,REMOVED,FRESH-100,
                                          Media.NO_PLAYBACK_CONFIRMED,null,false));
        eq(Result.KEEP_LOCK_AND_WAIT,check(r,4,62,true,true,true,RUN,FRESH,SETTLED,FRESH-2001,
                                          Media.NO_PLAYBACK_CONFIRMED,null,false));
        eq(Result.KEEP_LOCK_AND_WAIT,check(r,4,62,true,true,true,RUN,FRESH,SETTLED,FRESH-100,
                                          Media.UNCONFIRMED,null,false));
        eq(Result.OBSERVE_RUNNING,check(r,4,62,true,true,true,RUN,FRESH,SETTLED,FRESH-100,
                                       Media.EXACT_ADVANCING,VIDEO,false));
        eq(Result.DISPATCH_EXACT_EPISODE_ONCE,check(r,4,62,true,true,true,RUN,FRESH,SETTLED,FRESH-100,
                                                   Media.NO_PLAYBACK_CONFIRMED,null,false));
        eq(Result.KEEP_LOCK_AND_WAIT,check(r,4,62,true,true,true,RUN,FRESH+100,SETTLED,FRESH,
                                          Media.NO_PLAYBACK_CONFIRMED,null,false));
        refute(r,live);

        MorningRebind noCandidate = coldRebind(guard(true,false));
        eq(Result.READ_HISTORY,check(noCandidate,4,62,true,true,true,RUN,FRESH,SETTLED,FRESH-100,
                                     Media.NO_PLAYBACK_CONFIRMED,null,false));
        MorningRebind actualPhone = coldRebind(guard(true,true));
        eq(Result.DO_NOT_RESUME,check(actualPhone,5,62,true,true,true,RUN,FRESH,SETTLED,FRESH-100,
                                        Media.NO_PLAYBACK_CONFIRMED,null,false));
        eq(Result.DO_NOT_RESUME,check(actualPhone,4,62,true,true,true,RUN,FRESH+100,SETTLED,FRESH,
                                        Media.NO_PLAYBACK_CONFIRMED,null,false));
        MorningRebind wrong = coldRebind(guard(true,true));
        eq(Result.DO_NOT_RESUME,check(wrong,4,62,true,true,true,RUN + "new",FRESH,SETTLED,FRESH-100,
                                      Media.NO_PLAYBACK_CONFIRMED,null,false));
        MorningRebind unlock = coldRebind(guard(true,true));
        eq(Result.DO_NOT_RESUME,check(unlock,4,62,true,true,false,RUN,FRESH,SETTLED,FRESH-100,
                                       Media.NO_PLAYBACK_CONFIRMED,null,false));
        MorningRebind noService = coldRebind(guard(false,true));
        eq(Result.KEEP_LOCK_AND_WAIT,check(noService,4,62,true,true,true,RUN,FRESH,SETTLED,FRESH-100,
                                          Media.NO_PLAYBACK_CONFIRMED,null,false));
        MorningRebind timedOut = coldRebind(guard(true,true));
        eq(Result.DO_NOT_RESUME,check(timedOut,4,62,true,true,true,RUN,300_000,SETTLED,299_900,
                                      Media.NO_PLAYBACK_CONFIRMED,null,false));
        MorningContinuity good = guard(true,true);
        MorningRebind childRestart = new MorningRebind(good);
        eq(Result.KEEP_LOCK_AND_WAIT,childRestart.changed(RUN,DEADLINE,DAY+5000,5000,4,1,
                                                         Cause.CONTROLLER_REPLACED));
        eq(Result.OBSERVE_RUNNING,check(childRestart,4,1,true,true,true,RUN,FRESH,SETTLED,FRESH-100,
                                       Media.EXACT_ADVANCING,VIDEO,false));
        System.out.println("Morning same-epoch rebind assertions passed: " + assertions);
    }

    private static void refute(MorningRebind r, MorningContinuity live) {
        eq(Result.DO_NOT_RESUME,r.changed(RUN,DEADLINE,DAY+FRESH,FRESH,4,63,Cause.UNKNOWN_INPUT));
        eq(Gate.HOLD_OTHER_MEDIA,live.decide(DAY+FRESH,Route.CAST,false,false,null,null));
        eq(Gate.ORDINARY_RULES,live.decide(DAY+150*60_000L,Route.OTHER_APP_LAUNCH,false,false,null,null));
    }
}
