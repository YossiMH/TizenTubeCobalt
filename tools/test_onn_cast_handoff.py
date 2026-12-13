"""Offline Cast handoff probe, not a sender, receiver, or real-device test.

Exercise the production Android Activity against test doubles. An ordinary
launch containing just a video must never carry an inferred parent grant.
Use the offline pairing fixture solely as an independent identity oracle:
no key, signature, or synthetic grant is passed through the Cast intent.
"""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
STUBS = {
    "android/app/Activity.java": """package android.app;
import android.content.Intent;
public class Activity {
    public Intent input, output;
    public boolean done;
    public static final String POWER_SERVICE="power";
    public Object getSystemService(String n) {return null;}
    protected void onCreate(android.os.Bundle b) {}
    public Intent getIntent(){return input;}
    public void startActivity(Intent i){if(output!=null)throw new AssertionError();output=i;}
    public void finish(){done=true;}
}""",
    "android/content/Intent.java": """package android.content;
import android.os.Bundle;
import android.net.Uri;
public class Intent {
    public static final String ACTION_VIEW="view", ACTION_MAIN="main";
    public static final int FLAG_ACTIVITY_NEW_TASK=1,FLAG_ACTIVITY_CLEAR_TOP=2,FLAG_ACTIVITY_SINGLE_TOP=4;
    public String pkg,cls,act;
    public Uri value;
    public Bundle extras;
    public void setClassName(String p,String c){pkg=p;cls=c;}
    public String getAction(){return act;}
    public Uri getData(){return value;}
    public Bundle getExtras(){return extras;}
    public void setAction(String a){act=a;}
    public void setData(Uri u){value=u;}
    public void putExtras(Bundle b){extras=b;}
    public void addFlags(int f){}
}""",
    "android/net/Uri.java": """package android.net;
public class Uri {
    private final java.net.URI url;
    public Uri(String u){url=java.net.URI.create(u);}
    public String getScheme(){return url.getScheme();}
    public String getHost(){return url.getHost();}
    public String toString(){return url.toString();}
}""",
    "android/os/Bundle.java": "package android.os; public class Bundle {}",
    "android/os/PowerManager.java": """package android.os;
public class PowerManager {
    public static final int SCREEN_BRIGHT_WAKE_LOCK=1,ACQUIRE_CAUSES_WAKEUP=2;
    public boolean isInteractive(){return true;}
    public static class WakeLock{public void acquire(long ms){}}
    public WakeLock newWakeLock(int f,String n){return new WakeLock();}
}""",
    "android/util/Log.java": """package android.util;
public class Log {
    public static void w(String t,String s,Throwable... e){}
    public static void e(String t,String s,Throwable... e){}
    public static void i(String t,String s){}
}""",
    "PairFixture.java": """package dev.yossi.parentplay;
import java.security.*;
import java.security.spec.ECGenParameterSpec;
public class PairFixture implements ShareOnce.Policy {
    public boolean allowedNow(){return true;}
    public long epoch(){return 1;}
    public static void establish(String video) throws Exception {
        String tv="cast-test";
        KeyPairGenerator gen=KeyPairGenerator.getInstance("EC");
        gen.initialize(new ECGenParameterSpec("secp256r1"));
        KeyPair enrolled=gen.generateKeyPair(), guest=gen.generateKeyPair();
        for(KeyPair sender:new KeyPair[]{enrolled,guest}){
            ShareOnce fixture=new ShareOnce(enrolled.getPublic(),tv,()->1000,new PairFixture());
            byte[] proof=ShareOnce.approvedProof(sender.getPrivate(),tv,video,fixture.challenge(video));
            if(fixture.accept(video,proof)!=(sender==enrolled))throw new AssertionError("bad test oracle");
        }
    }
}""",
    "Harness.java": """package dev.yossi.onnkeyguard;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import dev.yossi.parentplay.PairFixture;
public class Harness {
    static final String CAST="com.google.android.gms.cast.tv.action.LAUNCH";
    static Intent launch(String action,String url,Bundle extras){
        CastLaunchActivity activity=new CastLaunchActivity();
        activity.input=new Intent();activity.input.setAction(action);
        if(url!=null)activity.input.setData(new Uri(url));
        if(extras!=null)activity.input.putExtras(extras);
        activity.onCreate(null);
        if(!activity.done)throw new AssertionError("activity not closed");
        return activity.output;
    }
    static void check(boolean value){if(!value)throw new AssertionError();}
    public static void main(String[] ignored) throws Exception {
        String video="One_video-1";
        PairFixture.establish(video);
        String url="https://www.youtube.com/watch?v="+video;
        // Two distinct senders can produce the same documented URL-only input.
        Intent parent=launch(CAST,url,null),guest=launch(CAST,url,null);
        for(Intent out:new Intent[]{parent,guest}){
            check(out!=null && "io.gh.yossim.tizentube.cobalt".equals(out.pkg));
            check("dev.cobalt.app.MainActivity".equals(out.cls));
            check(Intent.ACTION_VIEW.equals(out.act) && url.equals(out.value.toString()));
            check(out.extras==null);
            System.out.println(out.value);
        }
        Bundle data=new Bundle();
        Intent home=launch(CAST,null,data);
        check(home.value==null && Intent.ACTION_MAIN.equals(home.act) && home.extras==data);
        check(launch(CAST,"https://example.invalid/watch?v="+video,null)==null);
        check(launch(Intent.ACTION_VIEW,url,null)==null);
    }
}""",
}

PLAYER_CHECK = """
const assert=require('assert'), mod=require('./x.js');
const videos=process.argv.slice(1).map(value=>new URL(value).searchParams.get('v'));
assert.deepStrictEqual(videos,['One_video-1','One_video-1']);
Object.assign(mod.state,{ready:true,loggedIn:true});
const reply=v=>mod.blockPlayerResponse({videoDetails:{videoId:v},streamingData:{formats:[1]}});
for (const id of videos) {
  const r=reply(id);
  assert.strictEqual(r.playabilityStatus.status,'ERROR');
  assert.strictEqual(r.streamingData,undefined);
}
assert.strictEqual(mod.state.liked.size,0);
mod.state.liked.add(videos[0]);
assert.ok(reply(videos[0]).streamingData);
console.log('Controlled Cast: distinct fixture identities; identical URL-only handoff; both restricted; liked control playable.');
"""


def test_cast_handoff():
    with tempfile.TemporaryDirectory(prefix="cast-probe-") as path:
        root = Path(path)
        for name, source in STUBS.items():
            target = root/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")
        native = ROOT/"tools/onn_key_guard/src/dev/yossi/onnkeyguard/CastLaunchActivity.java"
        fixture = ROOT/"tools/onn_parent_share/prototype/ShareOnce.java"
        java = ["java", "-XX:ActiveProcessorCount=1", "-Xmx128m"]
        subprocess.run([*java, "-m", "jdk.compiler/com.sun.tools.javac.Main",
                        "-d", path, *root.rglob("*.java"), native, fixture], check=True, timeout=30)
        urls = subprocess.check_output([*java, "-cp", path, "dev.yossi.onnkeyguard.Harness"],
                                       text=True, timeout=15).splitlines()
        subprocess.run(["node", "-e", PLAYER_CHECK, *urls], cwd=ROOT, check=True, timeout=15)


if __name__ == "__main__":
    test_cast_handoff()
