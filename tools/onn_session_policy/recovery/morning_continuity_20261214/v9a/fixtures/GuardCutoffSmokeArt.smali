.class public final Ldev/yossi/onnkeyguard/GuardCutoffSmokeArt;
.super Landroid/accessibilityservice/AccessibilityService;
.implements Ldev/yossi/onnkeyguard/MorningSafetyPolicy$CalendarGate;
.implements Ldev/yossi/onnkeyguard/MorningGuardSession$Events;

.method public constructor <init>()V
 .registers 1
 invoke-direct {p0}, Landroid/accessibilityservice/AccessibilityService;-><init>()V
 return-void
.end method

# The isolated service instance is not bound to Android; do not acquire any
# accessibility manager or synthesize any coverage for this window-only test.
.method public getSystemServiceName(Ljava/lang/Class;)Ljava/lang/String;
 .registers 3
 const/4 v0, 0x0
 return-object v0
.end method

.method public onAccessibilityEvent(Landroid/view/accessibility/AccessibilityEvent;)V
 .registers 2
 return-void
.end method

.method public onInterrupt()V
 .registers 1
 return-void
.end method

.method public protectedMorning(Ljava/time/LocalDate;)Z
 .registers 3
 const/4 v0, 0x1
 return v0
.end method

.method public onRealPairedControl(Ljava/lang/String;Z)V
 .registers 5
 new-instance v0, Ljava/lang/AssertionError;
 const-string v1, "The time-only cutoff fixture never supplies human input."
 invoke-direct {v0, v1}, Ljava/lang/AssertionError;-><init>(Ljava/lang/Object;)V
 throw v0
.end method

.method private static require(ZLjava/lang/String;)V
 .locals 1
 if-nez p0, :ok
 new-instance v0, Ljava/lang/AssertionError;
 invoke-direct {v0, p1}, Ljava/lang/AssertionError;-><init>(Ljava/lang/Object;)V
 throw v0
 :ok
 return-void
.end method

.method public static main([Ljava/lang/String;)V
 .locals 15
 invoke-static {}, Landroid/os/Looper;->getMainLooper()Landroid/os/Looper;
 move-result-object v0
 if-nez v0, :known_looper
 invoke-static {}, Landroid/os/Looper;->prepareMainLooper()V
 :known_looper
 new-instance v0, Ldev/yossi/onnkeyguard/GuardCutoffSmokeArt;
 invoke-direct {v0}, Ldev/yossi/onnkeyguard/GuardCutoffSmokeArt;-><init>()V
 move-object v1, v0
 const/4 v2, 0x0
 move-object v3, v0
 invoke-static {}, Ljava/lang/System;->currentTimeMillis()J
 move-result-wide v4
 const-wide/16 v6, 0x7530
 add-long/2addr v6, v4
 const-wide v8, 0x1a27ac0ee50L
 invoke-static/range {v0 .. v9}, Ldev/yossi/onnkeyguard/MorningGuardSession;->afterVerifiedDiagnosticAdmission(Landroid/accessibilityservice/AccessibilityService;Ldev/yossi/onnkeyguard/MorningSafetyPolicy$CalendarGate;ZLdev/yossi/onnkeyguard/MorningGuardSession$Events;JJJ)Ldev/yossi/onnkeyguard/MorningGuardSession;
 move-result-object v10
 const-class v0, Ldev/yossi/onnkeyguard/MorningInstalledBridge;
 const-string v1, "shadow"
 invoke-virtual {v0, v1}, Ljava/lang/Class;->getDeclaredField(Ljava/lang/String;)Ljava/lang/reflect/Field;
 move-result-object v0
 const/4 v1, 0x1
 invoke-virtual {v0, v1}, Ljava/lang/reflect/Field;->setAccessible(Z)V
 const/4 v1, 0x0
 invoke-virtual {v0, v1, v10}, Ljava/lang/reflect/Field;->set(Ljava/lang/Object;Ljava/lang/Object;)V
 const-string v11, "com.android.tv.settings"
 invoke-static {v11}, Ldev/yossi/onnkeyguard/MorningInstalledBridge;->containWindow(Ljava/lang/String;)Z
 move-result v0
 const-string v1, "exact Guard window route did not block Settings before 09:30"
 invoke-static {v0, v1}, Ldev/yossi/onnkeyguard/GuardCutoffSmokeArt;->require(ZLjava/lang/String;)V
 const-wide/16 v12, 0x1770
 add-long/2addr v12, v4
 const-wide/16 v2, 0x1
 sub-long v8, v12, v2
 invoke-virtual {v10, v8, v9}, Ldev/yossi/onnkeyguard/MorningGuardSession;->held(J)Z
 move-result v0
 const-string v1, "exact Guard no longer held at 09:29:59.999"
 invoke-static {v0, v1}, Ldev/yossi/onnkeyguard/GuardCutoffSmokeArt;->require(ZLjava/lang/String;)V
 invoke-virtual {v10, v12, v13}, Ldev/yossi/onnkeyguard/MorningGuardSession;->held(J)Z
 move-result v0
 xor-int/lit8 v0, v0, 0x1
 const-string v1, "exact Guard still held at 09:30:00.000"
 invoke-static {v0, v1}, Ldev/yossi/onnkeyguard/GuardCutoffSmokeArt;->require(ZLjava/lang/String;)V
 :wait
 invoke-static {}, Ljava/lang/System;->currentTimeMillis()J
 move-result-wide v8
 cmp-long v0, v8, v12
 if-gez v0, :crossed
 const-wide/16 v0, 0x32
 invoke-static {v0, v1}, Landroid/os/SystemClock;->sleep(J)V
 goto :wait
 :crossed
 invoke-virtual {v10, v8, v9}, Ldev/yossi/onnkeyguard/MorningGuardSession;->activeDiagnosticScope(J)Z
 move-result v0
 const-string v1, "scope expiry, not policy cutoff, would explain an ordinary route"
 invoke-static {v0, v1}, Ldev/yossi/onnkeyguard/GuardCutoffSmokeArt;->require(ZLjava/lang/String;)V
 invoke-static {v11}, Ldev/yossi/onnkeyguard/MorningInstalledBridge;->containWindow(Ljava/lang/String;)Z
 move-result v0
 xor-int/lit8 v0, v0, 0x1
 const-string v1, "actual Guard Android-window route did not return to ordinary at the cutoff"
 invoke-static {v0, v1}, Ldev/yossi/onnkeyguard/GuardCutoffSmokeArt;->require(ZLjava/lang/String;)V
 sget-object v0, Ljava/lang/System;->out:Ljava/io/PrintStream;
 const-string v1, "PASS exact Android Guard window: Settings held at 09:29:59.999, ordinary at 09:30:00.000, automatically released across six real seconds while shadow scope remained live and no phone input or episode."
 invoke-virtual {v0, v1}, Ljava/io/PrintStream;->println(Ljava/lang/String;)V
 return-void
.end method
