"""Presentation ownership and evidence boundaries, not a duplicate message catalogue."""

import unittest
from core import sms_text
from tools.check_message_ownership import check, violations
from tools.guide_examples import sysinfo_example


class MessageOwnershipTests(unittest.TestCase):
    def test_production_boundaries_have_no_inline_prose(self):
        self.assertEqual(check(), [])

    def test_guard_rejects_scattered_replies_and_delivery_prose(self):
        for source, file in [
            ('def command(self):\n return "Please subscribe first"', "subscriptions.py"),
            ('engine.sms(now, "Please check the system")', "new_observer.py"),
            (
                'def report(self):\n text = "Please check the system"\n self.sms(now, text)',
                "new_observer.py",
            ),
            (
                'NOTICE = "Please check the system"\ndef report(self):\n self.sms(now, NOTICE)',
                "new_observer.py",
            ),
            ('reply = "A new message"', "new_observer.py"),
            ('self.tell("Pairing did not finish")', "pairing.py"),
        ]:
            self.assertTrue(violations(source, file))
        self.assertFalse(
            violations("engine.sms(now, wording.message(snapshot))", "new_observer.py")
        )

    def test_controller_wording_does_not_claim_physical_lead_position(self):
        state = {
            "quality": "good",
            "inputs": {
                "high_water": False,
                "lead_request": True,
                "s1_request": False,
                "s2_request": False,
                "control_power_ok": True,
                "auto_supply": True,
            },
        }
        text = "\n".join(sms_text.float_lines(state))
        for value in (
            "Pumping cycle: ACTIVE",
            "Scheduled pumping signal: OFF",
            "Between pumping intervals.",
        ):
            self.assertIn(value, text)
        for value in ("S1", "S2", "latched", "Lead float: UP", "needed", "dose"):
            self.assertNotIn(value, text)
        for key in ("s2_request", "control_power_ok", "auto_supply"):
            other = {**state, "inputs": {**state["inputs"], key: key == "s2_request"}}
            self.assertNotIn("Between pumping intervals.", "\n".join(sms_text.float_lines(other)))
        self.assertNotIn(
            "Between pumping intervals.",
            "\n".join(sms_text.float_lines({**state, "quality": "bad"})),
        )

    def test_sand_lag_and_delayed_additional_request_are_not_collapsed(self):
        state = {
            "quality": "good",
            "panel_profile": "sand_filter",
            "inputs": {
                "high_water": False,
                "lag_output": True,
                "lead_request": True,
                "s1_request": False,
                "s2_request": False,
                "stop_supply": True,
                "redundant_off_float": True,
                "control_power_ok": True,
                "auto_supply": True,
            },
        }
        text = "\n".join(sms_text.float_lines(state))
        self.assertIn("Lag demand: ON", text)
        self.assertIn("Additional pumping signal: OFF", text)
        self.assertNotIn("Between pumping intervals.", text)

    def test_shared_off_statement_and_nonduplicated_sysinfo(self):
        state = {"quality": "good", "pumps": {}, "pump_modes": {"pump1": "auto", "pump2": "off"}}
        sentence = sms_text.manually_off(2)
        self.assertEqual(sms_text.pump_setting_notice(2, "off", 1), sentence)
        self.assertIn(sentence, sms_text.pump_lines(state))
        self.assertEqual(sms_text.pump_off_text(state), sentence)
        text = sysinfo_example()
        self.assertNotIn("Tank and Controller", text)
        self.assertNotIn("Approximate Pump Totals", text)
        self.assertEqual(text.count("Regular Pumping"), 2)
        self.assertEqual(text.count("Extra Pumping (Lag)"), 1)
        self.assertIn("This year: 23 times, 1 hour 12 minutes", text)
        self.assertNotIn("Link Between Monitors", text)
        self.assertNotIn("last verified", text)
        self.assertIn(" working.", text)
        self.assertNotIn("Lag demand:", text)
        self.assertNotIn("Additional pumping signal:", text)
        self.assertNotIn("Septic System Status", text)
        self.assertNotIn("S1", text)
        self.assertNotIn("S2", text)

    def test_generated_subscription_confirmations_keep_station_identification(self):
        for reply in (
            sms_text.subscribed_reply("Morgan"),
            sms_text.subscription_renamed("Morgan"),
            sms_text.subscription_unchanged({"n": {"name": "Morgan"}}, "n"),
        ):
            self.assertEqual(
                sms_text.sms_text(reply, {"system_name": "Hill Equipment"}),
                "Hill Equipment\n" + reply,
            )
        failure = sms_text.SUBSCRIBER_NAME_IN_USE
        self.assertEqual(
            sms_text.sms_text(failure, {"system_name": "Hill Equipment"}),
            "Hill Equipment\n" + failure,
        )

    def test_preview_exercises_production_messages(self):
        from tools.preview_messages import examples

        values = examples()
        for key in (
            "STATUS DETAILS NORMAL",
            "HELP SUBSCRIBER",
            "HELP ADMINISTRATOR",
            "TEXT ACK",
            "PING FAILURE",
            "STATUS NORMAL",
        ):
            self.assertTrue(values[key])
        self.assertEqual(
            values["LEVEL NORMAL"], "Sun Chelan Shores - Lift Station\n" + sms_text.RECOVERED
        )
