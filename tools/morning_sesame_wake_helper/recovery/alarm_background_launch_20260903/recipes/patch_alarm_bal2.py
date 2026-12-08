from pathlib import Path
p=Path(r".\tools\morning_sesame_wake_helper\WakeAndPlayActivity.java")
s=p.read_text(encoding="utf-8")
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
if "private static PendingIntent alarmActivityPendingIntent(" not in s:
    if marker not in s: raise SystemExit("marker missing")
    s=s.replace(marker, helper+marker)
p.write_text(s, encoding="utf-8", newline="\n")
