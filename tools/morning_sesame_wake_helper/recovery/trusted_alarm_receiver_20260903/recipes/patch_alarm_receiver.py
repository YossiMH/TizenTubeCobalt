from pathlib import Path

p = Path(r".\tools\morning_sesame_wake_helper\WakeAndPlayActivity.java")
s = p.read_text(encoding="utf-8")

s = s.replace("import android.app.ActivityOptions;\n", "")
s = s.replace(
    '    private static final String EXTRA_VIDEO = "video_id";',
    '    static final String EXTRA_VIDEO = "video_id";'
)

old_phase = """        Intent intent = new Intent(this, WakeAndPlayActivity.class)
                .setAction(action)
                .putExtra(EXTRA_VIDEO, videoId);
        PendingIntent pi = alarmActivityPendingIntent(this, requestCode, intent);"""
new_phase = """        Intent intent = new Intent(this, AlarmReceiver.class)
                .setAction(action)
                .putExtra(EXTRA_VIDEO, videoId);
        PendingIntent pi = PendingIntent.getBroadcast(
                this, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);"""
s = s.replace(old_phase, new_phase)

old_run = """        Intent intent = new Intent(context, WakeAndPlayActivity.class).setAction(ACTION_RUN);
        PendingIntent pi = alarmActivityPendingIntent(context, REQ_RUN, intent);"""
new_run = """        Intent intent = new Intent(context, AlarmReceiver.class).setAction(ACTION_RUN);
        PendingIntent pi = PendingIntent.getBroadcast(
                context, REQ_RUN, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);"""
s = s.replace(old_run, new_run)

start = s.find("    private static PendingIntent alarmActivityPendingIntent(")
if start >= 0:
    end = s.find("    private static void setExact(", start)
    if end < 0:
        raise SystemExit("setExact after helper missing")
    s = s[:start] + s[end:]

p.write_text(s, encoding="utf-8", newline="\n")

m = Path(r".\tools\morning_sesame_wake_helper\AndroidManifest.xml")
ms = m.read_text(encoding="utf-8")
block = """        <receiver
            android:name=".AlarmReceiver"
            android:enabled="true"
            android:exported="false" />
"""
if 'android:name=".AlarmReceiver"' not in ms:
    needle = """        <receiver
            android:name=".BootReceiver\""""
    if needle not in ms:
        raise SystemExit("BootReceiver marker missing")
    ms = ms.replace(needle, block + needle)
m.write_text(ms, encoding="utf-8", newline="\n")
