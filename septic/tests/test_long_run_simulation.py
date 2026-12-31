"""Endurance checks, with multi-year scenarios available only on explicit selection."""

from datetime import date, datetime, time, timedelta
from pathlib import Path
import tempfile
import os
import json
import shutil
import unittest
from unittest.mock import patch
from tests.status_expectations import BOTH_HEALTHY, LIFT_WEEKLY, LOCAL_HEALTHY
from tools.long_run_simulation import run
from targets.simulator.scheduler import Schedule
from tests.lift_fixture import HIGH_WATER, LiftStationHarness
from tests.station_fixture import OTHER, OWNER


# Preserve small inspectable reports only when an explicitly requested run selects an output directory.
def save_requested_report(name, result, source):
    destination = os.environ.get("SEPTIC_TEST_REPORT_DIR")
    if not destination:
        return
    folder = Path(destination) / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    for path in Path(source).glob("*status.txt"):
        shutil.copyfile(path, folder / path.name)


class LongRunSimulationTests(unittest.TestCase):
    # The communications stress fixture must not manufacture contradictory float demands.
    def test_high_water_fixture_has_consistent_panel_signals(self):
        from tools.paired_long_run_simulation import sand_alarm_record
        from core.panel_inputs import sequence_conflicts

        for pump in ("pump1", "pump2"):
            wet = sand_alarm_record(pump, True)["inputs"]
            self.assertEqual(sequence_conflicts(wet, True), [])
            self.assertTrue(wet["s1_request"])
            self.assertTrue(wet[pump + "_running"])
            dry = sand_alarm_record(pump, False)["inputs"]
            self.assertFalse(dry["high_water"])
            self.assertFalse(dry["s1_request"])

    # Check compressed idle matches full polling on dst day.
    def test_compressed_idle_matches_full_polling_on_dst_day(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = dict(
                days=1,
                seed=42,
                schedule=Schedule.for_run(),
                active_probability=1,
                max_cycles=2,
                restart_days=0,
                start=date(2026, 3, 8),
            )
            fast = run(Path(directory) / "fast", **settings)
            full = run(Path(directory) / "full", compress_idle=False, **settings)
            self.assertTrue(fast["passed"], fast["issues"])
            self.assertTrue(full["passed"], full["issues"])
            for field in ("pump_totals", "messages", "active_days", "idle_days", "snapshot_writes"):
                self.assertEqual(fast[field], full[field])
            snapshot_names = sorted(
                path.name for path in (Path(directory) / "fast").glob("counters-*.txt")
            )
            self.assertEqual(
                snapshot_names,
                sorted(path.name for path in (Path(directory) / "full").glob("counters-*.txt")),
            )
            for name in ["messages.jsonl", "final-status.txt"] + snapshot_names:
                self.assertEqual(
                    (Path(directory) / "fast" / name).read_bytes(),
                    (Path(directory) / "full" / name).read_bytes(),
                )
            self.assertGreater(fast["compressed_idle_polls"], 80000)

    # Check idle weekly messages restarts and output not overwritten.
    def test_idle_weekly_messages_restarts_and_output_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result"
            result = run(output, days=15, active_probability=0, restart_days=5)
            self.assertTrue(result["passed"], result["issues"])
            self.assertEqual(result["messages"], {"startup": 0, "periodic": 2, "warning": 0})
            self.assertEqual(result["idle_days"], 15)
            self.assertEqual(result["pump_totals"]["pump1"]["starts"], 0)
            self.assertEqual(result["snapshot_files"], 2)
            with self.assertRaises(FileExistsError):
                run(output, days=1)

    # Run scenario two year random operation with restarts.
    def scenario_two_year_random_operation_with_restarts(self):
        # Deliberately not named test_*: normal unittest discovery must not run
        # this scenario. run_tests.py adds it only with --include-multi-year.
        # Include a leap day and both Pacific DST changes in each year. Seeded
        # activity is repeatable; all files are isolated and removed afterward.
        start, end = date(2027, 1, 1), date(2029, 1, 1)
        with tempfile.TemporaryDirectory() as directory:
            result = run(
                Path(directory) / "two-years", days=(end - start).days, seed=42, start=start
            )
            save_requested_report("standalone-two-years", result, Path(directory) / "two-years")
            self.assertTrue(result["passed"], result["issues"])
            self.assertEqual(result["days"], 731)
            self.assertEqual(result["end_exclusive"], end.isoformat())
            self.assertEqual(result["restarts"], 2)
            self.assertGreater(result["active_days"], 0)
            self.assertGreater(result["idle_days"], 0)
            self.assertEqual(result["messages"], {"startup": 0, "periodic": 104, "warning": 0})
            for pump in result["pump_totals"].values():
                self.assertGreater(pump["starts"], 0)

    # Normal Lift Station service continues across a season of active and quiet days.
    def test_unpaired_lift_station_runs_fourteen_weeks_without_a_peer(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run(
                Path(directory) / "lift-only",
                days=98,
                start=date(2026, 10, 18),
                active_probability=0.5,
                max_cycles=2,
                restart_days=28,
            )
            self.assertTrue(result["passed"], result["issues"])
            self.assertEqual(result["restarts"], 3)
            self.assertEqual(result["messages"], {"startup": 0, "periodic": 14, "warning": 0})
            self.assertGreater(result["active_days"], 0)
            self.assertGreater(result["idle_days"], 0)
            for pump in result["pump_totals"].values():
                self.assertGreater(pump["starts"], 0)

    def check_lift_alarm(self, h: LiftStationHarness, first_high: int) -> None:
        """Check both confirmation edges and the earliest permitted recovery poll."""
        from core.sms_text import RECOVERED, ALARM_TEXT

        h.delivered.clear()
        h.tick(first_high, HIGH_WATER)
        self.assertNotIn("high_water", h.lift.s["alarms"])
        self.assertFalse(any("STOP WATER USE" in text for _, text, _ in h.delivered))
        h.tick(first_high + 1, HIGH_WATER)
        warning = "STOP WATER USE\n  " + ALARM_TEXT["high_water"][1].splitlines()[0]
        self.assertCountEqual(
            [number for number, text, _ in h.delivered if warning in text], [OWNER, OTHER]
        )
        # Two normal polls establish clearance. Allow five minutes and one more to settle.
        confirmed = first_high + 3
        due = confirmed + 300 + 60
        for second in range(first_high + 2, due):
            h.tick(second)
        self.assertFalse(any(RECOVERED in text for _, text, _ in h.delivered))
        h.tick(due)
        self.assertNotIn("high_water", h.lift.s["alarms"])

    # Visit each Wednesday deadline and use uninterrupted samples for every alarm recovery.
    def exercise_lift_only(self, h, weeks, alarm_weeks):
        from core.sms_text import RECOVERED
        from tools.long_run_simulation import ZONE

        h.tick(0)
        h.enroll()
        expected = h.lift.subscriptions.cached_records()
        start = datetime.fromtimestamp(h.clock.epoch, ZONE).date()
        start += timedelta(days=(2 - start.weekday()) % 7)
        for week in range(weeks):
            due = datetime.combine(start + timedelta(weeks=week), time(10), ZONE)
            second = int(due.timestamp() - h.clock.epoch)
            if week and week % 8 == 0:
                h.restart()
            h.delivered.clear()
            # A week-long jump breaks confirmation. Reestablish readings before 10 AM.
            h.tick(second - 2)
            h.tick(second - 1)
            h.tick(second)
            h.tick(second + 1)
            check_ins = [
                (number, message)
                for number, message, _ in h.delivered
                if message.partition("\n")[0].endswith("Weekly Update")
            ]
            self.assertEqual(len(check_ins), 1, due)
            self.assertEqual(check_ins[0][0], OWNER)
            self.assertIn(LIFT_WEEKLY, check_ins[0][1])
            self.assertNotIn("Sand Filter", check_ins[0][1])
            if week in alarm_weeks:
                self.check_lift_alarm(h, second + 2)
                self.assertCountEqual(
                    [
                        number
                        for number, text, _ in h.delivered
                        if text.partition("\n")[2] == RECOVERED
                    ],
                    [OWNER, OTHER],
                )
            if week == 12:
                h.text(OTHER, "SUBSCRIBE Riley")
                expected[OTHER]["name"] = "Riley"
            self.assertEqual(h.lift.subscriptions.cached_records(), expected, due)
            self.assertFalse(h.lift.station_link.enabled, due)
            self.assertFalse(h.wire, due)
        for pump in h.lift.s["pumps"].values():
            self.assertEqual(pump["starts"], len(alarm_weeks))

    # The optional long suite keeps the Lift Station isolated for the whole two-year run.
    def scenario_two_year_lift_only_warnings_and_recovery(self):

        with tempfile.TemporaryDirectory(dir="/dev/shm") as directory:
            h = LiftStationHarness(Path(directory), schedule=Schedule.for_run())
            self.exercise_lift_only(h, weeks=104, alarm_weeks=range(3, 104, 12))
            h.delivered.clear()
            h.text(OWNER, "STATUS")
            h.tick(h.clock.seconds + 1)
            self.assertEqual(len(h.delivered), 1)
            number, report, _ = h.delivered[0]
            self.assertEqual(number, OWNER)
            self.assertIn(LOCAL_HEALTHY, report)
            self.assertNotIn("Sand Filter", report)
            self.assertFalse(h.wire)
            save_requested_report(
                "lift-only-two-years",
                {"passed": True, "weeks": 104, "schedule_seed": h.schedule.seed},
                directory,
            )

    # Commission Sand Filter normally after six months of Lift Station-only service.
    def test_lift_station_keeps_serving_households_until_late_pairing(self):

        with tempfile.TemporaryDirectory(dir="/dev/shm") as directory:
            h = LiftStationHarness(Path(directory), schedule=Schedule.for_run())
            self.exercise_lift_only(h, weeks=26, alarm_weeks=(3, 15, 25))
            expected = h.lift.subscriptions.cached_records()
            h.install_peer()
            for engine in (h.lift, h.peer):
                self.assertTrue(engine.station_link.active)
                self.assertEqual(engine.subscriptions.cached_records(), expected)
            self.assertTrue(h.peer.subscriptions.read_only)
            self.assertFalse(h.lift.subscriptions.read_only)
            # Pairing adds peer evidence; it does not reset local counters or require resubscribing.
            self.assertEqual(h.lift.s["pumps"]["pump1"]["starts"], 3)
            h.delivered.clear()
            h.text(OWNER, "STATUS")
            for second in range(h.clock.seconds + 1, h.clock.seconds + 4):
                h.tick(second)
            reports = [message for number, message, _ in h.delivered if number == OWNER]
            self.assertEqual(len(reports), 1)
            self.assertIn(BOTH_HEALTHY, reports[0])
            self.assertIn("NORMAL", reports[0])

    # A saved but silent peer cannot make the Lift Station lose its local audience.
    def test_lift_station_with_an_unreachable_peer_keeps_serving_over_six_weeks(self):
        from core.sms_text import RECOVERED
        from tools.long_run_simulation import ZONE

        with tempfile.TemporaryDirectory(dir="/dev/shm") as directory:
            h = LiftStationHarness(
                Path(directory), configured_peer=True, schedule=Schedule.for_run()
            )
            h.enroll()
            expected = h.lift.subscriptions.cached_records()
            start = datetime.fromtimestamp(h.clock.epoch, ZONE).date()
            for day in range(42):
                due = datetime.combine(start + timedelta(days=day), time(10), ZONE)
                second = int(due.timestamp() - h.clock.epoch)
                if day in (14, 28):
                    h.restart()
                h.delivered.clear()
                # Keep local readings fresh throughout the scheduled request and peer retries.
                for when in range(max(0, second - 2), second + 121):
                    h.tick(when)
                weekly = [
                    (number, message)
                    for number, message, _ in h.delivered
                    if message.partition("\n")[0].endswith("Weekly Update")
                ]
                if due.weekday() == 2:
                    self.assertEqual(len(weekly), 1, due)
                    self.assertEqual(weekly[0][0], OWNER)
                    self.assertIn("MONITOR PROBLEM", weekly[0][1])
                else:
                    self.assertFalse(weekly, due)
                if day in (0, 21, 41):
                    self.check_lift_alarm(h, second + 121)
                    # Allow the recovery's partner check to time out before the next day.
                    for _ in range(31):
                        h.tick(h.clock.seconds + 1)
                    self.assertFalse(any(RECOVERED in text for _, text, _ in h.delivered))
                self.assertEqual(h.lift.subscriptions.cached_records(), expected)
                self.assertFalse(h.lift.subscriptions.read_only)
            self.assertTrue(h.lift.station_link.outage_notified)
            self.assertIsNone(h.lift.station_link.remote)

    # Short paired runs exercise each fault direction and restart recovery without years of work.
    def test_paired_directional_faults_and_restart_recovery(self):
        from tools.paired_long_run_simulation import run as paired_run

        with tempfile.TemporaryDirectory() as directory:
            result = paired_run(Path(directory) / "paired", days=7, restart_days=3)
            self.assertTrue(result["passed"], result["issues"])
            self.assertEqual(result["fault_windows"], 5)
            self.assertEqual(result["recovered_windows"], 5)
            self.assertGreater(result["blocked_packets"], 0)
            self.assertGreater(result["corrupted_packets"], 0)
            self.assertEqual(result["restarts"], 4)
            self.assertGreater(result["fallback_parts"], 0)
            self.assertEqual(result["failure_notice_parts"], 0)
            self.assertEqual(result["restoration_notice_parts"], 0)
            self.assertLessEqual(result["final_status_seconds"], 30)
            for station in ("lakeside", "sand_filter"):
                report = Path(directory) / "paired" / f"{station}-status.txt"
                self.assertIn(f"\nNORMAL\n  {BOTH_HEALTHY}", report.read_text())

    def test_paired_missing_final_status_fails(self) -> None:
        """A working link alone cannot stand in for a reply delivered to a subscriber."""
        from core.homeowner_status import HomeownerStatus
        from tools.paired_long_run_simulation import run as paired_run

        with tempfile.TemporaryDirectory() as directory, patch.object(HomeownerStatus, "request"):
            result = paired_run(Path(directory) / "no-reply", days=1, schedule=Schedule(42))
            self.assertFalse(result["passed"])
            self.assertIsNone(result["final_status_seconds"])
            self.assertIn("Expected one final STATUS reply, received 0", result["issues"])

    # Explicit opt-in only; never selected by normal unittest discovery.
    def scenario_two_year_paired_faults(self):
        from tools.paired_long_run_simulation import run as paired_run

        with tempfile.TemporaryDirectory() as directory:
            result = paired_run(Path(directory) / "paired-two-years", days=731)
            save_requested_report("paired-two-years", result, Path(directory) / "paired-two-years")
            self.assertTrue(result["passed"], result["issues"])
            self.assertEqual(result["fault_windows"], result["recovered_windows"])
