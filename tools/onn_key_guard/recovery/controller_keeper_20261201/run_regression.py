#!/usr/bin/env python3
"""Host checks of the actual keeper source and exact manifest delta.

These are host contract checks. Only a real installed-device liveness test can
establish that Android dispatch, Termux permission and the supervisor work.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

from patch_manifest import patch_manifest, chunks, pool_strings

HERE=Path(__file__).resolve().parent
BASE_APK_SHA256="6d26fed0fd59a22a8a6216f5525ed04bf0013de32f78a1005da7471ef6c1fc1d"

STUBS={
    "android/content/Context.java": """package android.content;
public abstract class Context {
 public abstract Context getApplicationContext();
 public abstract int checkSelfPermission(String permission);
 public abstract ComponentName startForegroundService(Intent command);
 public final void startActivity(Intent command) { throw new AssertionError("activity launch"); }
 public final ComponentName startService(Intent command) { throw new AssertionError("non-foreground service"); }
}
""",
    "android/content/ComponentName.java": "package android.content; public final class ComponentName {}",
    "android/content/Intent.java": """package android.content;
import java.util.Map; import java.util.HashMap;
public final class Intent {
 public final String action; public String pkg,cls;
 public final Map<String,Object> extras = new HashMap<String,Object>();
 public Intent(String value) { action=value; }
 public Intent setClassName(String p,String c) { pkg=p; cls=c; return this; }
 public Intent putExtra(String k,String v) { extras.put(k,v); return this; }
 public Intent putExtra(String k,String[] v) { extras.put(k,v); return this; }
 public Intent putExtra(String k,boolean v) { extras.put(k,v); return this; }
}
""",
    "android/content/pm/PackageManager.java": "package android.content.pm; public final class PackageManager { public static final int PERMISSION_GRANTED=0; }",
    "android/os/SystemClock.java": "package android.os; public final class SystemClock { public static long now; public static long elapsedRealtime(){return now;} }",
    "android/util/Log.java": "package android.util; public final class Log { public static int logs; public static int i(String a,String b){logs++;return 0;} public static int w(String a,String b){logs++;return 0;} }",
    "dev/yossi/onnkeyguard/ControllerKeeperTest.java": """package dev.yossi.onnkeyguard;
import android.content.*; import android.os.SystemClock; import android.util.Log;
import java.util.Arrays;
public final class ControllerKeeperTest {
 static int checks;
 static void check(boolean value,String name) { checks++; if(!value)throw new AssertionError(name); }
 static final class Fake extends Context {
  Fake application; int calls; int permission; boolean fail; boolean nullResult; Intent command;
  public Context getApplicationContext(){return application==null?this:application;}
  public int checkSelfPermission(String p){check(p.equals("com.termux.permission.RUN_COMMAND"),"specific permission");return permission;}
  public ComponentName startForegroundService(Intent i){calls++; command=i;if(fail)throw new SecurityException("secret not for logs");return nullResult?null:new ComponentName();}
 }
 public static void main(String[] args) {
  ControllerKeeper.pulse(); ControllerKeeper.connect(null);
  Fake app=new Fake(),service=new Fake();service.application=app;
  ControllerKeeper.connect(service);
  check(app.calls==1 && service.calls==0,"application context only");
  Intent i=app.command; String root="/data/data/com.termux/files/home/onn-policy-20261110";
  check(i.action.equals("com.termux.RUN_COMMAND"),"fixed action");
  check(i.pkg.equals("com.termux") && i.cls.equals("com.termux.app.RunCommandService"),"explicit component");
  check(i.extras.size()==4,"only bounded extras");
  check(i.extras.get("com.termux.RUN_COMMAND_PATH").equals(root+"/venv/bin/python"),"fixed executable");
  check(i.extras.get("com.termux.RUN_COMMAND_WORKDIR").equals(root+"/controller"),"fixed workdir");
  check(i.extras.get("com.termux.RUN_COMMAND_BACKGROUND").equals(Boolean.TRUE),"no terminal UI");
  String[] expected={root+"/controller/supervision/supervise.py","--config",root+"/controller/supervision/service.json","ensure"};
  check(Arrays.equals((String[])i.extras.get("com.termux.RUN_COMMAND_ARGUMENTS"),expected),"fixed ensure argv, no shell or start");
  for(int n=0;n<1000;n++)ControllerKeeper.pulse();
  check(app.calls==1,"burst rate limited");
  SystemClock.now=59999;ControllerKeeper.pulse();check(app.calls==1,"minute lower boundary");
  SystemClock.now=60000;ControllerKeeper.pulse();check(app.calls==2,"minute recovery boundary");
  app.fail=true;SystemClock.now=120000;ControllerKeeper.pulse();check(app.calls==3,"failure caught without stopping caller");
  ControllerKeeper.pulse();check(app.calls==3,"failed dispatch rate limited");
  app.fail=false;app.permission=-1;SystemClock.now=180000;ControllerKeeper.pulse();
  check(app.calls==3,"missing permission never dispatches");
  int messages=Log.logs;ControllerKeeper.pulse();check(Log.logs==messages,"missing permission log rate limited");
  app.permission=0;SystemClock.now=240000;ControllerKeeper.pulse();check(app.calls==4,"permission restoration recovers");
  ((String[])app.command.extras.get("com.termux.RUN_COMMAND_ARGUMENTS"))[3]="start";
  SystemClock.now=300000;ControllerKeeper.pulse();
  check(Arrays.equals((String[])app.command.extras.get("com.termux.RUN_COMMAND_ARGUMENTS"),expected),"argv recreated from constants");
  SystemClock.now=1;ControllerKeeper.pulse();check(app.calls==6,"monotonic reset not permanent lockout");
  app.nullResult=true;SystemClock.now=60001;ControllerKeeper.pulse();check(app.calls==7,"missing service component safely handled");
  ControllerKeeper.pulse();check(app.calls==7,"unavailable component rate limited");
  System.out.println("keeper_contract_checks="+checks);
 }
}
"""
}


def run(args):
    base=args.base.read_bytes()
    if hashlib.sha256(base).hexdigest()!=BASE_APK_SHA256:
        raise ValueError("wrong_current_apk")
    with zipfile.ZipFile(args.base) as z: manifest=z.read("AndroidManifest.xml")
    changed,receipt=patch_manifest(manifest)
    before=chunks(manifest);after=chunks(changed)
    if len(after)!=len(before)+4:raise AssertionError("only two declaration pairs")
    p0=next(c for c in before if c[:2]==b"\x01\x00")
    p1=next(c for c in after if c[:2]==b"\x01\x00")
    if pool_strings(p1)!=pool_strings(p0)+["com.termux.permission.RUN_COMMAND","com.termux"]:
        raise AssertionError("only exact declared strings")
    try:patch_manifest(changed)
    except ValueError:pass
    else:raise AssertionError("double patch accepted")
    with tempfile.TemporaryDirectory(prefix="keeper-regression-") as temp:
        temp=Path(temp); files=[]
        for relative,source in STUBS.items():
            path=temp/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(source);files.append(str(path))
        files.append(str(HERE/"src/dev/yossi/onnkeyguard/ControllerKeeper.java"))
        subprocess.run([str(args.javac),"-source","8","-target","8","-d",str(temp/"classes"),*files],check=True,timeout=30)
        result=subprocess.run([str(args.java),"-cp",str(temp/"classes"),"dev.yossi.onnkeyguard.ControllerKeeperTest"],check=True,timeout=20,capture_output=True,text=True)
        if args.aapt2:
            candidate=temp/"manifest-readback.apk"
            with zipfile.ZipFile(args.base) as old,zipfile.ZipFile(candidate,"w") as new:
                for name in old.namelist():
                    if not name.startswith("META-INF/"):
                        new.writestr(name,changed if name=="AndroidManifest.xml" else old.read(name))
            xml=subprocess.run([str(args.aapt2),"dump","xmltree",str(candidate),"--file","AndroidManifest.xml"],check=True,timeout=20,capture_output=True,text=True).stdout
            if xml.count('="com.termux.permission.RUN_COMMAND"')!=1 or xml.count('="com.termux"')!=1:
                raise AssertionError("independent_aapt_manifest_readback")
            receipt["aapt2_readback_passed"]=True
    print(result.stdout.strip())
    print(json.dumps({"manifest_checks":"passed","manifest_delta":receipt,"scope":"host_contract_only"},indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base",type=Path,required=True)
    parser.add_argument("--javac",type=Path,required=True)
    parser.add_argument("--java",type=Path,default=Path("java"))
    parser.add_argument("--aapt2",type=Path)
    run(parser.parse_args())
