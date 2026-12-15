#!/usr/bin/env python3
"""Adapt two known helper methods under the unchanged signature permission."""
import argparse, hashlib, shutil
from pathlib import Path
from graft_installed_code import method, exactly, sha

PKG="Ldev/yossi/morningsesame/"
EXT=PKG+"StartupRebindHandoff;"

def signed_receiver(t):
    def on_receive(m):
        a="    :cond_f\n"
        return exactly(m,a,a+f"""
    invoke-static {{p1, p2}}, {EXT}->distinctAuthorizedFence(Landroid/content/Context;Landroid/content/Intent;)Z
    move-result v0
    if-eqz v0, :gm_existing_receiver
    return-void
    :gm_existing_receiver

""","verified existing signature receiver")
    return method(t,"onReceive",on_receive)

def existing_selection(t):
    def select(m):
        a=f"    invoke-static {{p0, p1, v0}}, {PKG}MorningSelectionRepair;->selectAndVerify(Landroid/content/Context;Ljava/lang/String;Lorg/json/JSONObject;)V\n"
        return exactly(m,a,f"""
    const/4 v1, 0x0
    if-nez v0, :gm_has_history
    const/4 v1, 0x1
    :gm_has_history
    invoke-static {{p0, p1, v1}}, {EXT}->holdsSelectionForSignedHistory(Landroid/content/Context;Ljava/lang/String;Z)Z
    move-result v2
    if-nez v2, :cond_11

"""+a,"keep existing bounded exact run pending; no fake history source")
    return method(t,"selectAndVerify",select)

def existing_fence(t):
    def work(m):
        a='    const-string v3, "startup_phone_or_observer_fence"\n'
        return exactly(m,a,f"""
    invoke-static {{p0,p1}}, {EXT}->keepsDeniedWorkPending(Landroid/content/Context;Ljava/lang/String;)Z
    move-result v3
    if-nez v3, :cond_4a
"""+a,"deny work without finishing only the signed transient scope")
    return method(t,"startupWorkAllowed",work)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('installed',type=Path); p.add_argument('new',type=Path)
    a=p.parse_args()
    funcs={
      'StartupFenceReceiver':('a88dd94517ffa522b8e08449a3d3057bfd68f8a6e32caedb0dcd167618e6055a',signed_receiver),
      'AlarmReceiver':('b33d5f4292a8384df00bd302599755f3b92dbbcd77a8ab01029c9b9bd476cfe2',existing_selection),
      'RunCoordinator':('7ff0fe4f0219d54837cedbb72479c8fbdb76fb4bf6d231a9bfe94b12adeffe2d',existing_fence),
    }
    patch={}
    for n,(digest, f) in funcs.items():
        path=Path("dev/yossi/morningsesame")/(n+".smali")
        bb=(a.installed/path).read_bytes()
        if sha(bb)!=digest: raise ValueError("wrong original helper")
        patch[path]=f(bb.decode().replace('\r\n','\n')).encode()
    shutil.copytree(a.installed,a.new)
    for n,body in patch.items():(a.new/n).write_bytes(body)
    other=[f for f in a.installed.rglob("*.smali") if (a.new/f.relative_to(a.installed)).read_bytes()!=f.read_bytes()]
    assert {f.relative_to(a.installed) for f in other}==set(patch)
    print("Helper graft: exact existing signed fence receiver, denied work, and account selection only.")

if __name__=="__main__":
    main()

