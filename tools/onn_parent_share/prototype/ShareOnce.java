package dev.yossi.parentplay;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.PrivateKey;
import java.security.PublicKey;
import java.security.SecureRandom;
import java.security.Signature;
import java.util.Arrays;

/**
 * Offline candidate only. Not registered with Android, not a receiver for
 * generic Cast intents. A trusted native caller must supply the already
 * enrolled phone public key and a fresh policy read at each boundary.
 * No video is inserted into the account library or the general allow list.
 */
final class ShareOnce {
    interface Clock { long elapsedMillis(); }
    interface Policy {
        // Default deny: require enrolled pair, same signed-in profile, no
        // protected session, parent override, school, or conflicting playback.
        boolean allowedNow();
        // Local monotone epoch: changes on profile, policy or pairing changes.
        long epoch();
    }
    static final long OFFER_MS = 30_000L;
    static final long START_MS = 12_000L;
    static final long MAX_MS = 4 * 60 * 60 * 1000L;
    private final PublicKey phone;
    private final String receiver;
    private final Clock clock;
    private final Policy policy;
    private final SecureRandom entropy = new SecureRandom();
    private byte[] pending;
    private String expected;
    private long epoch, opened, authorized, started;
    private Stage stage = Stage.NONE;
    enum Stage { NONE, CHALLENGED, SELECTED, PLAYING }

    ShareOnce(PublicKey enrolledPhone, String receiverId, Clock monotonic, Policy p) {
        if (enrolledPhone == null || !"EC".equals(enrolledPhone.getAlgorithm())
                || receiverId == null || !receiverId.matches("[a-z0-9-]{8,64}")
                || monotonic == null || p == null) throw new IllegalArgumentException();
        phone = enrolledPhone;
        receiver = receiverId;
        clock = monotonic;
        policy = p;
    }

    static String singleVideo(String text) {
        if (text == null || text.length() > 2048) return null;
        try {
            URI u = URI.create(text.trim());
            if (!"https".equalsIgnoreCase(u.getScheme()) || u.getHost() == null
                    || u.getRawUserInfo() != null || u.getPort() >= 0 || u.getRawFragment() != null)
                return null;
            String host = u.getHost().toLowerCase(java.util.Locale.ROOT);
            String path = u.getRawPath(), id = null;
            if ("youtu.be".equals(host) && path.matches("/[A-Za-z0-9_-]{11}")) {
                id = path.substring(1);
            } else if (Arrays.asList("youtube.com", "www.youtube.com", "m.youtube.com",
                    "music.youtube.com").contains(host)) {
                if (path.matches("/(shorts|live)/[A-Za-z0-9_-]{11}")) {
                    id = path.substring(path.lastIndexOf('/') + 1);
                } else if (!"/watch".equals(path)) return null;
            } else return null;
            String query = u.getRawQuery();
            if (query != null) for (String part : query.split("&")) {
                int eq = part.indexOf('=');
                String name = eq < 0 ? part : part.substring(0, eq);
                if (!name.matches("[A-Za-z0-9_-]+")) return null;
                if ("v".equals(name)) {
                    if (id != null || eq < 0) return null;
                    id = part.substring(eq + 1);
                }
            }
            // The original URL, list, queue, channel and tracking fields are
            // never forwarded. Only the canonical video ID leaves this parser.
            return valid(id) ? id : null;
        } catch (IllegalArgumentException malformed) {
            return null;
        }
    }
    private static boolean valid(String id) {
        return id != null && id.matches("[A-Za-z0-9_-]{11}");
    }
    private static byte[] message(String box, String video, byte[] challenge) {
        if (!valid(video) || challenge == null || challenge.length != 32
                || box == null || !box.matches("[a-z0-9-]{8,64}")) throw new IllegalArgumentException();
        byte[] prefix = ("Onn Parent Play v1\n" + box + "\n" + video + "\n")
                .getBytes(StandardCharsets.US_ASCII);
        byte[] data = Arrays.copyOf(prefix, prefix.length + challenge.length);
        System.arraycopy(challenge, 0, data, prefix.length, challenge.length);
        return data;
    }
    // Called only after a visible user decision, not on receipt of ACTION_SEND.
    // The approved UI item and receiver are local, never supplied by the peer.
    static byte[] approvedProof(PrivateKey localSigningKey, String localBox,
                                String approvedVideo, byte[] challenge)
            throws GeneralSecurityException {
        Signature s = Signature.getInstance("SHA256withECDSA");
        s.initSign(localSigningKey);
        s.update(message(localBox, approvedVideo, challenge));
        return s.sign();
    }
    private boolean recent(long since, long interval) {
        long now = clock.elapsedMillis();
        return since >= 0 && now >= since && now - since < interval;
    }
    private boolean current() {
        return policy.allowedNow() && policy.epoch() == epoch;
    }
    synchronized byte[] challenge(String id) {
        if (!policy.allowedNow()) { cancel(); return null; }
        if (!valid(id)) return null;
        if (stage != Stage.NONE && !current()
                || stage == Stage.CHALLENGED && !recent(opened, OFFER_MS)
                || stage == Stage.SELECTED && !recent(authorized, START_MS)
                || stage == Stage.PLAYING && !recent(started, MAX_MS)) cancel();
        if (stage != Stage.NONE) return null;
        epoch = policy.epoch();
        opened = clock.elapsedMillis();
        expected = id;
        stage = Stage.CHALLENGED;
        pending = new byte[32];
        entropy.nextBytes(pending);
        return pending.clone();
    }
    synchronized boolean accept(String id, byte[] proof) {
        if (stage != Stage.CHALLENGED) return false;
        byte[] challenge = pending;
        pending = null;
        try {
            if (!expected.equals(id) || proof == null || proof.length > 128
                    || !current() || !recent(opened, OFFER_MS)) return false;
            Signature s = Signature.getInstance("SHA256withECDSA");
            s.initVerify(phone);
            s.update(message(receiver, id, challenge));
            if (!s.verify(proof) || !current() || !recent(opened, OFFER_MS)) return false;
            authorized = clock.elapsedMillis();
            stage = Stage.SELECTED;
            return true;
        } catch (GeneralSecurityException | RuntimeException bad) {
            return false;
        } finally {
            if (stage != Stage.SELECTED) cancel();
        }
    }
    synchronized boolean begin(String id) {
        if (stage != Stage.SELECTED) return false;
        if (!expected.equals(id) || !current() || !recent(authorized, START_MS)) {
            cancel();
            return false;
        }
        started = clock.elapsedMillis();
        stage = Stage.PLAYING;
        return true;
    }
    // The native player supplies the true foreground video, never arbitrary
    // web script, navigation parameters, related tiles or a queued item.
    synchronized boolean continuing(String actualForegroundId) {
        if (stage != Stage.PLAYING) return false;
        if (!expected.equals(actualForegroundId) || !current() || !recent(started, MAX_MS)) {
            cancel();
            return false;
        }
        return true;
    }
    // End, background, disconnection, profile and parent changes all close it.
    synchronized void cancel() {
        pending = null;
        expected = null;
        stage = Stage.NONE;
    }
}