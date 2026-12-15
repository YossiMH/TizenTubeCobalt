package dev.yossi.morningsesame;
import android.content.*; import android.os.SystemClock; import java.util.*;
class AlarmReceiver {}
class WakeAndPlayActivity { static final String ACTION_VERIFY="private-verify"; }
class RunCoordinator {
 static final String EXTRA_RUN="run_generation";
 static final Storage S=new Storage();
 static boolean active=true;
 static SharedPreferences prefs(Context c){return S;}
 static boolean isActive(Context c,String run){return active && run!=null && run.equals(S.getString("startup_fence_run",""));}
 static void acceptStartupFence(Context c,Intent i) {
  long n=i.getLongExtra("sample_wall_ms",0L); String state=S.getString("startup_fence_state","");
  if (state.equals("cancelled")||state.equals("completed")||state.equals("expired")
      ||n<=S.getLong("startup_fence_sample_wall",-1L))return;
  S.edit().putString("startup_fence_state",i.getStringExtra("state")).putLong("startup_fence_sample_wall",n)
    .putLong("startup_fence_received_elapsed",SystemClock.elapsedRealtime()).commit();
 }
}
class Storage implements SharedPreferences {
 final Map<String,Object> m=new HashMap<>();
 public String getString(String k,String d){Object o=m.get(k); return o instanceof String?(String)o:d;}
 public long getLong(String k,long d){Object o=m.get(k);return o instanceof Long?(Long)o:d;}
 public Editor edit(){return new Editor(){final Map<String,Object> changes=new HashMap<>();
  public Editor putString(String k,String v){changes.put(k,v);return this;}
  public Editor putLong(String k,long v){changes.put(k,v);return this;}
  public Editor remove(String k){changes.put(k,null);return this;}
  public boolean commit(){for(Map.Entry<String,Object> e:changes.entrySet())if(e.getValue()!=null)m.put(e.getKey(),e.getValue());else m.remove(e.getKey()); return true;}
 };}
}
public final class StartupRebindTest {
 static final String R="signed-run-1", ROUTE="startup_fence_run", STATE="startup_fence_state", SAMPLE="startup_fence_sample_wall", END="startup_fence_deadline_wall", ARRIVAL="startup_fence_received_elapsed";
 static long now, deadline; static int count; static Context c;
 static void eq(Object a,Object b){++count;if(!Objects.equals(a,b))throw new AssertionError(count+": "+a+" vs "+b);}
 static void reset(){
  c=new Context();now=System.currentTimeMillis();deadline=now+60000L;
  RunCoordinator.S.m.clear();RunCoordinator.active=true;SystemClock.elapsed=1000L;
  RunCoordinator.S.edit().putString(ROUTE,R).putString(STATE,"live").putLong(SAMPLE,now-1)
      .putLong(END,deadline).putLong(ARRIVAL,SystemClock.elapsed).commit();
 }
 static Intent msg(String state,String run,long sample,long end){
  return new Intent(c,AlarmReceiver.class).putExtra("state",state).putExtra("run_generation",run)
    .putExtra("sample_wall_ms",sample).putExtra("expires_at_ms",end);
 }
 static void receive(String state,long seq){eq(true,StartupRebindHandoff.distinctAuthorizedFence(c,msg(state,R,now+seq,deadline)));}
 static void status(String s){eq(s,RunCoordinator.S.getString(STATE,""));}
 public static void main(String[] args){
  reset();
  eq(false,StartupRebindHandoff.keepsDeniedWorkPending(c,R));
  receive("controller_gap_eligible",0); status("live");
  SystemClock.elapsed+=3500; // Native controller died; the old helper lease already expired.
  eq(true,StartupRebindHandoff.keepsDeniedWorkPending(c,R));
  eq(true,StartupRebindHandoff.holdsSelectionForSignedHistory(c,R,false));
  receive("controller_gap_quarantine",1); status("pending");
  // Actual central method still returns false; its narrow guard suppresses only finalize.
  eq(true,StartupRebindHandoff.keepsDeniedWorkPending(c,R));
  eq(true,StartupRebindHandoff.holdsSelectionForSignedHistory(c,R,false));
  eq(true,StartupRebindHandoff.holdsSelectionForSignedHistory(c,R,true));
  eq(0,c.sent.size());
  receive("controller_gap_history_ready",2); status("live");
  eq(1,c.sent.size());eq("private-verify",c.sent.get(0).action);eq(R,c.sent.get(0).getStringExtra("run_generation"));
  eq(false,StartupRebindHandoff.holdsSelectionForSignedHistory(c,R,false)); // fresh live claim
  eq(true,StartupRebindHandoff.holdsSelectionForSignedHistory(c,R,false));  // no second selection
  receive("controller_gap_history_ready",3); eq(1,c.sent.size());
  reset();receive("controller_gap_eligible",0);receive("controller_gap_quarantine",1);
  RunCoordinator.S.edit().putString(STATE,"cancelled").commit();RunCoordinator.active=false;
  receive("controller_gap_history_ready",2);status("cancelled");
  eq(false,StartupRebindHandoff.keepsDeniedWorkPending(c,R));eq(0,c.sent.size());
  reset();eq(true,StartupRebindHandoff.distinctAuthorizedFence(c,msg("controller_gap_eligible","wrong-run",now,deadline)));
  eq(false,StartupRebindHandoff.keepsDeniedWorkPending(c,R));
  eq(true,StartupRebindHandoff.distinctAuthorizedFence(c,msg("controller_gap_history_ready",R,now+1,deadline+1)));
  eq(0,c.sent.size());status("live");
  eq(false,StartupRebindHandoff.distinctAuthorizedFence(c,msg("cancelled",R,now+2,deadline)));
  System.out.println("Helper signature-bound fence transition fixture assertions passed: "+count);
 }
}
