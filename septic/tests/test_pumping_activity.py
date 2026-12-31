"""Automatic request attribution, local calendar boundaries and saved history."""

from datetime import datetime
import unittest
from zoneinfo import ZoneInfo

from core.panel_logic import PumpSignals
from core.pumping_activity import PumpingActivity
from core.sms_text import activity_lines
from tests.observations import sample, sand

ZONE = "America/Los_Angeles"
AUTO = {"pump1": "auto", "pump2": "auto"}


# Choose Pacific instants explicitly, including the repeated hour in November.
def wall(iso, fold=0):
    return datetime.fromisoformat(iso).replace(tzinfo=ZoneInfo(ZONE), fold=fold).timestamp()


class ActivityTests(unittest.TestCase):
    # Use the installed input schemas at both stations.
    def setUp(self):
        self.calendar = PumpingActivity(ZONE)
        self.now = wall("2028-02-28T12:00")
        self.mono = 0
        self.previous = None
        self.observe(sample())

    # Advance only the two clocks and the public observation boundary.
    def observe(self, record, step=1, modes=AUTO):
        self.now += step
        self.mono += step
        x = record["inputs"]
        self.calendar.observe(PumpSignals(x, self.previous), modes, self.now, self.mono, step)
        self.previous = x
        return self.calendar.rows[0]

    # Read the message from the same evidence used for the counters.
    def lines(self):
        return activity_lines(
            {
                "pump_activity": self.calendar.summary(self.now, self.mono, True),
                "display_timezone": ZONE,
            }
        )

    # A lag-only shot is extra even if it uses the same motor as the last dose.
    def test_sand_delay_and_cancelled_call(self):
        self.observe(sand(lead_request=True, s1_request=True, pump1_running=True))
        waiting = sand(lead_request=True, stop_supply=True, lag_output=True)
        self.observe(waiting)
        self.assertEqual(self.observe(sand()), [1, 0, 0])
        self.assertNotIn("Extra Pumping (Lag)", self.lines())
        self.observe(waiting)
        shot = sand(
            lead_request=True,
            stop_supply=True,
            lag_output=True,
            s2_request=True,
            pump1_running=True,
        )
        self.assertEqual(self.observe(shot), [1, 1, 0])
        self.assertEqual(self.observe(shot, 1.25), [1, 1, 1250])
        self.assertEqual(self.observe(waiting), [1, 1, 1250])
        self.assertIn("Today: once, 1 second", self.lines())
        self.assertIn("Last pumped 1 second ago.", self.lines())

    # Multiple samples, feedback dropout and a pump handover are one request.
    def test_lift_overlap_and_ambiguous_feedback(self):
        lead = sample(s1_request=True, pump1_running=True)
        self.assertEqual(self.observe(sample(s1_request=True)), [0, 0, 0])
        self.assertEqual(self.observe(lead), [1, 0, 0])
        one = sample(s1_request=True, s2_request=True, pump1_running=True)
        both = sample(s1_request=True, s2_request=True, pump1_running=True, pump2_running=True)
        self.assertEqual(self.observe(one), [1, 0, 0])
        self.assertEqual(self.observe(both), [1, 1, 0])
        self.observe(both)
        self.observe(one)
        self.assertEqual(self.observe(both), [1, 1, 1000])
        self.assertEqual(self.observe(sample(s2_request=True, pump1_running=True)), [1, 1, 2000])
        self.observe(sample())
        self.assertEqual(self.observe(one), [1, 1, 2000])
        self.assertEqual(self.observe(sample(s2_request=True, pump1_running=True)), [1, 1, 2000])
        self.assertNotIn("Pumping now.", self.lines())

    # Never infer automatic pumping from a held float, MAN, missing supply or current alone.
    def test_exclusions_and_single_auto(self):
        for record, modes in [
            (sample(pump1_running=True), AUTO),
            (sample(s1_request=True, pump1_running=True), dict(AUTO, pump1="hand")),
            (sample(s1_request=True, pump1_running=True), dict(AUTO, pump1="unknown")),
            (sample(s2_request=True, pump1_running=True), dict(AUTO, pump2="off")),
            (sample(s2_request=True, pump1_running=True, auto_supply=False), AUTO),
        ]:
            self.assertEqual(self.observe(record, modes=modes), [0, 0, 0])
            self.observe(sample())
        self.observe(sample(s1_request=True, pump1_running=True), modes=dict(AUTO, pump2="off"))
        self.assertEqual(self.calendar.rows, [[1, 0, 0]] * 3)

    # A start belongs to its first day. Duration spans the local calendar boundary.
    def test_midnight_month_and_new_year(self):
        shot = sample(s2_request=True, pump1_running=True)
        for day, expected in [
            ("2028-02-29", [[0, 0, 500], [0, 1, 1500], [0, 1, 1500]]),
            ("2028-03-01", [[0, 0, 500], [0, 0, 500], [0, 1, 1500]]),
            ("2029-01-01", [[0, 0, 500]] * 3),
        ]:
            self.calendar = PumpingActivity(ZONE)
            self.now = wall(day + "T00:00") - 3
            self.observe(sample())
            self.observe(shot)
            self.observe(shot, 1.5)
            self.assertEqual(self.calendar.rows, expected)
            self.assertIn("Currently active for 1 second.", self.lines())
            self.assertIn("Extra Pumping (Lag)", self.lines())

    # The DST discontinuity changes neither elapsed time nor the day key.
    def test_dst_and_clock_correction(self):
        shot = sample(s2_request=True, pump1_running=True)
        for instant in ("2028-03-12T01:59:59", "2028-11-05T01:59:59"):
            self.now = wall(instant) - 2
            self.observe(sample())
            self.observe(shot)
            self.assertEqual(self.observe(shot), [0, 1, 1000])
        self.now -= 86400
        self.observe(sample())
        self.assertIsNone(self.calendar.summary(self.now, self.mono, True))
        self.now += 86400
        self.assertEqual(self.observe(shot), [0, 2, 1000])
        self.assertIn("Some activity may be missing.", self.lines())

    # No invented counts for startup or duration through a missed interval.
    def test_restored_observations(self):
        shot = sample(s2_request=True, pump1_running=True)
        self.observe(shot)
        self.observe(shot)
        self.calendar = PumpingActivity(ZONE, self.calendar.record())
        self.previous = None
        self.assertNotIn("Pumping now.", self.lines())
        self.assertEqual(self.observe(shot, 1800), [0, 1, 1000])
        self.assertEqual(self.observe(shot), [0, 1, 2000])
        self.assertIn("Currently active for at least 1 second.", self.lines())
        self.observe(sample())
        self.assertEqual(self.observe(shot), [0, 2, 2000])
