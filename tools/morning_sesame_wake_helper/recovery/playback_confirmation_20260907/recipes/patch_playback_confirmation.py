from pathlib import Path

root = Path(r".")

p = root / "x.js"
s = p.read_text(encoding="utf-8-sig")

old_state = "var S={liked:new Set,subs:new Set,playlist:new Set,music:new Set,purchased:new Set,accountVideos:new Set,v2c:new Map,ctx:null,key:null,hdr:{},ready:false,p:null,fetch0:null,installed:false,errors:[],retries:0,loggedIn:null,lastLoggedIn:null,stripped:0,booting:false,mediaGate:'pending',statusEl:null,statusWatcher:null,xhrArmed:false,arm:null,armFail:0,allowedNames:new Set,morningProgress:null};"
new_state = "var S={liked:new Set,subs:new Set,playlist:new Set,music:new Set,purchased:new Set,accountVideos:new Set,v2c:new Map,ctx:null,key:null,hdr:{},ready:false,p:null,fetch0:null,installed:false,errors:[],retries:0,loggedIn:null,lastLoggedIn:null,stripped:0,booting:false,mediaGate:'pending',statusEl:null,statusWatcher:null,xhrArmed:false,arm:null,armFail:0,allowedNames:new Set,morningProgress:null,morningPlaying:null};"
if old_state not in s:
    raise SystemExit("state marker not found")
s = s.replace(old_state, new_state, 1)

old_progress = "async function writeMorningProgress(m){var f=S.fetch0||(typeof w.fetch=='function'?w.fetch.bind(w):null);if(!f||!m||!Object.keys(m).length)return false;try{await f('http://localhost:8012/apps/YouTube',{method:'POST',mode:'no-cors',headers:{'content-type':'application/x-www-form-urlencoded'},body:'yumi=morning-sesame&ms_progress='+encodeURIComponent(JSON.stringify(m))});return true}catch(e){return false}}"
new_progress = old_progress + "\n" + (
"async function writeMorningPlaying(v){var f=S.fetch0||(typeof w.fetch=='function'?w.fetch.bind(w):null);if(!f||typeof v!='string'||!/^[\\w-]{11}$/.test(v))return false;"
"try{await f('http://localhost:8012/apps/YouTube',{method:'POST',mode:'no-cors',headers:{'content-type':'application/x-www-form-urlencoded'},"
"body:'yumi=morning-sesame&ms_playing='+encodeURIComponent(v)+'&ms_playing_at='+Date.now()});return true}catch(e){return false}}\n"
"function publishMorningPlaying(v){if(typeof v!='string'||!/^[\\w-]{11}$/.test(v))return false;S.morningPlaying=v;writeMorningPlaying(v);"
"if(typeof w.setTimeout=='function')[2000,5000,10000,15000,20000,30000,40000,50000,60000].forEach(function(ms){"
"w.setTimeout(function(){if(S.morningPlaying===v)writeMorningPlaying(v)},ms)});return true}"
)
if old_progress not in s:
    raise SystemExit("progress marker not found")
s = s.replace(old_progress, new_progress, 1)

old_guard = "function installMediaGuard(){try{var P=w.HTMLMediaElement&&w.HTMLMediaElement.prototype;if(!P)return;if(typeof P.play=='function'&&!(P.play.__ttMedia)){var OP=P.play;P.play=function(){var v=routeVideoId();if(!v)return Promise.resolve();var d=mediaDecision(v);if(d==='open')return OP.apply(this,arguments);var self=this,a=arguments;if(d==='pending')return new Promise(function(res,rej){Promise.resolve().then(function(){var d2=mediaDecision(routeVideoId());if(d2==='open'){try{res(OP.apply(self,a))}catch(e2){rej(e2)}}else{mediaBlockedLog();rej(new Error(REASON))}})});mediaBlockedLog();return Promise.reject(new Error(REASON))};P.play.__ttMedia=1}"
new_guard = (
"function installMediaGuard(){try{var P=w.HTMLMediaElement&&w.HTMLMediaElement.prototype;if(!P)return;if(typeof P.play=='function'&&!(P.play.__ttMedia)){var OP=P.play;"
"function playAndReport(self,a,v){var r;try{r=OP.apply(self,a)}catch(e){return Promise.reject(e)}return Promise.resolve(r).then(function(x){publishMorningPlaying(v);return x})}"
"P.play=function(){var v=routeVideoId();if(!v)return Promise.resolve();var d=mediaDecision(v);if(d==='open')return playAndReport(this,arguments,v);"
"var self=this,a=arguments;if(d==='pending')return new Promise(function(res,rej){Promise.resolve().then(function(){var v2=routeVideoId(),d2=mediaDecision(v2);"
"if(d2==='open'){playAndReport(self,a,v2).then(res,rej)}else{mediaBlockedLog();rej(new Error(REASON))}})});mediaBlockedLog();return Promise.reject(new Error(REASON))};P.play.__ttMedia=1}"
)
if old_guard not in s:
    raise SystemExit("media guard marker not found")
s = s.replace(old_guard, new_guard, 1)

old_export = "writeMorningProgress:writeMorningProgress};return w.__ttAllowedOnly;"
new_export = "writeMorningProgress:writeMorningProgress,writeMorningPlaying:writeMorningPlaying,publishMorningPlaying:publishMorningPlaying};return w.__ttAllowedOnly;"
if old_export not in s:
    raise SystemExit("export marker not found")
s = s.replace(old_export, new_export, 1)
p.write_text(s, encoding="utf-8")

p = root / "tools/morning_sesame_wake_helper/AlarmReceiver.java"
s = p.read_text(encoding="utf-8-sig")

old_constants = '''    private static final long PLAY_AFTER_VERIFY_MS = 10_000L;
    private static final Pattern PROGRESS_XML =
           Pattern.compile("<ms_progress>(.*?)</ms_progress>", Pattern.DOTALL);'''
new_constants = '''    private static final long PLAY_AFTER_VERIFY_MS = 10_000L;
    private static final long PLAY_RETRY_MS = 15_000L;
    private static final int MAX_PLAY_RETRIES = 3;
    private static final String KEY_RUN_STARTED = "run_started_at";
    private static final String EXTRA_PLAY_ATTEMPT = "play_attempt";
    private static final Pattern PROGRESS_XML =
           Pattern.compile("<ms_progress>(.*?)</ms_progress>", Pattern.DOTALL);
    private static final Pattern PLAYING_XML =
           Pattern.compile("<ms_playing>([A-Za-z0-9_-]{11})</ms_playing>");
    private static final Pattern PLAYING_AT_XML =
           Pattern.compile("<ms_playing_at>([0-9]+)</ms_playing_at>");'''
if old_constants not in s:
    raise SystemExit("constants marker not found")
s = s.replace(old_constants, new_constants, 1)

old_handler = '''        if (WakeAndPlayActivity.ACTION_PLAY.equals(action)) {
            routePlayback(context, action, videoId);
            return;
        }

        WakeAndPlayActivity.scheduleNext(context);
        routeScheduledRun(context);'''
new_handler = '''        if (WakeAndPlayActivity.ACTION_PLAY.equals(action)) {
            int attempt = intent.getIntExtra(EXTRA_PLAY_ATTEMPT, 0);
            PendingResult pending = goAsync();
            new Thread(() -> {
                try {
                    handlePlaybackCheck(context, videoId, attempt);
                } catch (Exception e) {
                    Log.e(TAG, "Playback confirmation check failed", e);
                } finally {
                    pending.finish();
                }
            }, "MorningSesamePlayCheck").start();
            return;
        }

        WakeAndPlayActivity.scheduleNext(context);
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit().putLong(KEY_RUN_STARTED, System.currentTimeMillis()).apply();
        routeScheduledRun(context);'''
if old_handler not in s:
    raise SystemExit("play handler marker not found")
s = s.replace(old_handler, new_handler, 1)

old_schedule = '''    private static void schedulePlay(Context context, String videoId) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        Intent intent = new Intent(context, AlarmReceiver.class)
                .setAction(WakeAndPlayActivity.ACTION_PLAY)
                .putExtra(WakeAndPlayActivity.EXTRA_VIDEO, videoId);
        PendingIntent pi = PendingIntent.getBroadcast(
                context, 702, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        long when = System.currentTimeMillis() + PLAY_AFTER_VERIFY_MS;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, pi);
        } else {
            am.setExact(AlarmManager.RTC_WAKEUP, when, pi);
        }
        Log.i(TAG, "Scheduled playback handoff for " + videoId);
    }'''
new_schedule = '''    private static void schedulePlay(Context context, String videoId) {
        schedulePlay(context, videoId, 0, PLAY_AFTER_VERIFY_MS);
    }

    private static void schedulePlay(Context context, String videoId, int attempt, long delayMs) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        Intent intent = new Intent(context, AlarmReceiver.class)
                .setAction(WakeAndPlayActivity.ACTION_PLAY)
                .putExtra(WakeAndPlayActivity.EXTRA_VIDEO, videoId)
                .putExtra(EXTRA_PLAY_ATTEMPT, attempt);
        PendingIntent pi = PendingIntent.getBroadcast(
                context, 702, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        long when = System.currentTimeMillis() + delayMs;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, pi);
        } else {
            am.setExact(AlarmManager.RTC_WAKEUP, when, pi);
        }
        Log.i(TAG, "Scheduled playback confirmation check for " + videoId
                + " attempt " + attempt);
    }

    private static void handlePlaybackCheck(Context context, String videoId, int attempt) {
        if (!isVideoId(videoId)) {
            Log.w(TAG, "Playback check ignored invalid video id");
            return;
        }
        if (isConfirmedPlaying(context, videoId)) {
            recordPlayed(context, videoId);
            Log.i(TAG, "Playback confirmed for " + videoId);
            return;
        }
        routePlayback(context, WakeAndPlayActivity.ACTION_PLAY, videoId);
        if (attempt < MAX_PLAY_RETRIES) {
            schedulePlay(context, videoId, attempt + 1, PLAY_RETRY_MS);
            Log.w(TAG, "Playback not confirmed; retrying " + videoId
                    + " attempt " + (attempt + 1));
        } else {
            Log.e(TAG, "Playback not confirmed after retries for " + videoId);
        }
    }

    private static boolean isConfirmedPlaying(Context context, String videoId) {
        try {
            String xml = fetch(DIAL_URL);
            if (!xml.contains("<yumi>morning-sesame</yumi>")) return false;
            Matcher playing = PLAYING_XML.matcher(xml);
            Matcher at = PLAYING_AT_XML.matcher(xml);
            if (!playing.find() || !at.find() || !videoId.equals(playing.group(1))) return false;
            long startedAt = Long.parseLong(at.group(1));
            long runStarted = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                    .getLong(KEY_RUN_STARTED, 0L);
            long now = System.currentTimeMillis();
            return runStarted > 0L && startedAt >= runStarted
                    && startedAt <= now + 5_000L && now - startedAt <= 120_000L;
        } catch (Exception e) {
            Log.w(TAG, "Playback confirmation unavailable: " + e);
            return false;
        }
    }

    private static void recordPlayed(Context context, String videoId) {
        SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        Set<String> played = new HashSet<>(
                prefs.getStringSet(KEY_PLAYED, new HashSet<>()));
        played.add(videoId);
        if (played.size() > 250) {
            played.clear();
            played.add(videoId);
        }
        prefs.edit()
             .putStringSet(KEY_PLAYED, played)
             .remove(KEY_PENDING)
             .remove(KEY_CANDIDATES)
             .remove(KEY_RUN_STARTED)
             .apply();
        Log.i(TAG, "Recorded confirmed played video " + videoId);
    }'''
if old_schedule not in s:
    raise SystemExit("schedulePlay marker not found")
s = s.replace(old_schedule, new_schedule, 1)

old_route_tail = '''        context.sendBroadcast(handoff);
        Log.i(TAG, "Alarm receiver routed " + action + " for " + videoId);
        if (WakeAndPlayActivity.ACTION_PLAY.equals(action)) {
            SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            Set<String> played = new HashSet<>(
                    prefs.getStringSet(KEY_PLAYED, new HashSet<>()));
            played.add(videoId);
            if (played.size() > 250) {
                played.clear();
                played.add(videoId);
            }
            prefs.edit()
                 .putStringSet(KEY_PLAYED, played)
                 .remove(KEY_PENDING)
                 .remove(KEY_CANDIDATES)
                 .apply();
            Log.i(TAG, "Recorded played video " + videoId);
        }
    }'''
new_route_tail = '''        context.sendBroadcast(handoff);
        Log.i(TAG, "Alarm receiver routed " + action + " for " + videoId);
    }'''
if old_route_tail not in s:
    raise SystemExit("route tail marker not found")
s = s.replace(old_route_tail, new_route_tail, 1)
p.write_text(s, encoding="utf-8")

p = root / "tools/morning_sesame_wake_helper/AndroidManifest.xml"
s = p.read_text(encoding="utf-8-sig")
if 'android:versionCode="4"' not in s:
    raise SystemExit("expected version 4 manifest not found")
s = s.replace('android:versionCode="4"', 'android:versionCode="5"', 1)
s = s.replace('android:versionName="4.0"', 'android:versionName="5.0"', 1)
p.write_text(s, encoding="utf-8")

print("patched playback confirmation and retry")
