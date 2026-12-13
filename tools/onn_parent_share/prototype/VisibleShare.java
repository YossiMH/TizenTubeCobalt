package dev.yossi.parentplay;

import java.security.GeneralSecurityException;
import java.security.PrivateKey;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Design candidate: no Android registration, server, account or playback
 * authorization. Transport MUST bind the pre-enrolled peer and reject unknown
 * devices at both ends. No peer address or name is read from an incoming intent.
 */
final class VisibleShare {
    interface LocalPhone {
        String pairedBox();
        long pairingEpoch();
        boolean localConfirmationAllowed();
        // Only nonexportable Android Keystore keys in an eventual integration.
        PrivateKey approvedKey() throws GeneralSecurityException;
    }
    interface Channel {
        // Already authenticated mutually, for the lifetime of this exchange.
        boolean pairedTo(String box, long epoch);
        byte[] offer(String video) throws GeneralSecurityException;
        boolean deliver(String video, byte[] proof) throws GeneralSecurityException;
    }
    final String box, video;
    final long opened;
    private final long epoch;
    private final LocalPhone phone;
    private final ShareOnce.Clock clock;
    private final AtomicBoolean used = new AtomicBoolean();
    private volatile boolean closed;
    private VisibleShare(String id, String device, long pairedAt,
                         LocalPhone p, ShareOnce.Clock c) {
        box = device; video = id; epoch = pairedAt;
        phone = p; clock = c; opened = clock.elapsedMillis();
    }
    static VisibleShare prepare(String action, String type, String text, boolean extraData,
                                LocalPhone p, ShareOnce.Clock c) {
        if (!"android.intent.action.SEND".equals(action) || !"text/plain".equals(type)
                || extraData || p == null || c == null || !p.localConfirmationAllowed()) return null;
        String id = ShareOnce.singleVideo(text);
        long epoch = p.pairingEpoch();
        String box = p.pairedBox();
        if (id == null || epoch <= 0 || box == null || !box.matches("[a-z0-9-]{8,64}")
                || epoch != p.pairingEpoch()) return null;
        return new VisibleShare(id, box, epoch, p, c);
    }
    String description() {
        return "Play once on " + box + "?\nhttps://youtu.be/" + video
                + "\nNo playlist, autoplay or change to allowed videos.";
    }
    void cancel() { closed = true; }
    private boolean ready(Channel link) {
        if (closed || !phone.localConfirmationAllowed() || link == null || !link.pairedTo(box, epoch)) return false;
        long now = clock.elapsedMillis();
        return !closed && opened >= 0 && now >= opened && now - opened < ShareOnce.OFFER_MS
                && phone.localConfirmationAllowed() && phone.pairingEpoch() == epoch
                && box.equals(phone.pairedBox());
    }
    // Only an explicit click on the visible positive action may call this,
    // once. Network calls (if integrated) must be bounded and off the UI thread.
    boolean onPositiveAction(Channel link) {
        if (!used.compareAndSet(false, true)) return false;
        try {
            if (!ready(link)) return false;
            byte[] prompt = link.offer(video);
            if (prompt == null || prompt.length != 32 || !ready(link)) return false;
            PrivateKey local = phone.approvedKey();
            if (local == null || !ready(link)) return false;
            byte[] proof = ShareOnce.approvedProof(local, box, video, prompt.clone());
            return ready(link) && link.deliver(video, proof);
        } catch (GeneralSecurityException | RuntimeException failure) {
            return false;
        } finally {
            closed = true;
        }
    }
}
