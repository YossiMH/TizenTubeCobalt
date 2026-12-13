"""Check the unregistered Play Once preview boundary with JVM-only stubs.

Nothing here connects to a TV or phone or issues approval. Compile the real
ReviewPhone.java separately with android.jar; these are not Android platform
tests. Run this file with a JDK available as javac/java or ONN_JAVAC/ONN_JAVA.
"""
import os
from pathlib import Path
import subprocess
import tempfile


STUBS = {
    "android/content/ClipData.java": """package android.content;
public final class ClipData {
    public static final class Item {
        public Object uri, intent;
        public CharSequence text;
        public Item(String value) { text = value; }
        public Object getUri() { return uri; }
        public Object getIntent() { return intent; }
        public CharSequence getText() { return text; }
    }
    public Item[] items;
    public ClipData(Item... entries) { items = entries; }
    public int getItemCount() { return items.length; }
    public Item getItemAt(int i) { return items[i]; }
}
""",
    "android/content/Intent.java": """package android.content;
public final class Intent {
    public static final String ACTION_SEND="android.intent.action.SEND",
        EXTRA_TEXT="text", EXTRA_STREAM="stream", EXTRA_INTENT="nested";
    public String action=ACTION_SEND, type="text/plain", text, extra;
    public Object data, selector;
    public ClipData clip;
    public boolean fail;
    public Intent(String value) { text = value; }
    public String getAction() { return action; }
    public String getType() { return type; }
    public Object getData() { return data; }
    public Object getSelector() { return selector; }
    public boolean hasExtra(String name) { return name.equals(extra); }
    public String getStringExtra(String name) {
        if (fail) throw new IllegalArgumentException("unreadable");
        if (!EXTRA_TEXT.equals(name)) throw new AssertionError("unexpected extra");
        return text;
    }
    public ClipData getClipData() { return clip; }
}
""",
    "CheckPreview.java": r"""package dev.yossi.parentplay;
import android.content.Intent;
import android.content.ClipData;
import android.content.ClipData.Item;
import java.security.PrivateKey;

public final class CheckPreview implements VisibleShare.LocalPhone, ShareOnce.Clock {
    private static final String ID = "One_video-1";
    private static final String URL = "https://youtu.be/" + ID + "?si=discard";
    private boolean permitted=true;
    private int checks;
    public long elapsedMillis() { return 9; }
    public long pairingEpoch() { return 1; }
    public String pairedBox() { return "paired-room"; }
    public boolean localConfirmationAllowed() { return permitted; }
    public PrivateKey approvedKey() { throw new AssertionError("preview must not sign"); }

    void verify(Intent intent, boolean valid) {
        checks++;
        VisibleShare p=ReviewPhone.preview(intent,this,this);
        if ((p!=null)!=valid || valid && (!ID.equals(p.video) ||
                !p.description().contains("https://youtu.be/"+ID) ||
                p.description().contains("discard") || p.description().contains("list=")))
            throw new AssertionError("case "+checks);
        if(p!=null)p.cancel();
    }
    void run() {
        verify(null,false);
        verify(new Intent(URL),true);
        for (String path: new String[]{"watch?v=" + ID + "&list=discard","shorts/"+ID,"live/"+ID})
            verify(new Intent("https://www.youtube.com/"+path),true);
        Intent i=new Intent(URL);
        Item mirror=new Item(URL); i.clip=new ClipData(mirror); verify(i,true);
        mirror.text=new StringBuilder(URL); verify(i,true);
        i.clip=new ClipData(mirror,mirror); verify(i,false);
        i.clip=new ClipData(); verify(i,false);
        i.clip=new ClipData((Item)null); verify(i,false);
        i.clip=new ClipData(new Item(null)); verify(i,false);
        i.clip=new ClipData(new Item(URL+"x")); verify(i,false);
        i.clip=new ClipData(mirror); mirror.uri=new Object(); verify(i,false);
        mirror.uri=null; mirror.intent=new Object(); verify(i,false);
        i=new Intent(URL); i.action="android.intent.action.VIEW"; verify(i,false);
        i=new Intent(URL); i.action="android.intent.action.SEND_MULTIPLE"; verify(i,false);
        i=new Intent(URL); i.type="video/mp4"; verify(i,false);
        i=new Intent(URL); i.extra=Intent.EXTRA_STREAM; verify(i,false);
        i=new Intent(URL); i.extra=Intent.EXTRA_INTENT; verify(i,false);
        i=new Intent(URL); i.data=new Object(); verify(i,false);
        i=new Intent(URL); i.selector=new Object(); verify(i,false);
        i=new Intent(URL); i.fail=true; verify(i,false);
        verify(new Intent(null),false);
        verify(new Intent(URL+"\n"+URL),false);
        verify(new Intent("https://www.youtube.com/playlist?list=discard"),false);
        permitted=false; verify(new Intent(URL),false);
        System.out.println("PASS "+checks+" simulated Share preview cases, no approvals");
    }
    public static void main(String[] args) { new CheckPreview().run(); }
}
""",
}


def run():
    root = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="preview-") as temp:
        target = Path(temp)
        for path, text in STUBS.items():
            dest = target / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
        real = [root / name for name in ("ShareOnce.java", "VisibleShare.java", "ReviewPhone.java")]
        subprocess.run([os.getenv("ONN_JAVAC", "javac"), "-J-XX:ActiveProcessorCount=1",
                        "-Xlint:all", "-Werror", "-d", str(target), *map(str,real),
                        *(str(target / p) for p in STUBS)], check=True)
        subprocess.run([os.getenv("ONN_JAVA", "java"), "-XX:ActiveProcessorCount=1",
                        "-cp", str(target), "dev.yossi.parentplay.CheckPreview"], check=True)


if __name__ == "__main__":
    run()
