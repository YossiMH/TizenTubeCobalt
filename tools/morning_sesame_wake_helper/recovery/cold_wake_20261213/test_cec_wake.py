from unittest import TestCase
from cec_wake import summarize

PRE = """  mDeviceInfo: CEC: logical_address: 0x04 device_type: 4 cec_version: 5 physical_address: 0x1000 port_id: 0
    mActiveSource: (0x04, 0x1000)
"""
T = "2026-01-02 07:00:"
SENT = "[S] time=" + T
RECEIVED = "[R] time=" + T
HOT = "[H] time=" + T
WAKE = SENT + "00 message=<Text View On> 40:0D (ACK)"
SOURCE = " message=<Active Source> 4F:82:10:00 (ACK)"
ON = " message=<Report Power Status> 04:90:00"
NORMAL = [
    WAKE,
    SENT + "00" + SOURCE,
    HOT + "02 hotplug port=0 connected=false",
    RECEIVED + "02 message=<Report Power Status> 04:90:01",
    RECEIVED + "02" + ON,
    SENT + "02" + SOURCE,
    HOT + "03 hotplug port=0 connected=true",
    RECEIVED + "04" + ON,
    RECEIVED + "08" + ON,
]


def read(rows=NORMAL, stamp="08", at="08", prefix=PRE):
    return summarize(prefix + "\n".join(rows), T + "00", T + stamp, captured=T + at)


class CEC(TestCase):
    def test_disconnected_source_is_not_confirmed_input(self):
        e = read()
        self.assertEqual(e["wake_acked_at_s"], 0)
        self.assertTrue(e["connected"] and e["logical_source_at_capture"] and e["tv_power_report_on"])
        self.assertTrue(e["no_intervening_standby"])
        self.assertFalse(e["source_acked_after_connection"] or e["active_port"] or e["external_picture_observed"])

    def test_still_not_picture_proof(self):
        e = read(NORMAL + [SENT + "08" + SOURCE])
        self.assertTrue(e["active_port"])
        self.assertFalse(e["external_picture_observed"])

    def test_other_session_and_other_end_of_cable(self):
        e = read([WAKE, SENT + "02 message=<Report Power Status> 40:90:00 (ACK)",
                  RECEIVED + "02 message=<Report Power Status> 14:90:00", RECEIVED + "09" + ON])
        self.assertFalse(e["tv_power_report_on"] or e["connected"] or e["active_port"])
        self.assertEqual(e["tv_reports"], [])
        self.assertFalse(read(NORMAL, at="09")["logical_source_at_capture"])
        self.assertFalse(read(NORMAL, stamp="20", at="20")["tv_power_report_on"])

    def test_standby_switch_and_disconnection_win(self):
        for row in (RECEIVED + "08 message=<Standby> 0F:36",
                    RECEIVED + "08 message=<Active Source> 8F:82:20:00",
                    RECEIVED + "08 message=<Set Stream Path> 0F:86:20:00",
                    RECEIVED + "08 message=<Report Power Status> 04:90:01"):
            e = read(NORMAL + [SENT + "08" + SOURCE, row])
            self.assertFalse(e["no_intervening_standby"] or e["active_port"])
        self.assertFalse(read(NORMAL + [HOT+"08 hotplug port=0 connected=false"])["connected"])

    def test_no_mixed_clocks(self):
        with self.assertRaises(ValueError):
            read(NORMAL + [WAKE])
        with self.assertRaises(ValueError):
            read(prefix=PRE + PRE)
        with self.assertRaises(ValueError):
            read(stamp="09", at="08")
        with self.assertRaises(ValueError):
            summarize(PRE, T + "00", "2026-01-02 07:03:00", captured="2026-01-02 07:03:05")

    def test_late_or_multiple_wakes_cannot_borrow_a_report(self):
        late = SENT + "08 message=<Text View On> 40:0D (ACK)"
        self.assertFalse(read([RECEIVED + "02" + ON, late])["tv_power_report_on"])
        e = read(NORMAL + [late, RECEIVED + "08" + ON])
        self.assertTrue(e["multiple_wakes"])
        self.assertFalse(e["tv_power_report_on"] or e["no_intervening_standby"])

    def test_wake_ack_is_not_power(self):
        e = read([WAKE])
        self.assertFalse(e["tv_power_report_on"] or e["no_intervening_standby"])
        self.assertIsNone(read([WAKE.replace("ACK", "FAIL")])["wake_acked_at_s"])
