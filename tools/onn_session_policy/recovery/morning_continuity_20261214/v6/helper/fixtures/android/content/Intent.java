package android.content; import java.util.*;
public class Intent { final Map<String,Object> m=new HashMap<>(); public String action; public Class<?> owner;
 public Intent(Intent i) {m.putAll(i.m); action=i.action; owner=i.owner;}
 public Intent(Context c,Class<?> k){owner=k;} public Intent setAction(String a){action=a; return this;}
 public Intent putExtra(String k,String v){m.put(k,v);return this;} public Intent putExtra(String k,long v){m.put(k,v);return this;}
 public long getLongExtra(String k,long d){Object v=m.get(k); return v instanceof Long?(Long)v:d;}
 public String getStringExtra(String k){Object v=m.get(k);return v instanceof String?(String)v:null;}
 }
