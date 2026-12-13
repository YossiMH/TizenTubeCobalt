package dev.yossi.parentplay;

import android.content.ClipData;
import android.content.Intent;

/** Isolated entry adapter; does not itself approve, send, or play anything. */
final class ReviewPhone {
    private ReviewPhone() {}
    static VisibleShare preview(Intent intent, VisibleShare.LocalPhone phone, ShareOnce.Clock clock) {
        if (intent == null) return null;
        try {
            if (!Intent.ACTION_SEND.equals(intent.getAction()) ||
                    !"text/plain".equals(intent.getType()) ||
                    intent.getData() != null || intent.getSelector() != null ||
                    intent.hasExtra(Intent.EXTRA_STREAM) || intent.hasExtra(Intent.EXTRA_INTENT))
                return null;
            String text = intent.getStringExtra(Intent.EXTRA_TEXT);
            if (text == null) return null;
            // Android can automatically copy EXTRA_TEXT into ClipData. Accept
            // only its exact single-item mirror. Never read a URI or stream.
            ClipData clip = intent.getClipData();
            if (clip != null) {
                if (clip.getItemCount() != 1) return null;
                ClipData.Item item = clip.getItemAt(0);
                if (item == null || item.getUri() != null || item.getIntent() != null
                        || item.getText() == null || !text.contentEquals(item.getText())) return null;
            }
            return VisibleShare.prepare(intent.getAction(), intent.getType(), text, false, phone, clock);
        } catch (RuntimeException badInput) {
            return null;
        }
    }
}
