package dev.yossi.parentplay;

import java.security.GeneralSecurityException;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.PrivateKey;
import java.security.spec.ECGenParameterSpec;

public final class VisibleShareTest implements VisibleShare.LocalPhone, ShareOnce.Clock,
        ShareOnce.Policy, VisibleShare.Channel {
    static final String SEND = "android.intent.action.SEND", TEXT = "text/plain",
            BOX = "paired-room", V = "One_video-1", B = "New_video-2";
    static final String URL = "https://www.youtube.com/watch?list=ignore&v="+V+"&si=private";
    long now = 500, profile = 21, pairEpoch = 9;
    int checks, signed, sent, offers, links;
    boolean usable = true, enabled = true, connected = true;
    String fault = "";
    String box = BOX;
    ShareOnce receiver;
    KeyPair phone;
    VisibleShare pending;
    public String pairedBox() { return box; }
    public long pairingEpoch() { return pairEpoch; }
    public boolean localConfirmationAllowed() { return usable; }
    public PrivateKey approvedKey() throws GeneralSecurityException {
        if ("offline-key".equals(fault)) throw new GeneralSecurityException();
        if ("lock".equals(fault)) usable = false;
        signed++;
        return phone.getPrivate();
    }
    public long elapsedMillis() { return now; }
    public long epoch() { return profile; }
    public boolean allowedNow() { return enabled; }
    public boolean pairedTo(String b, long e) {
        links++;
        if (fault.equals("late-link") && links == 4) now += 30_001;
        return connected && BOX.equals(b) && e == pairEpoch;
    }
    public byte[] offer(String video) {
        check(V.equals(video)); offers++;
        byte[] n = receiver.challenge(video);
        if (fault.equals("pair")) pairEpoch++;
        if (fault.equals("box")) box = "replaced";
        if (fault.equals("cancel")) pending.cancel();
        if (fault.equals("profile")) profile++;
        if (fault.equals("transport")) connected = false;
        if (fault.equals("bad-challenge")) return new byte[31];
        if (fault.equals("late")) now += 30000;
        return n;
    }
    public boolean deliver(String video, byte[] proof) {
        sent++;
        check(V.equals(video));
        if (fault.equals("other")) video=B;
        if (fault.equals("veto")) enabled=false;
        return receiver.accept(video, proof);
    }
    private void check(boolean flag) {
        if (!flag) throw new AssertionError("case "+checks+" "+fault);
        checks++;
    }
    void fresh() {
        receiver = new ShareOnce(phone.getPublic(),BOX,this,this);
        connected = true; usable = true; enabled = true; box = BOX;
        fault = ""; offers = 0; signed = 0; sent = 0; links = 0;
        pending=VisibleShare.prepare(SEND,TEXT,URL,false,this,this);
        check(pending != null && offers == 0 && signed == 0 && sent == 0);
    }
    void run() throws Exception {
        KeyPairGenerator g=KeyPairGenerator.getInstance("EC");
        g.initialize(new ECGenParameterSpec("secp256r1"));
        phone = g.generateKeyPair();
        fresh();
        check(!receiver.begin(V));
        check(pending.description().contains(BOX) && pending.description().contains(V)
                && !pending.description().contains("private") && !pending.description().contains("ignore"));
        check(VisibleShare.prepare("android.intent.action.VIEW",TEXT,URL,false,this,this)==null);
        check(VisibleShare.prepare(SEND,"video/*",URL,false,this,this)==null);
        check(VisibleShare.prepare(SEND,TEXT,URL,true,this,this)==null);
        check(VisibleShare.prepare(SEND,TEXT,"https://youtube.com/playlist?list=PL",false,this,this)==null);
        check(VisibleShare.prepare(SEND,TEXT,URL+"\nhttps://youtu.be/"+B,false,this,this)==null);
        check(offers==0 && signed==0 && sent==0);
        pending.cancel();
        check(!pending.onPositiveAction(this) && offers==0 && signed==0);
        fresh(); usable=false; check(!pending.onPositiveAction(this) && offers==0);
        fresh(); now+=30001; check(!pending.onPositiveAction(this) && offers==0);
        fresh(); pairEpoch++; check(!pending.onPositiveAction(this) && offers==0);
        fresh(); connected=false; check(!pending.onPositiveAction(this) && offers==0);
        for (String error: new String[]{"offline-key","lock","pair","box","cancel",
                "transport","bad-challenge","late","other","veto","profile","late-link"}) {
            fresh(); fault=error;
            check(!pending.onPositiveAction(this));
            check(!pending.onPositiveAction(this));
            check(!receiver.begin(V) && !receiver.begin(B));
            if (!error.equals("profile") && !error.equals("veto") && !error.equals("other"))
                check(sent==0);
        }
        fresh(); check(pending.onPositiveAction(this));
        check(!pending.onPositiveAction(this));
        check(offers==1 && signed==1 && sent==1);
        check(receiver.begin(V));
        check(receiver.continuing(V));check(!receiver.continuing(B));check(!receiver.continuing(V));
        fresh(); check(pending.onPositiveAction(this));
        enabled=false; check(receiver.challenge(B)==null);
        enabled=true; check(!receiver.begin(V));
        System.out.println("PASS "+checks+" visible-review and paired channel decisions, test keys only");
    }
    public static void main(String[] argv) throws Exception { new VisibleShareTest().run(); }
}
