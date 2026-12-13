package dev.yossi.parentplay;

import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.spec.ECGenParameterSpec;
import java.util.Arrays;

public final class ShareOnceTest implements ShareOnce.Clock, ShareOnce.Policy {
    private static final String TV = "bedroom-test", V = "One_video-1", B = "New_video-2";
    private long now = 1000, profile = 7;
    private int assertions, vetoAt = -1, reads;
    private boolean available = true;
    private KeyPair allowed, other;
    private ShareOnce pair;
    public long elapsedMillis() { return now; }
    public boolean allowedNow() { return available && ++reads != vetoAt; }
    public long epoch() { return profile; }
    private void check(boolean v) { if (!v) throw new AssertionError("case "+assertions); assertions++; }
    private byte[] sign(byte[] nonce) throws Exception {
        return ShareOnce.approvedProof(allowed.getPrivate(), TV, V, nonce);
    }
    private void approve() throws Exception {
        byte[] offer = pair.challenge(V);
        check(offer != null);
        check(pair.accept(V, sign(offer)));
    }
    private void test() throws Exception {
        for (String s: Arrays.asList("https://youtu.be/"+V+"?si=drop",
                "https://m.youtube.com/watch?list=drop&v="+V,
                "https://music.youtube.com/watch?v="+V+"&t=7",
                "https://youtube.com/shorts/"+V,"https://www.youtube.com/live/"+V))
            check(V.equals(ShareOnce.singleVideo(s)));
        for (String s: Arrays.asList(null,"", "https://youtu.be/"+V+"?v="+V,
                "https://youtube.com/watch?v="+V+"&v="+B,
                "https://www.youtube.com/watch?%76="+B+"&v="+V,
                "https://youtu.be/"+V+"#playlist","https://youtube.com/playlist?list="+V,
                "https://youtube.com/watch?v="+V+"2","http://youtu.be/"+V,
                "https://youtu.be.example/"+V,"https://x@youtu.be/"+V,
                "https://youtu.be/"+V+" https://youtu.be/"+B, "https://youtu.be:80/"+V,
                "https://www.youtube.com/watch?v=bad%2fcharacters"))
            check(ShareOnce.singleVideo(s)==null);
        KeyPairGenerator generator=KeyPairGenerator.getInstance("EC");
        generator.initialize(new ECGenParameterSpec("secp256r1"));
        allowed=generator.generateKeyPair();other=generator.generateKeyPair();
        pair = new ShareOnce(allowed.getPublic(),TV,this,this);
        check(!pair.begin(V) && !pair.continuing(V));
        byte[] challenge=pair.challenge(V);
        check(pair.challenge(B)==null);
        byte[] proof=sign(challenge);
        check(!pair.accept(B,proof));
        check(!pair.accept(V,proof));
        challenge=pair.challenge(V);
        check(!pair.accept(V,ShareOnce.approvedProof(other.getPrivate(),TV,V,challenge)));
        challenge=pair.challenge(V);
        check(!pair.accept(V,ShareOnce.approvedProof(allowed.getPrivate(),"other-room",V,challenge)));
        challenge=pair.challenge(V);
        check(!pair.accept(V,ShareOnce.approvedProof(allowed.getPrivate(),TV,B,challenge)));
        challenge=pair.challenge(V);
        check(!pair.accept(V,new byte[]{1,2,3}));
        challenge=pair.challenge(V);proof=sign(challenge);
        check(pair.accept(V,proof));check(!pair.accept(V,proof));check(pair.begin(V));
        check(!pair.begin(V));
        check(pair.continuing(V));check(!pair.continuing(B));check(!pair.continuing(V));
        check(!Arrays.equals(challenge,pair.challenge(V)));check(!pair.accept(V,proof));
        challenge=pair.challenge(V);profile++;
        check(!pair.accept(V,sign(challenge)));
        approve();profile++;check(!pair.begin(V));
        approve();check(pair.begin(V));profile++;check(!pair.continuing(V));
        available=false;check(pair.challenge(V)==null);available=true;
        challenge=pair.challenge(V);vetoAt=reads+2;
        check(!pair.accept(V,sign(challenge)));
        challenge=pair.challenge(V);now+=ShareOnce.OFFER_MS;
        check(!pair.accept(V,sign(challenge)));
        challenge=pair.challenge(V);now--;check(!pair.accept(V,sign(challenge)));
        approve();now+=ShareOnce.START_MS;check(!pair.begin(V));
        approve();check(!pair.begin(B));check(!pair.begin(V));
        approve();check(pair.begin(V));now+=ShareOnce.MAX_MS;check(!pair.continuing(V));
        approve();check(pair.begin(V));pair.cancel();check(!pair.continuing(V));check(!pair.begin(V));
        approve();check(pair.begin(V));available=false;check(!pair.continuing(V));available=true;
        check(!pair.continuing(V));
        System.out.println("PASS "+assertions+" offline decisions; isolated test pairs only");
    }
    public static void main(String[] args) throws Exception { new ShareOnceTest().test(); }
}