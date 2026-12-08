from pathlib import Path
p=Path(r".\tools\morning_sesame_wake_helper\WakeAndPlayActivity.java")
s=p.read_text(encoding="utf-8")
if "import android.app.ActivityOptions;" not in s:
    s=s.replace("import android.app.Activity;\nimport android.app.AlarmManager;", "import android.app.Activity;\nimport android.app.ActivityOptions;\nimport android.app.AlarmManager;")
old1="""        PendingIntent pi = PendingIntent.getActivity(
                this, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        setExact(am, System.currentTimeMillis() + delayMs, pi);"""
new1="""        PendingIntent pi = alarmActivityPendingIntent(this, requestCode, intent);
        setExact(am, System.currentTimeMillis() + delayMs, pi);"""
if old1 in s: s=s.replace(old1,new1)
old2="""        PendingIntent pi = PendingIntent.getActivity(
                context, REQ_RUN, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        am.cancel(pi);"""
new2="""        PendingIntent pi = alarmActivityPendingIntent(context, REQ_RUN, intent);
        am.cancel(pi);"""
if old2 in s: s=s.replace(old2,new2)
marker="""    private static void setExact(AlarmManager am, long whenMillis, PendingIntent pi) {"""
helper="""    private static PendingIntent alarmActivityPendingIntent(
            Context context, int requestCode, Intent intent) {
        Bundle options = null;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            ActivityOptions activityOptions = ActivityOptions.makeBasic();
            activityOptions.setPendingIntentCreatorBackgroundActivityStartMode(
                    ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED);
            options = activityOptions.toBundle();
        }
        return PendingIntent.getActivity(
                context, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE,
                options);
    }

"""
if "alarmActivityPendingIntent(" not in s[s.find("private static void setExact")-600:s.find("private static void setExact")]:
    if marker not in s: raise SystemExit("marker missing")
    s=s.replace(marker,helper+marker)
p.write_text(s, encoding="utf-8", newline="\n")
