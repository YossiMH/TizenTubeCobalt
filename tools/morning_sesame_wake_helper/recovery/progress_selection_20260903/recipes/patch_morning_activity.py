from pathlib import Path
p=Path("tools/morning_sesame_wake_helper/WakeAndPlayActivity.java")
s=p.read_text(encoding="utf-8")
s=s.replace('    private static final String KEY_PENDING = "pending_video";',
'    private static final String KEY_PENDING = "pending_video";\n    private static final String KEY_CANDIDATES = "candidate_list";')
old='''                Candidate chosen = chooseVideo();
                if (chosen == null) {
                    Log.e(TAG, "No qualifying >30 minute Sesame Street Classics video found");
                    runOnUiThread(() -> {
                        releaseWakeLock();
                        finish();
                    });
                    return;
                }
                Log.i(TAG, "Selected " + chosen.videoId + " " + chosen.durationSeconds + "s");
                runOnUiThread(() -> beginWithVideo(chosen.videoId));'''
new='''                Map<String, Integer> candidates = fetchCandidates();
                if (candidates.isEmpty()) {
                    Log.e(TAG, "No qualifying >30 minute Sesame Street Classics video found");
                    runOnUiThread(() -> {
                        releaseWakeLock();
                        finish();
                    });
                    return;
                }
                prefs().edit()
                    .putString(KEY_CANDIDATES, serializeCandidates(candidates))
                    .remove(KEY_PENDING)
                    .apply();
                Log.i(TAG, "Prepared " + candidates.size() + " qualifying videos for account-progress selection");
                runOnUiThread(this::beginDeferredSelection);'''
if old not in s: raise SystemExit("beginScheduledRun marker missing")
s=s.replace(old,new,1)
needle='''    private void beginWithVideo(String videoId) {
'''
insert='''    private void beginDeferredSelection() {
        wakeScreen(WAKE_TIMEOUT_MS);
        try {
            Intent warm = new Intent(Intent.ACTION_MAIN);
            warm.setClassName(TARGET_PACKAGE, TARGET_ACTIVITY);
            warm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            startActivity(warm);
            Log.i(TAG, "TizenSub+ warm-up requested before account-progress selection");
        } catch (Exception e) {
            Log.e(TAG, "TizenSub+ warm-up failed", e);
            releaseWakeLock();
            finish();
            return;
        }
        schedulePhase(ACTION_VERIFY, REQ_VERIFY, VERIFY_DELAY_MS, null);
        Log.i(TAG, "Scheduled account-progress selection and verification");
    }

'''
if needle not in s: raise SystemExit("beginWithVideo marker missing")
s=s.replace(needle,insert+needle,1)
old='''        Intent intent = new Intent(this, AlarmReceiver.class)
                .setAction(action)
                .putExtra(EXTRA_VIDEO, videoId);'''
new='''        Intent intent = new Intent(this, AlarmReceiver.class).setAction(action);
        if (videoId != null && videoId.matches("[A-Za-z0-9_-]{11}")) {
            intent.putExtra(EXTRA_VIDEO, videoId);
        }'''
if old not in s: raise SystemExit("schedulePhase marker missing")
s=s.replace(old,new,1)
start=s.index('    private Candidate chooseVideo() throws Exception {')
end=s.index('    private static String decodeHexEscapes',start)
replacement='''    private Map<String, Integer> fetchCandidates() throws Exception {
        String html = decodeHexEscapes(fetch(CHANNEL_URL));
        Matcher matcher = VIDEO_ENTRY.matcher(html);
        Map<String, Integer> ordered = new LinkedHashMap<>();
        while (matcher.find() && ordered.size() < 60) {
            int duration = parseDuration(matcher.group(1));
            String videoId = matcher.group(2);
            if (duration > MIN_SECONDS && !ordered.containsKey(videoId)) {
                ordered.put(videoId, duration);
            }
        }
        return ordered;
    }

    private static String serializeCandidates(Map<String, Integer> candidates) {
        StringBuilder out = new StringBuilder();
        for (Map.Entry<String, Integer> entry : candidates.entrySet()) {
            if (out.length() > 0) out.append(';');
            out.append(entry.getKey().append(',').append(entry.getValue());
        }
        return out.toString();
    }

'''
s=s[:start]+replacement+s[end:]
p.write_text(s,encoding="utf-8")
