"""Exercise the actual cold clock/dispatch Java on a JVM with a virtual main looper.

These test doubles do NOT implement login, Android profiles, HDMI routing or
controller authority. The real controller's vetoes are tested in test_policy.
"""
import os
from pathlib import Path
import subprocess
import tempfile

MOCKS = {
    "android/content/Context.java": """package android.content;
public class Context {
 public static final String POWER_SERVICE="power", DISPLAY_SERVICE="display";
 public Context getApplicationContext(){return this;}
 public Object getSystemService(String s){return s.equals(POWER_SERVICE)
     ? new android.os.PowerManager() : new android.hardware.display.DisplayManager();}
}""",
    "android/os/PowerManager.java": """package android.os;
public class PowerManager {
 public static boolean awake;
 public boolean isInteractive(){return awake;}
}""",
    "android/hardware/display/DisplayManager.java": """package android.hardware.display;
public class DisplayManager {
 public android.view.Display getDisplay(int id){return new android.view.Display();}
}""",
    "android/view/Display.java": """package android.view;
public class Display {
 public static final int STATE_ON=2,DEFAULT_DISPLAY=0;
 public static int state;
 public int getState(){return state;}
}""",
    "android/os/SystemClock.java": """package android.os;
public class SystemClock {
 public static long now,skew;
 public static long elapsedRealtime(){return now;}
}""",
    "android/os/Looper.java": """package android.os;
public class Looper {public static Looper getMainLooper(){return null;}}""",
    "android/os/Handler.java": """package android.os;
public class Handler {
 public Handler(Looper l){}
 public static Runnable next;
 public static boolean blocked;
 public static long due;
 public boolean postDelayed(Runnable r,long wait){
  if(blocked)return false;
  if(next!=null||wait<=0)throw new AssertionError("double post");
  due=SystemClock.now+wait;next=r;return true;
 }
}""",
    "Harness.java": """package dev.yossi.morningsesame;
import android.content.Context;
import android.os.*;
import android.view.Display;

class System {
 static long currentTimeMillis(){return 1000000+SystemClock.now+SystemClock.skew;}
}
class RunCoordinator {
 static long deadline,stall; static boolean live;
 static String begin(Context c,String src){live=true;deadline=System.currentTimeMillis()+300000;return "one";}
 static boolean isActive(Context c,String id){return live;}
 static boolean checkpoint(Context c,String id){SystemClock.now+=stall;return live;}
 static long startupDeadlineWall(Context c,String id){return deadline;}
 static void finish(Context c,String id,String state,String reason){
  if(!live||!"cancelled".equals(state))throw new AssertionError("stale finish");
  live=false;
 }
}
class StartupAuthenticationCoordinator {
 static int calls; static long when,until; static boolean reject;
 static void request(Context c,String id,Runnable yes,Runnable end){
  if(++calls!=1||!RunCoordinator.live)throw new AssertionError("extra request");
  when=SystemClock.now;until=when+5000;
  if(!reject)yes.run();
  end.run();
 }
}
public class Harness {
 static int accepted,done,cases;
 static Context c=new Context();
 static void setup(boolean warm){
  accepted=done=0;SystemClock.now=SystemClock.skew=RunCoordinator.stall=0;
  PowerManager.awake=warm; Display.state=2;
  Handler.next=null;Handler.blocked=false;
  StartupAuthenticationCoordinator.calls=0;StartupAuthenticationCoordinator.reject=false;
  ColdWakeDispatch.begin(c,"scheduled");
 }
 static void send(){
  PowerManager.awake=true;
  ColdWakeDispatch.request(c,"one",()->accepted++,()->done++);
 }
 static void drive(){int n=0;while(Handler.next!=null){
  if(++n>40)throw new AssertionError("unbounded polling");
  tick(Handler.due);
 }}
 static void tick(long at){
  SystemClock.now=at;Runnable r=Handler.next;Handler.next=null;r.run();
 }
 static void expect(int n,int yes){
  if(n!=StartupAuthenticationCoordinator.calls||yes!=accepted||done!=1||Handler.next!=null||
     RunCoordinator.deadline!=1300000)throw new AssertionError("case "+cases);
  cases++;
 }
 public static void main(String[] args){
  setup(true);send();expect(1,1);
  if(StartupAuthenticationCoordinator.when!=0)throw new AssertionError("warm delayed");
  setup(false);send();Runnable stale=Handler.next; drive();stale.run();expect(1,1);
  if(StartupAuthenticationCoordinator.when!=2400||StartupAuthenticationCoordinator.until!=7400)
   throw new AssertionError("clock reset");
  setup(false);send(); RunCoordinator.live=false; drive();expect(0,0);
  setup(false);send(); PowerManager.awake=false; drive();expect(0,0);
  setup(false);send();Display.state=0;drive();expect(0,0);
  setup(false);send(); Display.state=0;tick(2250);Display.state=2;tick(2399);drive();expect(1,1);
  if(StartupAuthenticationCoordinator.when<2699)throw new AssertionError("bounce");
  setup(false);send();Display.state=0;tick(2200);Display.state=2;tick(2600);drive();expect(0,0);
  setup(false);send();tick(2801);expect(0,0);
  setup(false);send();tick(3200);expect(0,0);
  setup(false);send();RunCoordinator.stall=501;drive();expect(0,0);
  setup(false);send();SystemClock.skew=410;drive();expect(0,0);
  setup(false);send();SystemClock.skew=-4000;drive();expect(0,0);
  setup(false);Handler.blocked=true;send();expect(0,0);
  setup(false);send();StartupAuthenticationCoordinator.reject=true;drive();expect(1,0);
  setup(false);SystemClock.now=9700;send();expect(0,0);
  setup(false);SystemClock.now=100;send();tick(2800);expect(1,1);
  if(StartupAuthenticationCoordinator.until!=7800)throw new AssertionError("late grant extended");
  java.lang.System.out.println(cases+" deterministic cold/warm dispatch cases passed");
 }
}""",
}


def run():
    with tempfile.TemporaryDirectory() as temp:
        d = Path(temp)
        for name, content in MOCKS.items():
            path = d / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        target = Path(__file__).with_name("ColdWakeDispatch.java")
        subprocess.run([os.environ.get("ONN_JAVAC", "javac"), "-J-XX:ActiveProcessorCount=1",
                        "-d", str(d), str(target), *[str(d / name) for name in MOCKS]], check=True)
        subprocess.run([os.environ.get("ONN_JAVA", "java"), "-XX:ActiveProcessorCount=1",
                        "-cp", str(d), "dev.yossi.morningsesame.Harness"], check=True)


if __name__ == "__main__":
    run()
