#!/usr/bin/env python3
"""Graft only known hooks onto the exact private installed Guard disassembly.

No ADB, no signing, and no on-device operation. The staged additions are not an APK.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

SCHOOL = "Ldev/yossi/onnkeyguard/SchoolBannerRuntime;"
BRIDGE = "Ldev/yossi/onnkeyguard/MorningInstalledBridge;"
POLICY = "Ldev/yossi/onnkeyguard/SchoolBannerPolicy;"
SNAP = "Ldev/yossi/onnkeyguard/SchoolBannerPolicy$Snapshot;"
PHASE = "Ldev/yossi/onnkeyguard/SchoolBannerPolicy$Phase;"
GRANT = "Ldev/yossi/onnkeyguard/MorningWindowGrant;"
KEY = "Ldev/yossi/onnkeyguard/KeyGuardService;"
RUNTIME = "Ldev/yossi/onnkeyguard/PolicyRuntime;"
RUN_POLICY = "Ldev/yossi/onnkeyguard/StartupRunPolicy;"
SERVICE = "Landroid/accessibilityservice/AccessibilityService;"
METHOD = re.compile(r"^\.method [^\n]+\n[\s\S]*?^\.end method", re.MULTILINE)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def exactly(text, before, after, label):
    if text.count(before) != 1:
        raise ValueError(f"{label}: unexpected exact anchor count")
    return text.replace(before,after,1)


def method(text,name,fn):
    matches=[m[0] for m in METHOD.finditer(text) if f" {name}(" in m[0].splitlines()[0]]
    if len(matches)!=1: raise ValueError("unexpected method: "+name)
    return exactly(text,matches[0],fn(matches[0]),name)


def splice_start(text, after_label, code, label):
    mark=f"    {after_label}\n"
    return exactly(text,mark,mark+code+"\n",label)


def keyguard(text):
    def attached(m):
        a=f"    invoke-static {{p0}}, {SCHOOL}->attach({SERVICE})V\n"
        return exactly(m,a,a+f"\n    invoke-static {{p0}}, {BRIDGE}->attach({SERVICE})V\n","Guard attachment")
    def removed(m):
        a=f"    invoke-static {{p0}}, {SCHOOL}->detach({SERVICE})V\n"
        return exactly(m,a,f"    invoke-static {{p0}}, {BRIDGE}->detached({SERVICE})V\n\n"+a,"Guard detach")
    def interrupted(m):
        return exactly(m,"    return-void\n",f"    invoke-static {{p0}}, {BRIDGE}->coverageLost({SERVICE})V\n\n    return-void\n","Guard interruption")
    def on_key(m):
        return splice_start(m,":cond_4",f"""
    invoke-static {{p1}}, {BRIDGE}->filter(Landroid/view/KeyEvent;)Z
    move-result v1
    if-eqz v1, :gm_key_original
    return v1
    :gm_key_original
""","actual untouched Android KeyEvent")
    def windows(m):
        return splice_start(m,":cond_7f",f"""
    invoke-static {{v0}}, {BRIDGE}->containWindow(Ljava/lang/String;)Z
    move-result p1
    if-eqz p1, :gm_window_original
    const/4 p1, 0x0
    iput-boolean p1, p0, {KEY}->castHandoffInFlight:Z
    iget p1, p0, {KEY}->castGeneration:I
    add-int/lit8 p1, p1, 0x1
    iput p1, p0, {KEY}->castGeneration:I
    invoke-direct {{p0}}, {KEY}->stopCurrentMediaSession()V
    const/4 p1, 0x2
    invoke-virtual {{p0, p1}}, {KEY}->performGlobalAction(I)Z
    return-void
    :gm_window_original
""","existing foreground containment")
    for name,fn in (
        ("onServiceConnected",attached),("onUnbind",removed),("onDestroy",removed),
        ("onInterrupt",interrupted),("onKeyEvent",on_key),("onAccessibilityEvent",windows),
    ):
        text=method(text,name,fn)
    return text


def school(text):
    def scheduled(m):
        end=f"""    iget-boolean v0, v1, {SCHOOL}->persistenceReady:Z

    return v0
"""
        new=f"""    iget-boolean v0, v1, {SCHOOL}->persistenceReady:Z
    if-eqz v0, :gm_accept_original
    move-object v4, v3
    move-wide/from16 v5, v19
    move-wide/from16 v7, v17
    invoke-static/range {{v4 .. v8}}, {SCHOOL}->bindClockVerifiedMorning(Ljava/lang/String;JJ)Z
    move-result v0
    :gm_accept_original
    return v0
"""
        return exactly(m,end,new,"bind only original signed persisted admission")
    def candidate(m):
        if re.search(r"\bv7\b",m):
            raise ValueError("original v7 must be available after moving parameter")
        m=exactly(m,"    .registers 8\n","    .registers 9\n","one register to preserve the signed candidate")
        a=f"    invoke-virtual {{v3, v4, p0, v5, v6}}, {POLICY}->candidate(Ljava/lang/String;Ljava/lang/String;J)Z\n"
        m=exactly(m,a,"    move-object v7, p0\n\n"+a,"retain the exact validated video")
        return splice_start(m,":goto_33",f"""
    if-eqz v0, :gm_candidate_return
    invoke-static {{v4, v7, v5, v6}}, {BRIDGE}->reserveVerifiedCandidate(Ljava/lang/String;Ljava/lang/String;J)Z
    move-result v0
    :gm_candidate_return
""","one reservation before original approved first dispatch")
    def status(m):
        return splice_start(m,":goto_3e",
            f"    invoke-static {{p0}}, {BRIDGE}->appendAuthenticatedStatus(Lorg/json/JSONObject;)V\n",
            "existing authenticated Guard status projection")
    def admin(m):
        return splice_start(m,":cond_15",f"    invoke-static {{}}, {BRIDGE}->stopAdmittedRun()V\n",
                            "honor exact existing owner/admin stop")
    def proof_admin(m):
        regs=re.search(r"(?m)^    \.registers \d+\n",m)
        if regs is None: raise ValueError("Missing Guard admin register declaration")
        hook=f"""
    invoke-static/range {{p0 .. p0}}, {BRIDGE}->alreadyDumpProtectedAdmin(Landroid/content/Intent;)Lorg/json/JSONObject;
    move-result-object v0
    if-eqz v0, :gm_original_admin
    return-object v0
    :gm_original_admin

"""
        return m[:regs.end()]+hook+m[regs.end():]
    def authenticated_events(m):
        regs=re.search(r"(?m)^    \.registers \d+\n",m)
        if regs is None: raise ValueError("Missing authenticated event register declaration")
        hook=f"""
    invoke-static/range {{p0 .. p0}}, {BRIDGE}->alreadyAuthenticatedNativeEvent(Lorg/json/JSONObject;)Lorg/json/JSONObject;
    move-result-object v0
    if-eqz v0, :gm_original_event
    return-object v0
    :gm_original_event

"""
        return m[:regs.end()]+hook+m[regs.end():]
    def observed_native(m):
        first=f"    iput-boolean p1, p0, {SCHOOL}->testObserverLive:Z\n"
        return exactly(m,first,first+f"""
    if-nez p1, :gm_proof_continue
    const-wide/16 v0, -0x1
    iput-wide v0, p0, {SCHOOL}->lastLiveSyncElapsedMs:J
    invoke-static {{}}, {SCHOOL}->retainedSignedStartup()Z
    move-result v0
    if-eqz v0, :gm_proof_continue
    return-void
    :gm_proof_continue

""","native unavailable remains false while pending record survives")
    for name,fn in (("scheduledStart",scheduled),("bindCandidate",candidate),("decorateStatus",status),
                    ("onAdminCommand",admin),("admin",proof_admin),("controllerEvent",authenticated_events),
                    ("updateProof",observed_native)):
        text=method(text,name,fn)
    return text+"\n"+ADDITIONAL_SCHOOL_METHODS


ADDITIONAL_SCHOOL_METHODS=f"""
.method static retainedSignedStartup()Z
    .locals 5
    sget-object v0, {SCHOOL}->instance:{SCHOOL}
    if-eqz v0, :gm_not_pending
    iget-object v0, v0, {SCHOOL}->policy:{POLICY}
    invoke-static {{}}, Ljava/lang/System;->currentTimeMillis()J
    move-result-wide v1
    invoke-virtual {{v0, v1, v2}}, {POLICY}->snapshot(J){SNAP}
    move-result-object v0
    iget-object v3, v0, {SNAP}->phase:{PHASE}
    sget-object v4, {PHASE}->STARTING:{PHASE}
    if-ne v3, v4, :gm_not_pending
    iget-object v0, v0, {SNAP}->runId:Ljava/lang/String;
    invoke-static {{v0}}, {BRIDGE}->canRetainPendingEpoch(Ljava/lang/String;)Z
    move-result v0
    return v0
    :gm_not_pending
    const/4 v0, 0x0
    return v0
.end method

.method private static bindClockVerifiedMorning(Ljava/lang/String;JJ)Z
    .locals 12
    move-object/from16 v0, p0
    move-wide/from16 v1, p1
    move-wide/from16 v3, p3
    sget-object v11, {SCHOOL}->instance:{SCHOOL}
    if-eqz v11, :no_instance
    iget-object v10, v11, {SCHOOL}->policy:{POLICY}
    invoke-static {{}}, Ljava/lang/System;->currentTimeMillis()J
    move-result-wide v6
    invoke-virtual {{v10, v6, v7}}, {POLICY}->snapshot(J){SNAP}
    move-result-object v10
    iget-boolean v5, v10, {SNAP}->diagnostic:Z
    if-eqz v5, :ordinary
    iget-object v11, v11, {SCHOOL}->diagnosticGrant:{GRANT}
    invoke-virtual {{v11}}, {GRANT}->scheduledWall()J
    move-result-wide v6
    invoke-virtual {{v11}}, {GRANT}->cutoffWall()J
    move-result-wide v8
    goto :accept
    :ordinary
    const-wide/16 v6, 0x0
    const-wide/16 v8, 0x0
    :accept
    invoke-static/range {{v0 .. v9}}, {BRIDGE}->acceptVerifiedAdmission(Ljava/lang/String;JJZJJ)Z
    move-result v0
    return v0
    :no_instance
    const/4 v0, 0x0
    return v0
.end method

.method static currentSignedCobaltWindowForMorning()Z
    .locals 5
    sget-object v0, {SCHOOL}->instance:{SCHOOL}
    if-eqz v0, :deny
    iget-object v0, v0, {SCHOOL}->policy:{POLICY}
    invoke-static {{}}, Ljava/lang/System;->currentTimeMillis()J
    move-result-wide v1
    invoke-virtual {{v0, v1, v2}}, {POLICY}->snapshot(J){SNAP}
    move-result-object v3
    iget-boolean v4, v3, {SNAP}->scheduledAdmission:Z
    if-eqz v4, :deny
    iget-object v3, v3, {SNAP}->phase:{PHASE}
    sget-object v4, {PHASE}->STARTING:{PHASE}
    if-eq v3, v4, :allow
    sget-object v4, {PHASE}->WAITING:{PHASE}
    if-eq v3, v4, :allow
    sget-object v4, {PHASE}->ACTIVE:{PHASE}
    if-eq v3, v4, :allow
    :deny
    const/4 v0, 0x0
    return v0
    :allow
    const/4 v0, 0x1
    return v0
.end method



.method static currentSignedMorningVideoForPlayer()Ljava/lang/String;
    .locals 5
    sget-object v0, {SCHOOL}->instance:{SCHOOL}
    if-eqz v0, :none
    iget-object v0, v0, {SCHOOL}->policy:{POLICY}
    invoke-static {{}}, Ljava/lang/System;->currentTimeMillis()J
    move-result-wide v1
    invoke-virtual {{v0, v1, v2}}, {POLICY}->snapshot(J){SNAP}
    move-result-object v3
    iget-boolean v4, v3, {SNAP}->scheduledAdmission:Z
    if-eqz v4, :none
    iget-object v4, v3, {SNAP}->phase:{PHASE}
    sget-object v0, {PHASE}->STARTING:{PHASE}
    if-ne v4, v0, :check_waiting
    iget-object v0, v3, {SNAP}->candidateVideoId:Ljava/lang/String;
    return-object v0
    :check_waiting
    sget-object v0, {PHASE}->WAITING:{PHASE}
    if-ne v4, v0, :none
    iget-object v0, v3, {SNAP}->videoId:Ljava/lang/String;
    return-object v0
    :none
    const/4 v0, 0x0
    return-object v0
.end method

.method static onRealMorningAndroidPhone(Ljava/lang/String;Z)V
    .locals 7
    sget-object v0, {SCHOOL}->instance:{SCHOOL}
    if-eqz v0, :done
    if-eqz p0, :done
    iget-object v1, v0, {SCHOOL}->policy:{POLICY}
    invoke-static {{}}, Ljava/lang/System;->currentTimeMillis()J
    move-result-wide v2
    invoke-virtual {{v1, v2, v3}}, {POLICY}->snapshot(J){SNAP}
    move-result-object v4
    iget-boolean v5, v4, {SNAP}->scheduledAdmission:Z
    if-eqz v5, :done
    iget-boolean v5, v4, {SNAP}->diagnostic:Z
    if-ne v5, p1, :done
    iget-object v6, v4, {SNAP}->runId:Ljava/lang/String;
    invoke-virtual {{p0, v6}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v6
    if-eqz v6, :done
    const-string v4, "paired_android_remote"
    invoke-virtual {{v1, v4, v2, v3}}, {POLICY}->dismiss(Ljava/lang/String;J)V
    const-string v4, "phone_dismissed"
    invoke-direct {{v0, v4}}, {SCHOOL}->finishTest(Ljava/lang/String;)V
    if-eqz p1, :ordinary_override
    iget-object v4, v0, {SCHOOL}->diagnosticGrant:{GRANT}
    invoke-virtual {{v4}}, {GRANT}->cancel()V
    :ordinary_override
    iget-object v4, v0, {SCHOOL}->history:Ldev/yossi/onnkeyguard/MorningHistoryCache;
    const-string v5, "cancelled"
    const-string v6, "phone_override"
    invoke-virtual {{v4, v5, v6}}, Ldev/yossi/onnkeyguard/MorningHistoryCache;->invalidate(Ljava/lang/String;Ljava/lang/String;)V
    invoke-static {{}}, {BRIDGE}->stopAdmittedRun()V
    invoke-direct {{v0}}, {SCHOOL}->renderAndPersist()V
    :done
    return-void
.end method
"""


def school_policy(text):
    def observe(m):
        a=f"    invoke-direct {{p0, p2, p3}}, {POLICY}->advance(J)V\n"
        m=exactly(m,a,f"""
    if-nez p1, :gm_order_actual_observer
    iput-boolean p1, p0, {POLICY}->observerReady:Z
    :gm_order_actual_observer
"""+a,"record unavailable proof before fallback")
        a='    const-string p1, "input_observer_lost"\n'
        return exactly(m,a,f"""
    invoke-direct {{p0}}, {POLICY}->currentStartupContinuity()Z
    move-result p1
    if-nez p1, :goto_18

"""+a,"retain signed pending, do not report observer healthy")
    def canonical(m):
        a='    const-string p5, "session_cancelled"\n'
        return exactly(m,a,f"""
    const-string p5, "input_observer_lost"
    invoke-virtual {{p5, p4}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result p5
    if-eqz p5, :gm_stop_original
    invoke-direct {{p0}}, {POLICY}->currentStartupContinuity()Z
    move-result p5
    if-nez p5, :cond_114
    :gm_stop_original

"""+a,"canonical lost-observer exception only, normal stops untouched")
    def advance(m):
        a=f"    iget-wide v2, p0, {POLICY}->fallbackAtMs:J\n"
        # Scope to the exact existing STARTING -> fallback branch, not WAITING or hold expiry.
        mark="    if-ne v2, v3, :cond_97\n\n"+a
        return exactly(m,mark,"    if-ne v2, v3, :cond_97\n\n"+f"""
    iget-boolean v2, p0, {POLICY}->observerReady:Z
    if-eqz v2, :cond_97

"""+a,"never promote fallback on stale observer")
    for n,f in (("observeInputProof",observe),("observeSession",canonical),("advance",advance)):
        text=method(text,n,f)
    return text+f"""
.method private currentStartupContinuity()Z
    .locals 2
    iget-object v0, p0, {POLICY}->phase:{PHASE}
    sget-object v1, {PHASE}->STARTING:{PHASE}
    if-ne v0, v1, :gm_no_continuity
    iget-boolean v0, p0, {POLICY}->scheduledAdmission:Z
    if-eqz v0, :gm_no_continuity
    iget-object v0, p0, {POLICY}->runId:Ljava/lang/String;
    invoke-static {{v0}}, {BRIDGE}->canRetainPendingEpoch(Ljava/lang/String;)Z
    move-result v0
    return v0
    :gm_no_continuity
    const/4 v0, 0x0
    return v0
.end method
"""


def policy_runtime(text):
    def exact_scoped_work(m):
        tail=f"""    invoke-virtual/range {{v0 .. v6}}, {RUN_POLICY}->permitsWork(Ljava/lang/String;JJLdev/yossi/onnkeyguard/StartupRunPolicy$Admission;)Z

    move-result p1

    return p1
"""
        return exactly(m,tail,f"""
    invoke-virtual/range {{v0 .. v6}}, {RUN_POLICY}->permitsWork(Ljava/lang/String;JJLdev/yossi/onnkeyguard/StartupRunPolicy$Admission;)Z
    move-result v1
    if-nez v1, :gm_work_allowed
    sget-object v1, Ldev/yossi/onnkeyguard/StartupRunPolicy$Admission;->ALLOWED:Ldev/yossi/onnkeyguard/StartupRunPolicy$Admission;
    if-ne v6, v1, :gm_work_denied
    invoke-virtual {{v0, p1, v4, v5}}, {RUN_POLICY}->sameOriginalRunAndPhoneGeneration(Ljava/lang/String;J)Z
    move-result v1
    if-eqz v1, :gm_work_denied
    invoke-static {{p1}}, {BRIDGE}->permitsScopedHelper(Ljava/lang/String;)Z
    move-result v1
    return v1
    :gm_work_allowed
    const/4 v1, 0x1
    return v1
    :gm_work_denied
    const/4 v1, 0x0
    return v1
""","no helper permission on missing native evidence or ignored phone")
    def auth_success(m):
        a="    invoke-virtual {v0, v1, v2, v3}, Ldev/yossi/onnkeyguard/StartupAuthenticationPolicy;->finish(Ldev/yossi/onnkeyguard/StartupAuthenticationPolicy$Outcome;J)V\n\n    goto :goto_5e\n"
        return exactly(m,a,a.split("\n\n")[0]+f"""
    invoke-virtual {{v0}}, Ldev/yossi/onnkeyguard/StartupAuthenticationPolicy;->runId()Ljava/lang/String;
    move-result-object v0
    invoke-static {{v0}}, {BRIDGE}->noteSucceededStartupAuthentication(Ljava/lang/String;)V

    goto :goto_5e
""","remember exact existing successful startup auth, never reissue PIN")
    def publish_fence(m):
        a=f"    move-result-object v0\n\n    .line 657\n"
        hook=f"""
    sget-object v1, Ldev/yossi/onnkeyguard/StartupRunPolicy$State;->CANCELLED:Ldev/yossi/onnkeyguard/StartupRunPolicy$State;
    if-ne v0, v1, :gm_note_live
    iget-object v1, p0, {RUNTIME}->inputObserver:Ldev/yossi/onnkeyguard/InputObserverPolicy;
    invoke-static {{}}, Landroid/os/SystemClock;->elapsedRealtime()J
    move-result-wide v2
    invoke-virtual {{v1, v2, v3}}, Ldev/yossi/onnkeyguard/InputObserverPolicy;->isLive(J)Z
    move-result v1
    move v6, v1
    iget-object v4, p0, {RUNTIME}->startupRun:{RUN_POLICY}
    invoke-virtual {{v4}}, {RUN_POLICY}->runId()Ljava/lang/String;
    move-result-object v5
    iget-wide v1, p0, {RUNTIME}->phoneGeneration:J
    invoke-virtual {{v4, v5, v1, v2}}, {RUN_POLICY}->sameOriginalRunAndPhoneGeneration(Ljava/lang/String;J)Z
    move-result v1
    if-eqz v1, :gm_original_emit
    if-eqz v6, :gm_without_native
    invoke-static {{v5}}, {BRIDGE}->retainScopedHelperAfterNativeReturn(Ljava/lang/String;)Z
    move-result v1
    if-nez v1, :cond_68
    goto :gm_original_emit
    :gm_without_native
    invoke-virtual {{v4}}, {RUN_POLICY}->expiresWallMs()J
    move-result-wide v1
    iget-wide v3, p0, {RUNTIME}->lastStartupFenceSampleWall:J
    invoke-static {{v5, v1, v2, v3, v4}}, {BRIDGE}->publishTransientHelperPause(Ljava/lang/String;JJ)Z
    move-result v1
    if-nez v1, :cond_68
    goto :gm_original_emit
    :gm_note_live
    sget-object v1, Ldev/yossi/onnkeyguard/StartupRunPolicy$State;->LIVE:Ldev/yossi/onnkeyguard/StartupRunPolicy$State;
    if-ne v0, v1, :gm_original_emit
    iget-object v4, p0, {RUNTIME}->startupRun:{RUN_POLICY}
    invoke-virtual {{v4}}, {RUN_POLICY}->runId()Ljava/lang/String;
    move-result-object v5
    invoke-virtual {{v4}}, {RUN_POLICY}->expiresWallMs()J
    move-result-wide v1
    invoke-static {{v5,v1,v2}}, {BRIDGE}->noteLiveHelperFence(Ljava/lang/String;J)V
    :gm_original_emit

"""
        return exactly(m,a,"    move-result-object v0\n"+hook+"    .line 657\n",
                 "specific pending helper hold on native loss, normal terminal remains")
    for n,f in (("allowsStartupWork",exact_scoped_work),("syncStartupAuthentication",auth_success),
                ("publishStartupFence",publish_fence)):
        text=method(text,n,f)
    return text


def startup_run_policy(text):
    return text+f"""
.method sameOriginalRunAndPhoneGeneration(Ljava/lang/String;J)Z
    .locals 2
    if-eqz p1, :gm_other_run
    iget-object v0, p0, {RUN_POLICY}->runId:Ljava/lang/String;
    invoke-virtual {{p1, v0}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :gm_other_run
    iget-wide v0, p0, {RUN_POLICY}->generation:J
    cmp-long v0, v0, p2
    if-nez v0, :gm_other_run
    const/4 v0, 0x1
    return v0
    :gm_other_run
    const/4 v0, 0x0
    return v0
.end method
"""


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installed",type=Path,help="exact privately disassembled installed DEX")
    p.add_argument("candidate",type=Path,help="new destination directory only")
    args=p.parse_args()
    targets={
        "dev/yossi/onnkeyguard/KeyGuardService.smali":
            ("b4f91a662028226307a5db80b1b318ffd648aa6291ec68c3044d2ffce7c3b1f2",keyguard,6,0),
        "dev/yossi/onnkeyguard/SchoolBannerRuntime.smali":
            ("f0f0166bd4057a9035b29707f06df414cacc9496b3d2cc872367c13d56afc6d9",school,7,5),
        "dev/yossi/onnkeyguard/SchoolBannerPolicy.smali":
            ("28e1e18b8aeb33190157a4a5eac0cf889d3bdd34c4d66536576dc7b2b899c667",school_policy,3,1),
        "dev/yossi/onnkeyguard/PolicyRuntime.smali":
            ("c2c1ac0fe9b322a11c05f343c5bc35d9eb839a75e8514433b389a6a37db273d5",policy_runtime,3,0),
        "dev/yossi/onnkeyguard/StartupRunPolicy.smali":
            ("5833ebc7e2ce1d67b51fa86de8134afe8aaa82cce24284d191cee34feb5a951a",startup_run_policy,0,1),
    }
    out={}
    for file,(expected, transform,modified_count,added_count) in targets.items():
        before=(args.installed/file).read_bytes()
        if sha(before)!=expected: raise ValueError("unknown installed class version: "+file)
        original_text=before.decode("utf-8").replace("\r\n","\n")
        after=transform(original_text)
        orig={m[0].splitlines()[0]:m[0] for m in METHOD.finditer(original_text)}
        dest={m[0].splitlines()[0]:m[0] for m in METHOD.finditer(after)}
        modified=[k for k in orig if orig[k]!=dest.get(k)]
        added=sorted(set(dest)-set(orig))
        if len(modified)!=modified_count or len(added)!=added_count or not set(orig)<=set(dest):
            raise ValueError("Unexpected method delta")
        if b"\r\n" in before: after=after.replace("\n","\r\n")
        out[file]=(after.encode("utf-8"),modified,added)
    shutil.copytree(args.installed,args.candidate)
    for file,(content,_,_) in out.items(): (args.candidate/file).write_bytes(content)
    baseline={p.relative_to(args.installed).as_posix():sha(p.read_bytes()) for p in args.installed.rglob("*.smali")}
    candidate={p.relative_to(args.candidate).as_posix():sha(p.read_bytes()) for p in args.candidate.rglob("*.smali")}
    if {k for k in baseline if baseline[k]!=candidate.get(k)}!=set(targets) or set(baseline)!=set(candidate):
        raise ValueError("Unrelated installed code was changed")
    print(json.dumps({"classes":len(baseline),"changed_classes":list(targets),
                     "methods":{file:(m,a) for file,(_,m,a) in out.items()},
                     "untouched_classes":len(baseline)-len(targets)},sort_keys=True))


if __name__=="__main__":
    main()
