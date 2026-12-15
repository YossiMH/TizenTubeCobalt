package dev.yossi.onnkeyguard;

import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.LocalDate;
import java.util.Objects;

/** Android API 26+, one instance, constructed with Guard's private no-backup directory. */
final class MorningPrivateLedger implements MorningContinuity.Store {
    private static final String NAME = "morning-continuity-v1.state";
    private final Path base;
    private MorningContinuity.Entry committed;

    MorningPrivateLedger(Path privateDir) {
        this.base = privateDir.resolve(NAME);
        try {
            committed = read(base);
        } catch (NoSuchFileException absent) {
            committed = MorningContinuity.Entry.empty();
        } catch (IOException | RuntimeException corrupt) {
            // No repair/replacement and no parent authorization from an unreadable ledger.
            committed = null;
        }
    }

    @Override public synchronized MorningContinuity.Entry read() { return committed; }

    @Override public synchronized boolean compareAndCommit(MorningContinuity.Entry expected,
            MorningContinuity.Entry next) {
        if (committed == null || committed != expected || next == null
                || next.revision != expected.revision + 1L) return false;
        Path tmp = null;
        boolean renamed = false;
        try {
            // Load-before-write proves a stale, unexpectedly re-created Guard cannot overwrite it.
            MorningContinuity.Entry prior;
            try { prior = read(base); }
            catch (NoSuchFileException absent) { prior = MorningContinuity.Entry.empty(); }
            if (!format(prior).equals(format(expected))) {
                committed = null;
                return false;
            }
            byte[] bytes = format(next).getBytes(StandardCharsets.UTF_8);
            tmp = Files.createTempFile(base.getParent(), "morning-continuity-", ".tmp");
            try (FileOutputStream out = new FileOutputStream(tmp.toFile(), false)) {
                out.write(bytes);
                out.flush();
                out.getFD().sync();
            }
            Files.move(tmp, base, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            renamed = true;
            if (!format(read(base)).equals(format(next))) {
                committed = null; // Outcome unknown: no second launch or override based on stale state.
                return false;
            }
            committed = next;
            return true;
        } catch (IOException | RuntimeException unavailable) {
            if (renamed) committed = null;
            return false;
        } finally {
            if (tmp != null && !renamed) try { Files.deleteIfExists(tmp); }
            catch (IOException ignored) { /* never broaden deterministic temporary-file scope */ }
        }
    }

    private static String val(Object obj) { return Objects.toString(obj, ""); }

    private static String format(MorningContinuity.Entry e) {
        return "v1|" + e.revision + "|" + val(e.phoneDay) + "|" + val(e.epochId)
                + "|" + val(e.incarnation) + "|" + val(e.videoId) + "|" + e.startedAt
                + "|" + e.launchBy + "|" + (e.attempted ? "1" : "0") + "|" + (e.stopped ? "1" : "0");
    }

    private static MorningContinuity.Entry read(Path path) throws IOException {
        long size = Files.readAttributes(path, java.nio.file.attribute.BasicFileAttributes.class,
                LinkOption.NOFOLLOW_LINKS).size();
        if (!Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS) || size < 18 || size > 512)
            throw new IOException("invalid ledger record");
        String[] f = new String(Files.readAllBytes(path), StandardCharsets.UTF_8).split("\\|",-1);
        if (f.length != 10 || !"v1".equals(f[0]) || !f[8].matches("[01]") || !f[9].matches("[01]")
                || !f[1].matches("[1-9][0-9]{0,18}") || !f[6].matches("[0-9]{1,19}")
                || !f[7].matches("[0-9]{1,19}")
                || !f[3].matches("(?:[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})?")
                || !f[4].matches("[A-Za-z0-9_-]{0,80}") || !f[5].matches("(?:[A-Za-z0-9_-]{11})?")
                || !f[2].matches("(?:[0-9]{4}-[0-9]{2}-[0-9]{2})?"))
            throw new IOException("malformed ledger record");
        final long rev = Long.parseLong(f[1]), start = Long.parseLong(f[6]), end = Long.parseLong(f[7]);
        final boolean attempted = "1".equals(f[8]), stopped = "1".equals(f[9]);
        if (f[3].isEmpty() ? (!f[4].isEmpty() || !f[5].isEmpty() || start != 0L || end != 0L
                           || attempted || stopped)
                         : (f[4].isEmpty() || start <= 0L || end <= start || end - start > 300_000L
                           || (attempted && f[5].isEmpty())))
            throw new IOException("inconsistent ledger record");
        return new MorningContinuity.Entry(rev, f[2].isEmpty() ? null : LocalDate.parse(f[2]),
                emptyAsNull(f[3]), emptyAsNull(f[4]), emptyAsNull(f[5]), start, end, attempted, stopped);
    }

    private static String emptyAsNull(String s) { return s.isEmpty() ? null : s; }
}
