.class public final Ldev/yossi/onnkeyguard/RuntimeVerifyArt;
.super Ljava/lang/Object;

.method public static main([Ljava/lang/String;)V
  .locals 7
  const-string v0, "dev.yossi.onnkeyguard.PolicyRuntime"
  invoke-static {v0}, Ljava/lang/Class;->forName(Ljava/lang/String;)Ljava/lang/Class;
  move-result-object v0
  const-string v1, "object"
  const/4 v2, 0x1
  new-array v3, v2, [Ljava/lang/Class;
  const-class v4, [Ljava/lang/Object;
  const/4 v5, 0x0
  aput-object v4, v3, v5
  invoke-virtual {v0, v1, v3}, Ljava/lang/Class;->getDeclaredMethod(Ljava/lang/String;[Ljava/lang/Class;)Ljava/lang/reflect/Method;
  move-result-object v0
  invoke-virtual {v0, v2}, Ljava/lang/reflect/Method;->setAccessible(Z)V
  new-array v1, v2, [Ljava/lang/Object;
  const/4 v6, 0x2
  new-array v3, v6, [Ljava/lang/Object;
  const-string v4, "scope"
  aput-object v4, v3, v5
  const-string v4, "isolated_class_initialization"
  aput-object v4, v3, v2
  aput-object v3, v1, v5
  const/4 v2, 0x0
  invoke-virtual {v0, v2, v1}, Ljava/lang/reflect/Method;->invoke(Ljava/lang/Object;[Ljava/lang/Object;)Ljava/lang/Object;
  move-result-object v0
  sget-object v1, Ljava/lang/System;->out:Ljava/io/PrintStream;
  invoke-virtual {v1, v0}, Ljava/io/PrintStream;->println(Ljava/lang/Object;)V
  return-void
.end method
