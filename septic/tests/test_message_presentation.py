"""Approved presentation semantics, independent of controller thresholds and delivery."""

from datetime import datetime, timezone
import unittest
import xml.etree.ElementTree as ET
from core import sms_text as text
from targets.simulator.introduction_preview import image


class MessagePresentationTests(unittest.TestCase):
    # Indentation is idempotent and blank lines start another heading, without affecting wire frames.
    def test_report_blocks_indent_two_spaces(self):
        expected = "Station\n  Reading\n  Detail\n\nMonitor\n  Healthy"
        self.assertEqual(
            text.report_text(["Station", "Reading", "  Detail", "", "Monitor", "Healthy"]), expected
        )
        self.assertEqual(text.report_text(expected.splitlines()), expected)

    # HELP teaches literal examples while keeping public and restricted discovery separate.
    def test_plain_help_has_no_manual_page_notation(self):
        config = {"partner": {"number": "+12065550181", "name": "Other Site"}}
        guest = text.help_reply(config, member=False, admin=False, recovering=False, replica=False)
        self.assertEqual(
            [line for line in guest.splitlines() if not line.startswith(" ")],
            ["STATUS", "SUBSCRIBE Pat", "Use your name for Pat."],
        )
        self.assertIn("Warnings & weekly texts", guest)
        for admin in (False, True):
            options = dict(member=True, admin=admin, recovering=False, replica=False, name="Bill")
            reply = text.help_reply(config, **options)
            self.assertTrue(reply.startswith("Subscribed as Bill.\n"))
            self.assertNotRegex(reply, r"[<>\[\]|]")
            self.assertIn("UNSUBSCRIBE\n  Stop automatic messages", reply)
            lines = set(reply.splitlines())
            self.assertTrue({"STATUS", "STATUS DETAILS", "LIST", "PLUMBER", "UPDATES OFF"} <= lines)
            self.assertFalse({"MORE", "HELP", "REBOOT", "HANDLING", "PUMP 1 OFF"} & lines)
            for command in ("SERVICE", "ADMIN"):
                self.assertEqual(command in lines, admin)
            if not admin:
                self.assertEqual(
                    text.help_reply(config, menu="SERVICE", **options), text.ADMINISTRATOR_REQUIRED
                )
            pumps = text.help_reply(config, menu="PUMPS", **options)
            self.assertEqual("PUMP 1 OFF" in pumps, admin)
            self.assertEqual("cannot run pumps" in pumps, admin)

    # Preserve any active water restriction when a pump warning ends.
    def test_pumping_recovery_uses_the_same_household_message_for_each_cause(self):
        for name in text.PUMPING_PROBLEM_ALARMS:
            self.assertEqual(text.alarm_message(name, "clear"), "The pump warning has cleared.")
        state = {"quality": "good", "input_age_seconds": 0, "alarms": {"high_water": {}}}
        self.assertEqual(
            text.alarm_message("pump1_unexpected_running", "clear", state=state),
            text.STOP_WATER_USE + " The pump warning at this station has cleared.",
        )
        self.assertIn(
            "You can resume normal water use unless the plumber or homeowners have advised otherwise.",
            text.RECOVERED,
        )

    # Display uses configured station time, including daylight saving and explicit UTC fallback.
    def test_local_timestamps(self):
        summer = datetime(2026, 7, 1, 19, 30, tzinfo=timezone.utc).timestamp()
        winter = datetime(2026, 11, 18, 20, 30, tzinfo=timezone.utc).timestamp()
        self.assertIn("12:30 PM PDT", text.display_timestamp(summer, "America/Los_Angeles"))
        self.assertIn("12:30 PM PST", text.display_timestamp(winter, "America/Los_Angeles"))
        self.assertIn("8:30 PM UTC", text.display_timestamp(winter, "Invalid/Zone"))
        self.assertEqual(text.display_timestamp(None), "Unavailable")

    # Starts and energized-indication runtime have explicit labels rather than ambiguous cycles.
    def test_totals_are_labelled(self):
        result = text.report_text(
            [
                "Totals",
                *text.pump_totals_lines(
                    {"pumps": {"pump1": {"starts": 1200, "observed_runtime_seconds": 259200}}}
                ),
            ]
        )
        self.assertIn("  Starts: 1,200; Runtime: 3 days", result)
        self.assertIn("  Average per start: 3.6 min", result)
        self.assertNotIn("cycles", result)
        self.assertFalse(any(line.startswith("   ") for line in result.splitlines()))

    # The welcome preview is static XML from actual advice, with escaped configured identity.
    def test_preview_uses_production_advice(self):
        root = ET.fromstring(image("Lift & Lakeside"))
        visible = " ".join(root.itertext())
        self.assertIn("Lift & Lakeside", visible)
        self.assertIn("The septic tank level is higher than usual.", visible)
        self.assertIn("Please limit water use and put off showers", visible)
        self.assertNotIn("A septic tank is too full.", visible)
        self.assertNotIn("script", image("Lift & Lakeside"))
