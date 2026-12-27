"""Virtual-clock checks for notification backoff, independent of sensor timing.

No sleeps, real SMS or Modbus. Direct alarm calls isolate the notification
policy; the remaining suite exercises normal polling and condition detection.
"""

from core.configuration import load as load_template
import copy
import tempfile
import unittest
from core.monitoring_engine import Engine
from core.alarm_reminders import ReminderPolicy

CONFIG = load_template("targets/simulator/config.json")
CONFIG.update(
    station_role="standalone",
    partner={"number": ""},
    simulator_partner_port=None,
    simulator_peer_number="",
)


class ReminderTests(unittest.TestCase):
    # Run setUp.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        self.c = copy.deepcopy(CONFIG)
        self.c["volatile_directory"] = self.temp.name
        self.c["counter_snapshot_directory"] = self.temp.name + "/counter-snapshots"
        self.c.pop("subscriptions_file", None)
        self.e = Engine(self.c)
        self.e.current_sample_valid = True
        self.e.s["inputs"] = {
            "control_power_ok": True,
            "auto_supply": True,
            "s2_request": False,
            "lead_request": False,
            "high_water": False,
        }

    # Run alarm.
    def alarm(self, name, when, active=True):
        self.e.current_mono = when
        self.e.alarm(name, active, 100000 + when)

    # Run send.
    def send(self, when, wall=None):
        self.e.send_reminders(100000 + when if wall is None else wall, when)

    # Check high water initial immediate then 15 30 60 minute cap.
    def test_high_water_initial_immediate_then_15_30_60_minute_cap(self):
        self.alarm("high_water", 0)
        self.assertEqual(len(self.e.outbox), 1)
        for boundary in (900, 2700, 6300, 9900):
            before = len(self.e.outbox)
            self.send(boundary - 0.01)
            self.assertEqual(len(self.e.outbox), before)
            self.send(boundary)
            self.assertEqual(len(self.e.outbox), before + 1)
        self.assertEqual(self.e.s["alarms"]["high_water"]["reminders_sent"], 4)
        self.assertEqual(self.e.s["alarms"]["high_water"]["next_reminder_mono"], 13500)

    # Check other warning hour two hours four hour cap.
    def test_other_warning_hour_two_hours_four_hour_cap(self):
        self.alarm("float_sequence", 0)
        self.send(30)
        for boundary in (3600, 10800, 25200, 39600):
            before = len(self.e.outbox)
            self.send(boundary - 1)
            self.assertEqual(len(self.e.outbox), before)
            self.send(boundary)
            self.assertEqual(len(self.e.outbox), before + 1)
        self.assertEqual(self.e.s["alarms"]["float_sequence"]["next_reminder_mono"], 54000)

    # Check due related warnings are one message without generic duplicate.
    def test_due_related_warnings_are_one_message_without_generic_duplicate(self):
        self.alarm("pump_response_mismatch", 0)
        self.alarm("pump1_unexpected_running", 0)
        self.alarm("float_sequence", 0)
        self.send(30)
        before = len(self.e.outbox)
        self.send(3600)
        self.assertEqual(len(self.e.outbox), before + 1)
        message = self.e.outbox[-1]["message"]
        self.assertIn("A plumber should check the septic pump", message)
        self.assertIn("The monitor can't reliably tell how full the septic tank is", message)
        self.assertNotIn("A septic pump did not respond as expected", message)
        self.assertEqual(self.e.s["alarms"]["pump_response_mismatch"]["reminders_sent"], 0)

    # Check new high water bypasses existing backoff.
    def test_new_high_water_bypasses_existing_backoff(self):
        self.alarm("float_sequence", 0)
        self.send(30)
        self.send(3600)
        before = len(self.e.outbox)
        self.alarm("high_water", 3700)
        self.assertEqual(len(self.e.outbox), before + 1)
        self.assertIn("A septic tank is too full.", self.e.outbox[-1]["message"])
        self.assertEqual(self.e.s["alarms"]["high_water"]["next_reminder_mono"], 4600)

    # Check clear stops repeats and recurrence starts new schedule.
    def test_clear_stops_repeats_and_recurrence_starts_new_schedule(self):
        self.alarm("high_water", 0)
        self.send(900)
        self.alarm("high_water", 901, active=False)
        self.send(961)  # Delivery settles for another minute.
        before = len(self.e.outbox)
        self.send(10000)
        self.assertEqual(len(self.e.outbox), before)
        self.alarm("high_water", 10001)
        self.assertEqual(len(self.e.outbox), before + 1)
        self.assertEqual(self.e.s["alarms"]["high_water"]["reminders_sent"], 0)
        self.assertEqual(self.e.s["alarms"]["high_water"]["next_reminder_mono"], 10901)

    # Check wall clock jumps and late poll do not burst.
    def test_wall_clock_jumps_and_late_poll_do_not_burst(self):
        self.alarm("high_water", 0)
        self.send(899, wall=999999999)
        self.assertEqual(len(self.e.outbox), 1)
        self.send(900, wall=1)
        self.assertEqual(len(self.e.outbox), 2)
        self.send(100000)
        self.assertEqual(len(self.e.outbox), 3)
        self.assertEqual(self.e.s["alarms"]["high_water"]["next_reminder_mono"], 103600)
        self.send(100000)
        self.assertEqual(len(self.e.outbox), 3)

    # Check unknown condition reminder preserves uncertainty.
    def test_unknown_condition_reminder_preserves_uncertainty(self):
        self.alarm("high_water", 0)
        self.e.current_sample_valid = False
        self.send(900)
        self.assertIn("make sure someone has called the plumber", self.e.outbox[-1]["message"])
        self.assertNotIn("wastewater level is unusually high", self.e.outbox[-1]["message"])

    # Check status request does not acknowledge or reset schedule.
    def test_status_request_does_not_acknowledge_or_reset_schedule(self):
        self.alarm("high_water", 0)
        before = self.e.s["alarms"]["high_water"].copy()
        self.e.receive_sms("TEST_RECIPIENT", "STATUS")
        self.assertEqual(before, self.e.s["alarms"]["high_water"])

    # Check policy rejects bad intervals.
    def test_policy_rejects_bad_intervals(self):
        for values in ([], [0], [-1], [60, 30], [True], [float("inf")]):
            settings = copy.deepcopy(self.c["reminders"])
            settings["warning_intervals_seconds"] = values
            with self.assertRaises(ValueError):
                ReminderPolicy(settings)


if __name__ == "__main__":
    unittest.main()
