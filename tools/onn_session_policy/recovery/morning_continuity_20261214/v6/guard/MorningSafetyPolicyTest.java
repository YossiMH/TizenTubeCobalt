package dev.yossi.onnkeyguard;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import static dev.yossi.onnkeyguard.MorningSafetyPolicy.*;

public final class MorningSafetyPolicyTest {
    private static final ZoneId LA = ZoneId.of("America/Los_Angeles");
    private static final LocalDate DAY = LocalDate.of(2026, 12, 15);
    private static final CalendarGate ELIGIBLE = DAY::equals;
    private static final String VIDEO = "SesameID001";
    private static final String GUARD = "guard-incarnation-1";
    private static final String RUN = "signed-alarm-epoch";
    private static int assertions;

    private static void equal(Object want, Object got) {
        assertions++;
        if (want == null ? got != null : !want.equals(got)) throw new AssertionError("expected "+want+" got "+got);
    }
    private static long ms(int hour, int minute, int second) {
        return LocalDateTime.of(DAY, java.time.LocalTime.of(hour, minute, second)).atZone(LA).toInstant().toEpochMilli();
    }
    private static Gate gate(long t, Route route) {
        return check(t, ELIGIBLE, null, route, false, null, false, null);
    }

    private static void independentWindow() {
        long last = ms(9,29,59), cutoff=ms(9,30,0);
        Route[] others = {Route.OTHER_APP_LAUNCH,Route.SYSTEM_BACK,Route.TILE,Route.SEARCH,Route.SHUFFLE,Route.PLAY_MIX,Route.CAST,Route.PLAYER};
        for (Route route : others) {
            // No signed episode in either case. Display and Termux can be
            // up or down; neither is an input to the independent time guard.
            equal(Gate.HOLD_OTHER_MEDIA, gate(ms(7,0,0),route));
            equal(Gate.HOLD_OTHER_MEDIA, gate(last,route));
            equal(Gate.ORDINARY_RULES, gate(cutoff,route));
            equal(Gate.HOLD_OTHER_MEDIA, gate(ms(6,59,59),route));
            equal(Gate.HOLD_OTHER_MEDIA, gate(ms(0,0,0),route));
            equal(Gate.ORDINARY_RULES, gate(ms(0,0,0)-1,route));
            equal(Gate.ORDINARY_RULES,check(last,d->false,null,route,false,null,false,null));
            equal(Gate.ORDINARY_RULES,check(last,ELIGIBLE,DAY,route,false,null,false,null));
            equal(Gate.HOLD_OTHER_MEDIA,check(last,ELIGIBLE,DAY.minusDays(1),route,false,null,false,null));
        }
        equal(Gate.VOLUME_ONLY,gate(last,Route.VOLUME));
        equal(Gate.HOLD_OTHER_MEDIA,gate(last,Route.SIGNED_HELPER));
        equal(Gate.HELPER_ONLY,check(last,ELIGIBLE,null,Route.SIGNED_HELPER,true,null,false,null));
        equal(Gate.EXACT_EPISODE_ONLY,check(last,ELIGIBLE,null,Route.PLAYER,false,VIDEO,true,VIDEO));
        equal(Gate.HOLD_OTHER_MEDIA,check(last,ELIGIBLE,null,Route.PLAYER,false,VIDEO,false,VIDEO));
        equal(Gate.HOLD_OTHER_MEDIA,check(last,ELIGIBLE,null,Route.PLAYER,false,VIDEO,true,"OtherID0001"));
        equal(Gate.HOLD_OTHER_MEDIA,check(last,ELIGIBLE,null,Route.CAST,false,VIDEO,true,VIDEO));
    }

    private static void remoteProvenance() {
        long t=ms(8,40,0), elapsed=20_000;
        RemoteIdentity.Origin exact = RemoteIdentity.classify(7,"virtual-remote",0x18d1,0x0100,RemoteIdentity.PHONE_DESCRIPTOR);
        RemoteIdentity.Origin wrong = RemoteIdentity.classify(7,"virtual-remote",0x18d1,0x0100,"similar-but-not-enrolled");
        equal(RemoteIdentity.Origin.SOFTWARE_REMOTE,exact);
        equal(RemoteIdentity.Origin.UNKNOWN,wrong);
        equal(DAY,remoteOverrideDay(t,ELIGIBLE,exact,0,3,elapsed,elapsed));
        equal(DAY,remoteOverrideDay(t,ELIGIBLE,exact,0,4,elapsed,elapsed));
        equal(DAY,remoteOverrideDay(t,ELIGIBLE,exact,0,23,elapsed,elapsed));
        equal(null,remoteOverrideDay(t,ELIGIBLE,exact,1,3,elapsed,elapsed));
        equal(null,remoteOverrideDay(t,ELIGIBLE,exact,0,3,elapsed-1501,elapsed));
        equal(null,remoteOverrideDay(t,ELIGIBLE,exact,0,3,elapsed+1,elapsed));
        for (int k : new int[]{24,25,91,164,0}) equal(null,remoteOverrideDay(t,ELIGIBLE,exact,0,k,elapsed,elapsed));
        for (RemoteIdentity.Origin origin : new RemoteIdentity.Origin[]{wrong,RemoteIdentity.Origin.PHYSICAL_REMOTE,RemoteIdentity.Origin.ASSISTANT}) {
            equal(null,remoteOverrideDay(t,ELIGIBLE,origin,0,3,elapsed,elapsed));
        }
        equal(null,remoteOverrideDay(ms(9,30,0),ELIGIBLE,exact,0,3,elapsed,elapsed));

        PhysicalKeyGate physical = new PhysicalKeyGate();
        // Bind the exact existing balanced physical gate to the clock decision,
        // not to a running observer/controller. Real key delivery remains a TV check.
        equal(true,physical.onEvent(0,11,3,RemoteIdentity.Origin.PHYSICAL_REMOTE,PhysicalKeyGate.Protection.ENABLED));
        equal(false,physical.onEvent(0,11,24,RemoteIdentity.Origin.PHYSICAL_REMOTE,PhysicalKeyGate.Protection.ENABLED));
        equal(true,physical.onEvent(1,11,3,RemoteIdentity.Origin.PHYSICAL_REMOTE,PhysicalKeyGate.Protection.DISABLED));
        equal(false,physical.onEvent(0,11,3,RemoteIdentity.Origin.PHYSICAL_REMOTE,PhysicalKeyGate.Protection.DISABLED));
    }

    private static class Ledger implements ClaimLedger {
        long revision=10;
        boolean consumed;
        boolean available=true;
        public boolean reserveIfUnchanged(Epoch epoch,long expected) {
            if (!available || consumed || revision!=expected) return false;
            consumed=true;return true;
        }
    }
    private static Proof proof(String run,String guard,String video,long from,long nativeSample,boolean veto,
                               boolean stop,boolean witnessed,Media media) {
        return new Proof(run,guard,video,10,11_000,from,20_000,12_000,nativeSample,20_000,veto,stop,witnessed,media);
    }
    private static void restart() {
        long origin=ms(7,0,0);
        Epoch same=new Epoch(RUN,GUARD,VIDEO,origin,origin+300_000,true);
        Proof safe=proof(RUN,GUARD,null,10_000,20_000,false,false,true,Media.NO_PLAYBACK_CONFIRMED);
        for (Proof unsafe : new Proof[]{
                proof("some-other-run",GUARD,null,10_000,20_000,false,false,true,Media.NO_PLAYBACK_CONFIRMED),
                proof(RUN,"guard-restarted",null,10_000,20_000,false,false,true,Media.NO_PLAYBACK_CONFIRMED),
                proof(RUN,GUARD,null,11_001,20_000,false,false,true,Media.NO_PLAYBACK_CONFIRMED),
                proof(RUN,GUARD,null,10_000,19_999,false,false,true,Media.NO_PLAYBACK_CONFIRMED),
                proof(RUN,GUARD,null,10_000,20_000,true,false,true,Media.NO_PLAYBACK_CONFIRMED),
                proof(RUN,GUARD,null,10_000,20_000,false,true,true,Media.NO_PLAYBACK_CONFIRMED),
                proof(RUN,GUARD,null,10_000,20_000,false,false,false,Media.NO_PLAYBACK_CONFIRMED),
                proof(RUN,GUARD,null,10_000,20_000,false,false,true,Media.UNCONFIRMED),
                proof(RUN,GUARD,VIDEO,10_000,20_000,false,false,true,Media.PAUSED_OR_OTHER),
                proof(RUN,GUARD,"OtherID0001",10_000,20_000,false,false,true,Media.EXACT_ADVANCING),
        }) {
            Ledger rejected=new Ledger();
            equal(Continuation.HOLD,continuation(same,origin+10_000,20_000,unsafe,rejected));
            equal(false,rejected.consumed);
        }
        equal(Continuation.HOLD,continuation(same,origin+300_000,20_000,safe,new Ledger()));
        equal(Continuation.HOLD,continuation(new Epoch(RUN,GUARD,VIDEO,origin,origin+300_001,true),origin+10_000,20_000,safe,new Ledger()));
        equal(Continuation.HOLD,continuation(new Epoch(RUN,GUARD,VIDEO,origin,origin+300_000,false),origin+10_000,20_000,safe,new Ledger()));
        equal(Continuation.READ_SCOPED_HISTORY,continuation(new Epoch(RUN,GUARD,null,origin,origin+300_000,true),origin+10_000,20_000,safe,new Ledger()));
        Ledger unused=new Ledger();
        equal(Continuation.OBSERVE_EXISTING_EPISODE,continuation(same,origin+10_000,20_000,
                proof(RUN,GUARD,VIDEO,10_000,20_000,false,false,true,Media.EXACT_ADVANCING),unused));
        equal(false,unused.consumed);
        Ledger vetoChanged=new Ledger();vetoChanged.revision++;
        equal(Continuation.HOLD,continuation(same,origin+10_000,20_000,safe,vetoChanged));
        Ledger unavailable=new Ledger();unavailable.available=false;
        equal(Continuation.HOLD,continuation(same,origin+10_000,20_000,safe,unavailable));
        Ledger durableClaim=new Ledger();
        equal(Continuation.START_ONCE,continuation(same,origin+10_000,20_000,safe,durableClaim));
        equal(Continuation.HOLD,continuation(same,origin+11_000,20_000,safe,durableClaim));
    }
    public static void main(String[] args) {
        independentWindow();remoteProvenance();restart();
        System.out.println("Morning safety boundary assertions passed: "+assertions);
    }
}
