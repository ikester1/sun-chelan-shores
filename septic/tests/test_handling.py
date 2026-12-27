"""Reminder cadence and compatibility after retiring volunteer acknowledgments."""

import json
from datetime import datetime
import unittest
from tests.private_station import Clock, private_root, standalone
from unittest.mock import patch
from zoneinfo import ZoneInfo
from core.monitoring_engine import Engine
from core.sms_text import status_report
from core.counter_snapshots import checksum
from tests.observations import sample

A, B = "+12065550101", "+12065550102"


class HandlingTests(unittest.TestCase):
    # Isolate all recipients, queued messages, inputs and durable records.
    def setUp(self):
        self.clock = Clock(
            origin=datetime(2026, 11, 18, 7, tzinfo=ZoneInfo("America/New_York")).timestamp()
        )
        self.c = standalone(private_root(self))
        self.c.update(system_name="Lake Equipment", display_timezone="America/New_York")
        self.e = Engine(self.c, clock=self.clock)
        self.log = []
        self.e.subscriptions.command(A, "SUBSCRIBE Bill")
        self.e.subscriptions.command(B, "SUBSCRIBE Morgan")
        self.fresh()

    # Keep ordinary observations fresh while directly isolating the notification state machine.
    def fresh(self):
        self.e.current_mono = self.clock.monotonic()
        self.e.current_sample_valid = True
        self.e.last_good_mono = self.e.current_mono
        self.e.s.update(quality="good", last_good=self.clock.time(), inputs=sample()["inputs"])

    # Advance the test clock without wall-clock sleeping or simulator truth shortcuts.
    def at(self, seconds):
        self.clock.t = seconds
        self.fresh()

    # Complete real queued batches through one fake modem boundary.
    def flush(self):
        def send(number, text, stamp):
            self.log.append((number, text))
            return "TEST_ONLY"

        while self.e.messages.send_one(send, self.e.lock):
            pass

    # Raise a real source-owned incident and deliver its initial warning.
    def warn(self, name="float_sequence"):
        self.e.alarm(name, True, self.clock.time())
        if name in self.e.household.warnings:
            self.at(self.clock.t + 30)
            self.e.send_reminders(self.clock.time(), self.clock.t)
        self.flush()

    # Return one household's actual submissions, not diagnostic queue entries.
    def personal(self):
        return [text for number, text in self.log if number == A]

    # No solicitation, named assignment, or timing change from retired commands.
    def test_no_volunteer_assignment(self):
        self.warn()
        self.assertEqual(len(self.personal()), 1)
        self.assertNotIn("HANDLING", self.personal()[0])
        alarm = self.e.s["alarms"]["float_sequence"]
        deadline = alarm["next_reminder_mono"]
        for sender, text in ((A, "HANDLING"), ("+12065550199", "HANDLING IT"), (A, "OK")):
            self.e.receive_sms(sender, text)
            self.flush()
            self.assertNotIn("handled_by", alarm)
            self.assertEqual(alarm["next_reminder_mono"], deadline)

    # Quiet hours hold reminders only, then coalesce one current message at seven.
    def test_quiet_hours_and_morning(self):
        self.clock.origin = datetime(
            2026, 11, 18, 21, 30, tzinfo=ZoneInfo("America/New_York")
        ).timestamp()
        self.fresh()
        self.warn()
        self.log.clear()
        for seconds in [3600, 7200, 9 * 3600]:
            self.at(seconds)
            self.e.send_reminders(self.clock.time(), seconds)
            self.flush()
            self.assertFalse(self.personal())
        self.at(int(9.5 * 3600))
        self.e.send_reminders(self.clock.time(), self.clock.t)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.at(int(9.5 * 3600) + 1)
        self.e.send_reminders(self.clock.time(), self.clock.t)
        self.flush()
        self.assertEqual(len(self.personal()), 1)

    # Three successful unchanged reminders, not changing time/name, exhaust the cap.
    def test_cap_and_changed_advice(self):
        self.warn()
        self.log.clear()
        for seconds in [3600, 10800, 25200]:
            self.at(seconds)
            self.e.send_reminders(self.clock.time(), seconds)
            self.flush()
        self.assertEqual(len(self.personal()), 3)
        self.log.clear()
        self.at(39600)
        self.e.send_reminders(self.clock.time(), 39600)
        self.flush()
        self.assertFalse(self.personal())
        self.assertEqual(self.e.s["alarms"]["float_sequence"]["repeat_count"], 3)
        self.e.current_sample_valid = False
        self.e.s["quality"] = "unknown"
        self.e.send_reminders(self.clock.time(), 39600)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("Current readings are unavailable", self.personal()[0])

    # High water at night bypasses quiet hours and the normal repeat limit.
    def test_urgent_bypasses_quiet_and_cap(self):
        self.clock.origin = datetime(
            2026, 11, 18, 22, tzinfo=ZoneInfo("America/New_York")
        ).timestamp()
        self.fresh()
        self.warn("high_water")
        self.log.clear()
        self.assertEqual(self.e.s["alarms"]["high_water"]["next_reminder_mono"], 900)
        for seconds in [900, 2700, 6300, 9900, 13500]:
            self.at(seconds)
            self.e.send_reminders(self.clock.time(), seconds)
            self.flush()
        self.assertEqual(len(self.personal()), 5)
        self.assertTrue(all("Please stop all water use" in t for t in self.personal()))

    # Missing controller supply cannot turn a remembered high-water emergency into quiet advice.
    def test_urgent_high_water_with_lost_supply(self):
        state = {
            "quality": "good",
            "inputs": {
                "control_power_ok": False,
                "auto_supply": False,
                "high_water": False,
                "s2_request": False,
            },
            "alarms": {"high_water": {}},
            "input_age_seconds": 0,
            "high_water_condition": {"active": False, "relief": True},
        }
        self.assertTrue(self.e.reminder_policy.urgent("high_water", state))
        state["inputs"].update(control_power_ok=True, auto_supply=True)
        self.assertFalse(self.e.reminder_policy.urgent("high_water", state))
        state["quality"] = "unknown"
        self.assertTrue(self.e.reminder_policy.urgent("high_water", state))

    # Exercise the existing high-water episode with a current local shutoff reading.
    def shutoff_at(self, seconds, voltage=True):
        self.at(seconds)
        self.e.s["inputs"].update(high_water=True, shunt_trip_voltage=voltage)
        self.e.s["high_water_condition"] = {"active": True}

    # Four hours from the last notice, not from each poll.
    def test_shutoff_uses_existing_quiet_capped_reminders(self):
        from core.sms_text import FRESH_WATER_HIGH_WATER

        self.assertEqual(
            FRESH_WATER_HIGH_WATER,
            "The well shutoff signal is still active. Please do not restart the well pump. The septic tank is still too full and needs attention.",
        )
        self.shutoff_at(0)
        self.warn("high_water")
        self.log.clear()
        for seconds in (1, 900, 2700, 6300, 14399):
            self.shutoff_at(seconds)
            self.e.send_reminders(self.clock.time(), seconds)
            self.flush()
            self.assertFalse(self.personal())
        alarm = self.e.s["alarms"]["high_water"]
        self.assertEqual(alarm["next_reminder_mono"], 14400)
        for seconds in (14400, 28800, 43200):
            self.shutoff_at(seconds)
            self.e.send_reminders(self.clock.time(), seconds)
            self.flush()
        self.assertEqual(len(self.personal()), 3)
        self.assertTrue(all(FRESH_WATER_HIGH_WATER in t for t in self.personal()))
        self.assertEqual(alarm["repeat_count"], 3)
        self.shutoff_at(86400)
        self.e.send_reminders(self.clock.time(), 86400)
        self.flush()
        self.assertEqual(len(self.personal()), 3)
        self.assertTrue(status_report(self.e.snapshot()).startswith("STOP WATER USE"))
        # Losing the signal restores urgent reminders even after exhausting the cap.
        self.shutoff_at(86401, False)
        self.e.send_reminders(self.clock.time(), 86401)
        self.flush()
        self.assertEqual(len(self.personal()), 4)
        self.assertIn("Please stop all water use now.", self.personal()[-1])
        self.assertEqual(alarm["next_reminder_mono"], 90001)

    # Loss, malformed or missing optional data, and failed acquisition all undo the delay.
    def test_shutoff_loss_reinstates_urgent_reminder_at_night(self):
        self.clock.origin = datetime(
            2026, 11, 18, 22, tzinfo=ZoneInfo("America/New_York")
        ).timestamp()
        self.shutoff_at(0)
        self.warn("high_water")
        self.log.clear()
        self.e.send_reminders(self.clock.time(), 0)
        self.shutoff_at(14400)
        self.e.send_reminders(self.clock.time(), 14400)
        self.flush()
        self.assertFalse(self.personal())
        for offset, voltage in enumerate((False, None, "true", True)):
            seconds = 14401 + offset * 2
            self.shutoff_at(seconds, True)
            self.e.send_reminders(self.clock.time(), seconds)
            self.shutoff_at(seconds + 1, voltage)
            if voltage is None:
                self.e.s["inputs"].pop("shunt_trip_voltage")
            elif voltage is True:
                self.e.s["quality"] = "unknown"
                self.e.current_sample_valid = False
            self.e.send_reminders(self.clock.time(), seconds + 1)
            self.flush()
            self.assertEqual(len(self.personal()), offset + 1)
            self.assertIn("Please stop all water use now.", self.personal()[-1])

    # A quiet-hours hold coalesces to one current reminder the next morning.
    def test_shutoff_quiet_hours_coalesce(self):
        from core.sms_text import FRESH_WATER_HIGH_WATER

        self.clock.origin = datetime(
            2026, 11, 18, 18, tzinfo=ZoneInfo("America/New_York")
        ).timestamp()
        self.shutoff_at(0)
        self.warn("high_water")
        self.log.clear()
        for seconds in (14400, 28800, 46799):
            self.shutoff_at(seconds)
            self.e.send_reminders(self.clock.time(), seconds)
            self.flush()
            self.assertFalse(self.personal())
        self.shutoff_at(46800)
        self.e.send_reminders(self.clock.time(), 46800)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn(FRESH_WATER_HIGH_WATER, self.personal()[0])

    # A restored slow deadline never substitutes for a current shutoff reading.
    def test_shutoff_restart_requires_new_evidence(self):
        self.shutoff_at(0)
        self.warn("high_water")
        self.shutoff_at(14400)
        self.e.send_reminders(self.clock.time(), 14400)
        self.flush()
        self.e.episodes.flush()
        self.e = Engine(self.c, clock=self.clock)
        self.log.clear()
        self.assertEqual(self.e.s["alarms"]["high_water"]["repeat_count"], 1)
        self.shutoff_at(14401, False)
        self.e.alarm("high_water", True, self.clock.time())
        self.e.send_reminders(self.clock.time(), 14401)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("Please stop all water use now.", self.personal()[0])

    # A restart after the original due time rebases from the last warning, not the reboot.
    def test_shutoff_rebase_after_long_downtime(self):
        from core.sms_text import FRESH_WATER_HIGH_WATER

        self.shutoff_at(0)
        self.warn("high_water")
        self.e.episodes.flush()
        self.clock.t = 14400
        self.e = Engine(self.c, clock=self.clock)
        self.log.clear()
        self.shutoff_at(14400)
        self.e.alarm("high_water", True, self.clock.time())
        self.e.send_reminders(self.clock.time(), 14400)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn(FRESH_WATER_HIGH_WATER, self.personal()[0])

    # Queued text must not claim the supply is off using old readings.
    def test_shutoff_reminder_rechecks_observations_before_send(self):
        self.shutoff_at(0)
        self.warn("high_water")
        self.log.clear()
        self.shutoff_at(14400)
        self.e.send_reminders(self.clock.time(), 14400)
        self.e.s["quality"] = "unknown"
        self.e.current_sample_valid = False
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("Please stop all water use now.", self.personal()[0])
        self.assertNotIn("The fresh water is turned off.", self.personal()[0])

    # The assumed shutoff is local Lakeside evidence, never a Sand Filter policy.
    def test_shutoff_does_not_slow_sand_filter_or_unpowered_controller(self):
        self.shutoff_at(0)
        state = self.e.snapshot()
        self.assertFalse(self.e.reminder_policy.urgent("high_water", state))
        self.assertTrue(
            self.e.reminder_policy.urgent("high_water", {**state, "panel_profile": "sand_filter"})
        )
        state["inputs"]["control_power_ok"] = False
        self.assertTrue(self.e.reminder_policy.urgent("high_water", state))

    # Reminder suppression must not add full-report work to every native/fast simulator poll.
    def test_healthy_and_capped_polls_do_not_build_snapshots(self):
        with patch.object(
            self.e, "snapshot", side_effect=AssertionError("unnecessary report snapshot")
        ):
            self.e.send_reminders(self.clock.time(), 0)
        self.warn()
        alarm = self.e.s["alarms"]["float_sequence"]
        alarm["repeat_signature"] = self.e.reminder_policy.signature(
            "float_sequence", self.e.s, True
        )
        alarm["repeat_count"] = 3
        self.at(3600)
        with patch.object(self.e, "snapshot", side_effect=AssertionError("capped report snapshot")):
            self.e.send_reminders(self.clock.time(), 3600)

    # Failed/retried logical batches consume no successful-reminder count.
    def test_failed_batch_and_retry_do_not_consume_cap(self):
        self.warn()
        self.at(3600)
        self.e.send_reminders(self.clock.time(), 3600)

        def fail(*args):
            raise OSError("test send failure")

        while self.e.messages.send_one(fail, self.e.lock):
            pass
        self.assertEqual(self.e.s["alarms"]["float_sequence"].get("repeat_count", 0), 0)
        self.at(3630)
        self.flush()
        self.assertEqual(self.e.s["alarms"]["float_sequence"]["repeat_count"], 1)

    # Restart preserves metadata in the existing file, and version one remains readable.
    def test_restart_and_old_record_migration(self):
        self.warn()
        self.e.episodes.flush()
        path = self.e.episodes.path
        saved = json.loads(path.read_text())
        self.assertEqual(saved["payload"]["version"], 2)
        saved["payload"]["alarms"]["float_sequence"]["handled_by"] = "Bill"
        saved["crc32"] = checksum(saved["payload"])
        path.write_text(json.dumps(saved))
        self.at(40)
        restored = Engine(self.c, clock=self.clock)
        self.assertNotIn("handled_by", restored.s["alarms"]["float_sequence"])
        self.assertEqual(
            restored.s["alarms"]["float_sequence"]["next_reminder_at"], self.clock.origin + 3600
        )
        saved["payload"]["version"] = 1
        for alarm in saved["payload"]["alarms"].values():
            for key in ["handled_by", "repeat_signature", "repeat_count"]:
                alarm.pop(key, None)
        saved["crc32"] = checksum(saved["payload"])
        path.write_text(json.dumps(saved))
        legacy = Engine(self.c, clock=self.clock)
        self.assertIsNone(legacy.episodes.error)
        self.assertIn("float_sequence", legacy.s["alarms"])

    # Retry text retains its elapsed timestamp, avoiding endless relay cancellation.
    def test_reminder_preparation_time_is_stable(self):
        self.warn()
        self.at(3600)
        self.e.send_reminders(self.clock.time(), 3600)
        record = next(item[2] for item in self.e.messages.pending if item[2].get("_prepare"))
        first = record["_prepare"]()
        self.at(3700)
        self.assertEqual(first, record["_prepare"]())
