"""Shared human-readable interval policy, including all SMS duration contexts."""

import unittest
from core.intervals import format_interval
from core.sms_text import local_status_message as status_message, alarm_message


class IntervalTests(unittest.TestCase):
    # Check unit boundaries pluralization and precision.
    def test_unit_boundaries_pluralization_and_precision(self):
        cases = (
            (0, "less than 1 second"),
            (0.5, "less than 1 second"),
            (1, "1 second"),
            (59.99, "59 seconds"),
            (60, "1 minute"),
            (125, "2 minutes"),
            (3599, "59 minutes"),
            (3600, "1 hour"),
            (8999, "2 hours"),
            (86399, "23 hours"),
            (86400, "1 day"),
            (604799, "6 days"),
            (604800, "1 week"),
            (3 * 604800 + 2 * 86400 + 47, "3 weeks"),
        )
        for seconds, expected in cases:
            with self.subTest(seconds=seconds):
                self.assertEqual(format_interval(seconds), expected)
        self.assertEqual(format_interval(125, abbreviated=True), "2 min")
        self.assertEqual(format_interval(8, abbreviated=True), "8 sec")
        self.assertEqual(format_interval(7201, abbreviated=True), "2 hours")
        self.assertEqual(format_interval(1209600, abbreviated=True), "2 weeks")

    # Check bad inputs and negative clock difference.
    def test_bad_inputs_and_negative_clock_difference(self):
        self.assertEqual(format_interval(-1), "less than 1 second")
        for value in (None, True, "60", float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                format_interval(value)

    # Check all status durations use the same coarse week unit.
    def test_all_status_durations_use_the_same_coarse_week_unit(self):
        age = 3 * 604800 + 2 * 86400 + 47
        now = age + 1000
        state = {
            "quality": "good",
            "generated_at": now,
            "monitor_active_seconds": age,
            "alarms": {},
            "last_abnormal": {
                "name": "high_water",
                "detected_at": 1000,
                "cleared_at": 1001,
                "description": "The wastewater level rose unusually high.",
            },
            "pumps": {
                "pump1": {
                    "running": True,
                    "current_observed_run_seconds": age,
                    "run_start_observed": True,
                },
                "pump2": {"running": False, "last_seen_running": 1000},
            },
            "inputs": {
                "high_water": False,
                "lead_request": True,
                "s2_request": False,
                "s1_request": False,
                "control_power_ok": True,
                "auto_supply": True,
            },
            "float_states": {
                "high_water": {"value": False, "age_seconds": age, "change_observed": True}
            },
        }
        text = status_message(state)
        self.assertNotIn("Monitor Active", text)
        self.assertIn("detected 3 weeks ago", text)
        self.assertIn("Pump 1: running 3 weeks", text)
        self.assertIn("Pump 2: stopped, last ran 3 weeks ago", text)
        self.assertIn("High Water alarm: OFF for 3 weeks", text)
        self.assertNotIn("47 sec", text)
        self.assertNotIn("23 days", text)
        self.assertNotIn("and 2 days", text)
        alert = alarm_message("pump1_long_run", "raise", state=state)
        self.assertEqual(
            alert, "A septic pump is running longer than usual. A plumber should check it."
        )
        state["lag_operation"] = {"observed_seconds": age}
        self.assertEqual(
            alarm_message("lag_float", "raise", state=state),
            "The septic tank level is higher than usual. Please limit water use and put off showers, laundry and dishwashing.",
        )


if __name__ == "__main__":
    unittest.main()
