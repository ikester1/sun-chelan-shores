"""Weekly summaries retain service concerns without reintroducing water restrictions."""

import copy
import threading
import unittest
from tests.status_expectations import REASSURANCE
from types import SimpleNamespace
from core.homeowner_status import HomeownerStatus
from core.sms_text import status_report
from tools.guide_examples import status_example_states


class WeeklyConcernTests(unittest.TestCase):
    # Use paired, current observations with deliberately different configured station names.
    def state(self):
        s = copy.deepcopy(status_example_states()[0])
        s["system_name"] = "Lake Equipment"
        s["station_link"]["name"] = "Hill Equipment"
        return s

    # Every source uses the same short outstanding-condition wording and no unconditional all-good.
    def test_local_and_paired_advisories(self):
        for remote in (False, True):
            s = self.state()
            target = s["station_link"]["remote"]["status"] if remote else s
            target["alarms"] = {"maintenance_pump1": {}}
            text = status_report(s, weekly=True)
            self.assertIn("Septic tank levels are normal.", text)
            self.assertIn(
                ("Hill Equipment - " if remote else "Lake Equipment - ")
                + "Pump 1 still needs checking.",
                text,
            )
            self.assertNotIn("Lake Equipment:", text)
            self.assertNotIn(REASSURANCE, text)
            self.assertNotIn("Please limit water use", text)
            self.assertLess(len(text), 180)
            self.assertIn("Pump 1 still needs checking", status_report(s))

    # More serious advice retains priority; known concerns and monitor-health issues are not lost.
    def test_urgent_unknown_and_health(self):
        s = self.state()
        s["alarms"] = {"maintenance_pump2": {}, "high_water": {}}
        self.assertTrue(
            status_report(s, weekly=True).startswith(
                "STOP WATER USE\n  Please stop all water use now."
            )
        )
        self.assertIn("Pump 2 still needs checking", status_report(s, weekly=True))
        s["alarms"] = {"counter_snapshot_failure": {}}
        self.assertNotIn(REASSURANCE, status_report(s, weekly=True))
        self.assertIn("Pump totals could not be saved or restored", status_report(s, weekly=True))
        s["alarms"] = {"maintenance_pump2": {}}
        s["station_link"]["remote"] = None
        self.assertNotIn("Water levels are normal", status_report(s, weekly=True))
        self.assertIn("Pump 2 still needs checking", status_report(s, weekly=True))

    # Preparing a queued weekly reply rereads current concerns, avoiding a new flag or stale text.
    def test_queued_weekly_rechecks_concerns(self):
        s = self.state()
        s["station_link"] = {}
        e = SimpleNamespace(
            lock=threading.RLock(),
            station_link=SimpleNamespace(enabled=False, active=False, remote=None),
            sample_sequence=1,
            snapshot=lambda: s,
        )
        service = HomeownerStatus(e)
        self.assertIn(REASSURANCE, service.prepare_reply("normal", True, 0, 0, True, (True, True)))
        s["alarms"] = {"maintenance_pump1": {}}
        self.assertIn(
            "Pump 1 still needs checking",
            service.prepare_reply("normal", True, 0, 0, True, (True, True)),
        )
        s["alarms"] = {}
        self.assertIn(REASSURANCE, service.prepare_reply("normal", True, 0, 0, True, (True, True)))
