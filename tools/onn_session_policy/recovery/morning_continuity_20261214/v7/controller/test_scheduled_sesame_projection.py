from dataclasses import replace
from onn_session_policy.controller import scheduled_sesame_projection
from onn_session_policy.guard_continuity import GuardWitness
from onn_session_policy.policy import (Authentication, Availability, FaultFence, Intent, Observer, Phase,
    PolicyState, RecoveryHold, Rollout, SchoolBanner, Session, SessionMode, Snapshot, StartupGrant, StartupGrantState)
from onn_session_policy.diagnostic_recovery import DiagnosticPhase,DiagnosticRecoveryGrant
import json
R='6a50bc39-178e-4616-8a58-cc18348b2173'; U='SesameID001'; V='OtherVid001'; T=1797346800000
PKG='io.gh.yossim.tizentube.cobalt'; NOW=T+79000; MONO=80000
b=SchoolBanner('starting',R,'',T+155000,started_at_ms=T,startup_deadline_ms=T+140000,
               fallback_at_ms=T+131000,candidate_video_id=U,scheduled_admission=True)
session=Session(R,None,Phase.MORNING_STARTING,T+155000,None,None)
auth=StartupGrant(StartupGrantState.SUCCEEDED,R,T+50,T+4500)
snap=Snapshot(session,PKG,'armed',authentication=Authentication.CLEAR,rollout=Rollout.ENABLED,
              session_mode=SessionMode.SCHEDULED,startup_authentication=auth,school_banner=b)
st=PolicyState(availability=Availability.LIVE,snapshot=snap,fetched_at_ms=MONO-10,
               observer=Observer.LIVE,observer_at_ms=MONO-12)
count=0
def check(actual,expected):
    global count
    assert actual==expected,(actual,expected)
    count+=1
def project(s=st):
    return scheduled_sesame_projection(s,MONO,NOW,PKG)
def sg(**kwargs):
    return project(replace(st,snapshot=replace(snap,**kwargs)))
p=project()
check(p,{
 'schema':1,'source':'signed-morning-guard','phase':'starting','run_id':R,
 'video_id':U,'started_at_ms':T,'deadline_ms':T+140000,'sampled_ms':NOW,'expires_ms':NOW+11500})
for caller_phase in (Intent.PENDING,Intent.POWER_STOP):
    check(project(replace(st,intent=caller_phase)),None)
for field in ({'availability':Availability.CACHE},{'observer':Observer.LOST},{'fetched_at_ms':0},
              {'fault_fence':FaultFence.STOP_REQUIRED},{'morning_rebind_quarantined':True},
              {'blocked_session_id':R},{'recovery_hold':RecoveryHold(R,T+50,'parent_override')}):
    check(project(replace(st,**field)),None)
for state in (StartupGrantState.CONSUMED,StartupGrantState.PENDING,StartupGrantState.STOPPED):
    check(sg(startup_authentication=replace(auth,state=state)),None)
check(sg(startup_authentication=replace(auth,run_id='not-this-epoch')),None)
check(sg(startup_authentication=None),None)
check(sg(school_banner=replace(b,candidate_video_id='')),None)
check(sg(school_banner=replace(b,scheduled_admission=False)),None)
check(sg(school_banner=replace(b,run_id='remote')),None)
check(sg(school_banner=replace(b,fallback_at_ms=NOW)),None)
check(sg(school_banner=replace(b,expires_at_ms=NOW)),None)
check(sg(school_banner=replace(b,diagnostic=True)),None)
check(sg(school_banner=replace(b,pipeline_diagnostic=True)),None)
check(sg(session_mode=SessionMode.TEST),None)
check(sg(session_mode=SessionMode.POWER_PROBE),None)
check(sg(foreground_package='different.app'),None)
check(sg(rollout=Rollout.PREPARED),None)
w=GuardWitness(R,'guard-test-incarnation',T,T+140000,MONO,MONO-100,100,0,0,1,True,True,False,U,True,False)
check(sg(morning_witness=w),p)
for fields in ({'first_dispatch_reserved':False},{'stop':True},{'paired_navigation_sequence':1},
               {'epoch':'retired'},{'selected_video':V}):
    check(sg(morning_witness=replace(w,**fields)),None)
playing=replace(session,phase=Phase.ACTIVE,video_id=U)
wait=replace(b,phase='waiting',video_id=U)
check(sg(session=playing,school_banner=wait,startup_authentication=None)['phase'],'playing')
check(sg(session=playing,school_banner=replace(wait,video_id=V)),None)
check(sg(session=replace(playing,phase=Phase.PHONE_PAUSED),school_banner=wait),None)
check(sg(session=replace(playing,phase=Phase.PHONE_STOPPED),school_banner=wait),None)
check(sg(session=replace(playing,phase=Phase.COMPLETED),school_banner=wait),None)
hold=RecoveryHold(None,T-5000,'controller_restart')
d=DiagnosticRecoveryGrant(T,T-5000,0,T+170000,175000,hold,0,0,0,None,None,
    phase=DiagnosticPhase.CLAIMED,run_id=R,cutoff_wall_ms=b.expires_at_ms,run_started_wall_ms=T,
    checked_wall_ms=NOW-50,checked_mono_ms=MONO-50)
db=replace(b,pipeline_diagnostic=True,diagnostic_alarm_wall_ms=T,diagnostic_run_id=R)
ds=replace(st,snapshot=replace(snap,school_banner=db),recovery_hold=hold,diagnostic_grant=d)
check(project(ds),p)
check(project(replace(ds,diagnostic_grant=replace(d,phase=DiagnosticPhase.REVOKED))),None)
check(project(replace(ds,diagnostic_grant=replace(d,run_id='retired'))),None)
print(f'Exact controller projector with native policy dependencies: {count} assertions passed')

