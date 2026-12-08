from pathlib import Path

p=Path(r'.\tools\morning_sesame_wake_helper\AlarmReceiver.java')
s=p.read_text(encoding='utf-8-sig')
s=s.replace('import android.app.ActivityOptions;\n','').replace('import android.app.PendingIntent;\n','').replace('import android.os.Bundle;\n','')
old="""        Intent launch = new Intent(context, WakeAndPlayActivity.class)
                .setAction(action)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);

        Bundle creatorOptions = null;
        Bundle senderOptions = null;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            ActivityOptions creator = ActivityOptions.makeBasic();
            creator.setPendingIntentCreatorBackgroundActivityStartMode(
                    ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED);
            creatorOptions = creator.toBundle();

            ActivityOptions sender = ActivityOptions.makeBasic();
            sender.setPendingIntentBackgroundActivityStartMode(
                    ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED);
            senderOptions = sender.toBundle();
        }

        PendingIntent activity = PendingIntent.getActivity(
                context, 800, launch,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE,
                creatorOptions);
        try {
            activity.send(context, 0, null, null, null, null, senderOptions);
            Log.i(TAG, \"Alarm receiver launched \" + action);
        } catch (PendingIntent.CanceledException e) {
            Log.e(TAG, \"Alarm receiver launch failed for \" + action, e);
        }
"""
new="""        routeScheduledRun(context);
"""
if old not in s:
    raise SystemExit('old AlarmReceiver activity-launch block not found')
s=s.replace(old,new)
marker='    private static void selectAndVerify(Context context) throws Exception {\n'
insert="""    private static void routeScheduledRun(Context context) {
        Intent handoff = new Intent(\"dev.yossi.onnkeyguard.MORNING_RUN\")
                .setClassName(\"dev.yossi.onnkeyguard\",
                        \"dev.yossi.onnkeyguard.MorningPlaybackReceiver\");
        context.sendBroadcast(handoff);
        Log.i(TAG, \"Alarm receiver routed scheduled run through Onn Key Guard\");
    }

"""
if marker not in s:
    raise SystemExit('AlarmReceiver marker not found')
s=s.replace(marker,insert+marker)
p.write_text(s,encoding='utf-8')

p=Path(r'.\tools\onn_key_guard\src\dev\yossi\onnkeyguard\MorningPlaybackReceiver.java')
s=p.read_text(encoding='utf-8-sig')
s=s.replace('    public static final String ACTION_PLAY = \"dev.yossi.onnkeyguard.MORNING_PLAY\";\n',
            '    public static final String ACTION_PLAY = \"dev.yossi.onnkeyguard.MORNING_PLAY\";\n'
            '    public static final String ACTION_RUN = \"dev.yossi.onnkeyguard.MORNING_RUN\";\n')
s=s.replace('    private static final String TARGET_ACTIVITY = \"dev.cobalt.app.MainActivity\";\n',
            '    private static final String TARGET_ACTIVITY = \"dev.cobalt.app.MainActivity\";\n'
            '    private static final String MORNING_PACKAGE = \"dev.yossi.morningsesame\";\n'
            '    private static final String MORNING_ACTIVITY = \"dev.yossi.morningsesame.WakeAndPlayActivity\";\n'
            '    private static final String MORNING_RUN_ACTION = \"dev.yossi.morningsesame.RUN\";\n')
old='    @Override public void onReceive(Context context, Intent intent) {\n        if (intent == null || !ACTION_PLAY.equals(intent.getAction())) return;\n        String videoId = intent.getStringExtra(EXTRA_VIDEO);\n'
new="""    @Override public void onReceive(Context context, Intent intent) {
        if (intent == null) return;
        String action = intent.getAction();
        if (ACTION_RUN.equals(action)) {
            Intent run = new Intent(MORNING_RUN_ACTION);
            run.setClassName(MORNING_PACKAGE, MORNING_ACTIVITY);
            run.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            try {
                context.startActivity(run);
                Log.i(TAG, \"Morning scheduled run handoff requested\");
            } catch (Exception e) {
                Log.e(TAG, \"Morning scheduled run handoff failed\", e);
            }
            return;
        }
        if (!ACTION_PLAY.equals(action)) return;
        String videoId = intent.getStringExtra(EXTRA_VIDEO);
"""
if old not in s:
    raise SystemExit('KeyGuard receiver entry block not found')
s=s.replace(old,new)
p.write_text(s,encoding='utf-8')
print('patched')
