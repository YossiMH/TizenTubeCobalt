package android.content; import java.util.*; public class Context {
 public final java.util.List<Intent> sent=new java.util.ArrayList<>();
 public void sendBroadcast(Intent i){sent.add(i);}
 }
