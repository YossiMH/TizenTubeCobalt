from pathlib import Path
p=Path(r'.\tools\morning_sesame_wake_helper\WakeAndPlayActivity.java')
s=p.read_text()
s=s.replace('import android.net.Uri;','import android.net.ConnectivityManager;\nimport android.net.Network;\nimport android.net.NetworkCapabilities;\nimport android.net.Uri;')
s=s.replace('                Log.i(TAG, "Prepared " + candidates.size() + " qualifying videos for account-progress selection");\n                runOnUiThread(this::beginDeferredSelection);', '                Log.i(TAG, "Prepared " + candidates.size() + " qualifying videos for account-progress selection");\n                waitForValidatedNetwork();\n                runOnUiThread(this::beginDeferredSelection);')
needle='    private Map<String, Integer> fetchCandidatesWithRetry() throws Exception {\n'
insert='''    private void waitForValidatedNetwork() throws Exception {
        ConnectivityManager cm = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
        if (cm == null) throw new IllegalStateException("Connectivity service unavailable");
        long deadline = System.currentTimeMillis() + 20_000L;
        do {
            Network network = cm.getActiveNetwork();
            NetworkCapabilities caps = network == null ? null : cm.getNetworkCapabilities(network);
            if (caps != null
                    && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                    && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) {
                Log.i(TAG, "Validated internet is ready for TizenSub+ warm-up");
                return;
            }
            Thread.sleep(1_000L);
        } while (System.currentTimeMillis() < deadline);
        throw new IllegalStateException("Validated internet did not return after TV wake");
    }

'''
if insert not in s:
    s=s.replace(needle, insert+needle)
p.write_text(s)

m=Path(r'.\tools\morning_sesame_wake_helper\AndroidManifest.xml')
ms=m.read_text()
ms=ms.replace('android:versionCode="3"\n    android:versionName="3.0"', 'android:versionCode="4"\n    android:versionName="4.0"')
if 'android.permission.ACCESS_NETWORK_STATE' not in ms:
    ms=ms.replace('<uses-permission android:name="android.permission.INTERNET" />', '<uses-permission android:name="android.permission.INTERNET" />\n    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />')
m.write_text(ms)
print('patched')
