from copy import deepcopy
import unittest

from wake_receipt import PLAYER, frame_stamps, reading, redacted

T = 1000000
H = dict(tv_power_report_on=True,active_port=True,connected=True,no_intervening_standby=True)
A = dict(rollout="enabled", session_mode="scheduled", authentication="clear",
         input_observer_status="live", foreground_package=PLAYER,
         session=dict(id="session-1",video_id="clip_123456",phase="active",expires_at_ms=T+60000),
         school_banner=dict(run_id="session-1",started_at_ms=T+200, startup_deadline_ms=T+300200,
                            expires_at_ms=T+400000, scheduled_admission=True, diagnostic=False,
                            pipeline_diagnostic=False,phase="waiting",video_id="clip_123456",
                            overlay_visible=False, morning_history=dict(run_id="session-1",
                            started_at_ms=T+200,deadline_ms=T+300200,sample_wall_ms=T+5000,
                            ok=True, state="ready", covered_count=11)))
C = dict(session_phase="active",session_id="session-1",state_source="live",controller="running",
         input_observer="live",provenance_fence="clear",phone_intent="none",recovery_in_progress=False,
         playback=dict(video_id="clip_123456",position_seconds=1.5,playing="playing",sample_wall_ms=T+9000))
L = "SurfaceView["+PLAYER+"/.Main]#92"


def report(app=A,ctrl=C,foreground=PLAYER,hdmi=H,layer=L,frames=(6,7,8)):
    a = reading(A,C,T,T+10000,20000,PLAYER,H)
    c = deepcopy(ctrl)
    if c.get("playback"):
        c["playback"]["sample_wall_ms"] += 4100
        c["playback"]["position_seconds"] += 4
    b = reading(app,c,T,T+14100,24100,foreground,hdmi)
    return redacted(a,b,L,layer,(1,2,3),frames)


class Receipt(unittest.TestCase):
    def test_actual_timestamps(self):
        t = 10_000_000_000
        base = "16666666\n01 0 20\n1 9223372036854775807 2\n1 2 3\n"
        self.assertEqual(frame_stamps(base,t),())
        extra = "1 9000000000 3\n1 8500000000 3\n2 9000000000 1\n1 11000000000 3\n"
        self.assertEqual(frame_stamps(base+extra,t),(8500000000,9000000000))
        for row in ["\n17866\n","403 x 900\n","2 3\n"]:
            self.assertEqual(frame_stamps(base+extra+row,t),())
    def test_independent_evidence(self):
        r = report()
        self.assertTrue(r["playing"] and r["hdmi"] and r["scheduled"])
        self.assertFalse(r["picture_confirmed"])
        self.assertTrue(all(type(x) is bool for x in r.values()))
        self.assertFalse(report(hdmi={})["hdmi"])
        self.assertTrue(report(hdmi={})["playing"])
        self.assertFalse(report(foreground="ProfilePicker")["selected"])
        self.assertFalse(report(layer=L+"new")["playing"])
        self.assertTrue(report(frames=(1,2,3))["position_advanced"])
        self.assertFalse(report(frames=(1,2,3))["playing"])
        self.assertFalse(report(frames=(3,4,4,5))["playing"])
        self.assertFalse(report(frames=())["playing"])
    def test_wrong_or_incomplete(self):
        for section, key, value in (
                ("school_banner","scheduled_admission",False),("school_banner","diagnostic",True),
                ("school_banner","pipeline_diagnostic",True),("school_banner","started_at_ms",T-86400000),
                ("school_banner","overlay_visible",True),("session","phase","phone_paused"),
                ("session","id","other"),("session","video_id","other_12345"),
                ("morning_history","state","cancelled"),("morning_history","run_id","other"),
                ("morning_history","covered_count",0), ("morning_history","state","unavailable"),
                ("controller","phone_intent","pending_phone_post_or_status"),
                ("controller","recovery_in_progress",True),("controller","input_observer","lost"),
                ("controller","state_source","cache"), ("controller","playback",None),
                ("playback","video_id","other_12345"), ("playback","position_seconds",float("nan")),
                ("playback","playing","paused"),("playback","sample_wall_ms",T-1000)):
            a,c = deepcopy(A),deepcopy(C)
            target = (c if section=="controller" else c["playback"] if section=="playback"
                      else a["school_banner"]["morning_history"] if section=="morning_history"
                      else a[section])
            target[key] = value
            self.assertFalse(report(a,c)["playing"],(section,key))
    def test_only_symbols_no_raw_ids(self):
        for a in (None,{},A):
            for c in (None,{},C):
                r = reading(a,c,T,T+10000,20000,PLAYER,H)
                result = redacted(r,r,"","",(),())
                self.assertFalse(result["playing"])
                self.assertTrue(all(type(x) is bool for x in result.values()))

if __name__=="__main__":unittest.main()
