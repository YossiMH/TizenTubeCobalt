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
    for name,fn in (("scheduledStart",scheduled),("bindCandidate",candidate),("decorateStatus",status),
                    ("onAdminCommand",admin),("admin",proof_admin)):
        text=method(text,name,fn)
    return text+"\n"+ADDITIONAL_SCHOOL_METHODS


ADDITIONAL_SCHOOL_METHODS=f"""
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


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installed",type=Path,help="exact privately disassembled installed DEX")
    p.add_argument("candidate",type=Path,help="new destination directory only")
    args=p.parse_args()
    targets={
        "dev/yossi/onnkeyguard/KeyGuardService.smali":
            ("b4f91a662028226307a5db80b1b318ffd648aa6291ec68c3044d2ffce7c3b1f2",keyguard,6,0),
        "dev/yossi/onnkeyguard/SchoolBannerRuntime.smali":
            ("f0f0166bd4057a9035b29707f06df414cacc9496b3d2cc872367c13d56afc6d9",school,5,3),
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
