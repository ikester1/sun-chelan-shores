"""Reassurance comes only from fresh untimed Lag and powered panel observations."""

import copy
import unittest
from core.homeowner_status import homeowner_advice, homeowner_message
from core.sms_text import LAG_CLEARED, high_water_reminder, description, status_report


class LagClearReassuranceTests(unittest.TestCase):
    # Build either actual signal schema with an unresolved water episode, above Stop.
    def state(self, sand=False):
        x = {
            "control_power_ok": True,
            "auto_supply": True,
            "high_water": False,
            "lead_request": True,
        }
        x.update(
            {
                "stop_supply": True,
                "lag_output": False,
                "redundant_off_float": True,
                "s2_request": True,
            }
            if sand
            else {"s2_request": False}
        )
        return {
            "inputs": x,
            "quality": "good",
            "input_age_seconds": 0,
            "generated_at": 1000,
            "operational_monotonic": 100,
            "alarms": {"high_water": {}},
            "high_water_condition": {"active": False, "relief": True},
        }

    # Timer-gated Sand Filter S2 is irrelevant; its untimed IN5 is the deciding observation.
    def test_both_profiles_status_and_existing_reminders(self):
        for sand in (False, True):
            s = self.state(sand)
            self.assertEqual(homeowner_message(s), LAG_CLEARED)
            self.assertEqual(high_water_reminder(s), LAG_CLEARED)
            for message in (homeowner_message(s), high_water_reminder(s)):
                self.assertIn("showers and laundry", message.lower())
                self.assertIn("wait for the all-clear", message.lower())
            self.assertLessEqual(len(status_report(s, weekly=True)), 160)
            s["inputs"]["lag_output" if sand else "s2_request"] = True
            self.assertEqual(homeowner_advice(s), "stop")
            self.assertNotEqual(high_water_reminder(s), LAG_CLEARED)

    # Power, supply, missing observations and uncertainty never permit gradual normal use.
    def test_fail_closed_on_uncertainty_or_other_problem(self):
        for sand in (False, True):
            for mutation in ("power", "permission", "stale", "missing", "pending", "pump", "low"):
                with self.subTest(sand=sand, condition=mutation):
                    s = self.state(sand)
                    if mutation == "power":
                        s["inputs"]["control_power_ok"] = False
                        s["alarms"]["control_power_failure"] = {}
                    elif mutation == "permission":
                        s["inputs"]["auto_supply"] = False
                    elif mutation == "stale":
                        s["input_age_seconds"] = 301
                    elif mutation == "missing":
                        s["inputs"].pop("lag_output" if sand else "s2_request")
                    elif mutation == "pending":
                        s["pending_problems"] = ["pump_response_mismatch"]
                    elif mutation == "pump":
                        s["alarms"]["pump_response_mismatch"] = {}
                    else:
                        s["alarms"]["redundant_off_low_level"] = {}
                    self.assertNotEqual(homeowner_advice(s), "gradual")
                    self.assertNotEqual(high_water_reminder(s), LAG_CLEARED)

    # Either station's renewed High Water or missing peer blocks reassurance for the whole system.
    def test_peer_priority_and_freshness(self):
        s = self.state()
        peer = self.state(True)
        s["station_link"] = {
            "configured": True,
            "enabled": True,
            "active": True,
            "remote": {"status": peer, "received_mono": 100},
        }
        self.assertEqual(homeowner_advice(s), "gradual")
        peer["high_water_condition"]["active"] = True
        peer["inputs"]["high_water"] = True
        self.assertEqual(homeowner_advice(s), "stop")
        peer["high_water_condition"]["active"] = False
        peer["inputs"]["high_water"] = False
        peer["input_age_seconds"] = 301
        self.assertNotEqual(homeowner_advice(s), "gradual")
        s["station_link"]["active"] = False
        self.assertNotEqual(homeowner_advice(s), "gradual")

    # An unconfirmed fresh request and a queued reminder must recheck a subsequently renewed demand.
    def test_recheck_and_no_invented_recovery(self):
        s = self.state()
        self.assertNotEqual(homeowner_advice(s, confirmed=False), "gradual")
        original = copy.deepcopy(s)
        self.assertEqual(high_water_reminder(s), LAG_CLEARED)
        self.assertEqual(s, original)
        s["inputs"]["s2_request"] = True
        self.assertNotEqual(high_water_reminder(s), LAG_CLEARED)
        self.assertIn("high_water", s["alarms"])

    # A still-open warning episode must not describe a presently raised High Water float.
    def test_status_label_distinguishes_episode_from_current_level(self):
        s = self.state()
        self.assertEqual(
            description("high_water", s),
            "Septic tank level has dropped. The monitor is checking whether the water stays down",
        )
        s["inputs"]["high_water"] = True
        s["high_water_condition"]["active"] = True
        self.assertNotIn("alarm cleared", description("high_water", s))

    # A reminder refreshes an old peer through the existing bounded check before easing advice.
    def test_reminder_reuses_bounded_peer_refresh(self):
        from types import SimpleNamespace
        from threading import RLock
        from unittest.mock import Mock
        from core.homeowner_status import HomeownerStatus

        s = self.state()
        peer = self.state(True)
        peer["input_age_seconds"] = 301
        s["station_link"] = {
            "configured": True,
            "enabled": True,
            "active": True,
            "remote": {"status": peer, "received_mono": 100},
        }
        link = SimpleNamespace(active=True, refresh_notice_peer=Mock(return_value=False))
        e = SimpleNamespace(
            lock=RLock(),
            snapshot=lambda: s,
            station_link=link,
            permission_covers_panel=lambda name: False,
        )
        owner = HomeownerStatus(e)
        info = {"names": ["high_water"], "phase": "remind"}
        self.assertIs(owner.notice_text(info), False)
        link.refresh_notice_peer.assert_called_once()
        peer["input_age_seconds"] = 0
        self.assertEqual(owner.notice_text(info), "LIMIT WATER USE\n  " + LAG_CLEARED)

    # One correctly selected working pump is permitted; two declared OFF pumps are not.
    def test_declared_off_settings(self):
        s = self.state()
        s["pump_modes"] = {"pump1": "auto", "pump2": "off"}
        self.assertEqual(homeowner_advice(s), "gradual")
        s["pump_modes"]["pump1"] = "off"
        self.assertNotEqual(homeowner_advice(s), "gradual")
