"""Exercise raw observations through both panel profiles without device or phone I/O."""

from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event
import unittest
from unittest.mock import patch

from core.administration import Control
from core.configuration import materialize
from core.monitor_service import run_owned
from core.monitoring_engine import Engine
from core.panel_inputs import SHUNT_TRIP_VOLTAGE
from tests.observations import sample, sand
from tests.private_station import Clock, private_root, standalone


class ConfirmationTests(unittest.TestCase):
    def setUp(self) -> None:
        """Give each test a private station and advance only on scheduled polls."""
        self.root = private_root(self)
        self.clock = Clock()
        self.engine = Engine(standalone(self.root), clock=self.clock)
        self.control = Control(self.engine, self.root / "config.json")

    def poll(self, record: dict) -> None:
        """Read once, keeping the raw service diagnostics available for comparison."""
        self.clock.t += 1
        self.control.process_reading(record)

    def test_every_channel_in_both_directions(self) -> None:
        """Confirm at the second reading. An isolated reversal cannot change a meter."""
        for build in (sample, sand):
            engine = Engine(standalone(private_root(self), sand=build is sand))
            idle = build()
            if build is sample:
                idle["inputs"][SHUNT_TRIP_VOLTAGE] = False
            changed = {"ok": True, "inputs": {k: not v for k, v in idle["inputs"].items()}}
            for t, (record, expected) in enumerate(
                (
                    (idle, None),
                    (idle, idle),
                    (changed, idle),
                    (idle, idle),
                    (changed, idle),
                    (changed, changed),
                    (idle, changed),
                    (changed, changed),
                    (idle, changed),
                    (idle, idle),
                )
            ):
                with self.subTest(panel=build.__name__, second=t):
                    engine.step(record, 1000 + t, t)
                    self.assertEqual(engine.s["inputs"], expected and expected["inputs"])
                    for pump in engine.s["pumps"].values():
                        self.assertEqual(pump["starts"], int(t >= 5))

    def test_raw_diagnostics_and_independent_changes(self) -> None:
        """A chattering contact cannot hold back STOP or cause a phantom pump start."""
        self.poll(sample())
        self.poll(sample())
        self.poll(sample(high_water=True, pump1_running=True))
        self.assertTrue(self.control.acquisition()["inputs"]["high_water"])
        self.assertFalse(self.engine.s["inputs"]["high_water"])
        self.assertFalse(self.engine.s["alarms"])
        self.poll(sample(high_water=True, panel_alarm=True))
        self.assertEqual(set(self.engine.s["alarms"]), {"high_water"})
        self.assertEqual(self.engine.s["pumps"]["pump1"]["starts"], 0)
        self.assertEqual(self.engine.s["panel_alarm"]["count"], 0)
        self.poll(sample(high_water=True, panel_alarm=True))
        self.assertEqual(self.engine.s["panel_alarm"]["count"], 1)
        # The second confirmed High Water without Lag also establishes a conflict.
        self.assertEqual(set(self.engine.s["alarms"]), {"high_water", "float_sequence"})

    def test_current_handover_is_one_start_and_one_stop(self) -> None:
        """Share edges across meters and watches while the automatic call stays active."""
        e = self.engine
        first = sample(lead_request=True, s1_request=True, pump1_running=True)
        second = sample(lead_request=True, s1_request=True, pump2_running=True)
        for record in (sample(), sample(), first, first, second, first, second, second):
            self.poll(record)
        self.assertEqual([p["starts"] for p in e.s["pumps"].values()], [1, 1])
        self.assertEqual([len(times) for times in e.cycling.starts], [1, 1])
        self.assertEqual(e.activity.rows[0][:2], [1, 0])
        self.assertEqual(e.pump_concern.started, 3)
        self.assertEqual(e.s["panel"]["request_responses"], 3)
        self.assertEqual(e.s["pumps"]["pump1"]["observed_runtime_seconds"], 3)
        self.assertEqual(e.s["pumps"]["pump1"]["current_observed_run_seconds"], 0)
        self.assertEqual(
            [event["detail"] for event in e.events if event["kind"] == "pump_stopped"],
            ["pump1 observed_run_seconds=3.000"],
        )

    def test_first_running_current_and_later_request_are_not_starts(self) -> None:
        """Running at baseline or across a gap cannot answer a new call with a new edge."""
        running = sample(pump2_running=True)
        requested = sample(lead_request=True, s1_request=True, pump2_running=True)
        for record in (running, running, requested, requested, {"ok": False}, requested, requested):
            self.poll(record)
        e = self.engine
        self.assertFalse(e.s["pumps"]["pump2"]["starts"])
        self.assertFalse(e.s["pumps"]["pump2"]["run_start_observed"])
        self.assertEqual(e.activity.rows[0][:2], [0, 0])
        self.assertEqual(e.pump_concern.started, 0)
        self.assertEqual(e.s["panel"]["request_responses"], 2)
        self.assertFalse(any(event["kind"] == "pump_started" for event in e.events))

    def test_lakeside_lag_warning_uses_the_same_channel_as_the_panel(self) -> None:
        """An extra Sand Filter field on a synthetic record cannot mask Lakeside IN1."""
        reading = sample(lead_request=True, s2_request=True, lag_output=False, pump2_running=True)
        with patch.object(self.engine, "publish"):
            for _ in range(601):
                self.poll(reading)
            self.assertTrue(self.engine.s["panel"]["lag_request"])
            self.assertNotIn("lag_float", self.engine.s["alarms"])
            self.poll(reading)
            self.assertIn("lag_float", self.engine.s["alarms"])

    def test_meter_reset_preserves_alternation_history(self) -> None:
        """Reset the installed totals during a pending start without losing the streak."""
        run = sample(lead_request=True, s1_request=True, pump1_running=True)
        for record in (sample(), sample(), run, run, sample(), sample(), run):
            self.poll(record)
        e = self.engine
        self.assertEqual(e.pumping_watch.starts, 1)
        e.reset_totals()
        self.poll(run)
        self.assertEqual(e.s["pumps"]["pump1"]["starts"], 0)
        self.assertEqual(e.pumping_watch.starts, 2)
        self.control.pump_mode(2, "off")
        self.assertEqual(e.pumping_watch.starts, 0)

    def test_independent_supply_and_water_recovery_deadlines(self) -> None:
        """Clearing Lag starts relief. Lead can hold full clearance past supply recovery."""
        high = sample(high_water=True, auto_supply=False)
        lead = sample(lead_request=True)
        for record in [high] * 7 + [lead] * 12 + [sample()] * 289:
            self.poll(record)
        e = self.engine
        self.assertIn("automatic_supply_failure", e.s["alarms"])
        self.assertNotIn("relief", e.s["high_water_condition"])
        self.poll(sample())
        self.assertNotIn("automatic_supply_failure", e.s["alarms"])
        self.assertTrue(e.s["high_water_condition"]["relief"])
        self.assertIn("high_water", e.s["alarms"])
        for _ in range(11):
            self.poll(sample())
        self.assertIn("high_water", e.s["alarms"])
        self.poll(sample())
        self.assertNotIn("high_water", e.s["alarms"])
        self.assertFalse(e.snapshot()["pending_problems"])

    def test_switch_change_restarts_only_panel_checks(self) -> None:
        """A switch edit restarts the supply check while both water deadlines keep their age."""
        high = sample(high_water=True, auto_supply=False)
        for record in [high] * 7 + [sample()] * 301:
            self.poll(record)
        self.control.pump_mode(1, "off")
        self.poll(sample())
        self.assertNotIn("high_water", self.engine.s["alarms"])
        self.assertIn("automatic_supply_failure", self.engine.s["alarms"])
        self.assertIn("automatic_supply_recovery", self.engine.snapshot()["pending_problems"])
        for _ in range(299):
            self.poll(sample())
        self.assertIn("automatic_supply_failure", self.engine.s["alarms"])
        self.poll(sample())
        self.assertNotIn("automatic_supply_failure", self.engine.s["alarms"])

    def test_concurrent_status_cannot_qualify_a_panel_alarm(self) -> None:
        """Read the completed first decision while publication is blocked outside the lock."""
        bus = sample(panel_alarm=True)
        self.poll(bus)
        entered, release = Event(), Event()

        def publish() -> None:
            """Hold the polling thread until STATUS has inspected the pending condition."""
            entered.set()
            release.wait(5)

        with (
            ThreadPoolExecutor(max_workers=2) as workers,
            patch.object(self.engine, "publish", side_effect=publish),
        ):
            poll = workers.submit(self.poll, bus)
            try:
                self.assertTrue(entered.wait(3))
                for _ in range(2):
                    reply = workers.submit(self.engine.homeowner.request_web).result(timeout=3)
                    self.assertEqual(reply["advice"], "pending")
                self.assertFalse(self.engine.s["alarms"])
                self.assertFalse(self.engine.problem_details.records)
            finally:
                release.set()
            poll.result(timeout=3)
        self.poll(bus)
        self.assertIn("panel_alarm", self.engine.s["alarms"])
        self.assertEqual(len(self.engine.problem_details.records), 1)
        self.assertNotIn("panel_alarm", self.engine.snapshot()["pending_problems"])

    def test_pending_combination_cannot_bridge_an_interruption(self) -> None:
        """Rebuild both stages after a failed acquisition, a stall or a suspension."""
        bus = sample(panel_alarm=True)
        for interruption in ("failed", "stalled", "visit"):
            with self.subTest(interruption=interruption):
                self.poll(bus)
                self.poll(bus)
                self.assertIn("panel_alarm", self.engine.pending_rules)
                if interruption == "failed":
                    self.poll({"ok": False})
                elif interruption == "stalled":
                    self.clock.t += 60
                else:
                    self.engine.pause_observations("PLUMBER")
                self.poll(bus)
                self.poll(bus)
                self.assertNotIn("panel_alarm", self.engine.s["alarms"])
                self.poll(bus)
                self.assertIn("panel_alarm", self.engine.s["alarms"])
                self.poll(sample())
                self.assertIn("panel_alarm", self.engine.s["alarms"])
                self.poll(sample())
                self.assertNotIn("panel_alarm", self.engine.s["alarms"])

    def test_different_float_pairs_cannot_confirm_each_other(self) -> None:
        """Change from High Water without Lag to Lag without Lead on adjacent polls."""
        self.poll(sample())
        self.poll(sample())
        self.poll(sample(high_water=True))
        conflict = sample(high_water=True, s2_request=True, pump1_running=True)
        self.poll(conflict)
        self.assertIn("high_water", self.engine.s["alarms"])
        self.assertIn("float_sequence", self.engine.pending_rules)
        self.poll(conflict)
        self.assertNotIn("float_sequence", self.engine.s["alarms"])
        self.poll(conflict)
        self.assertIn("float_sequence", self.engine.s["alarms"])

    def test_five_seconds_are_independent_of_poll_count(self) -> None:
        """A paused clock cannot expire response grace. No extra poll follows expiry."""
        for build in (sample, sand):
            for kind in ("pump_response_mismatch", "automatic_supply_failure"):
                with self.subTest(build=build.__name__, kind=kind):
                    engine = Engine(standalone(private_root(self), sand=build is sand))
                    record = (
                        build(lead_request=True, s1_request=True)
                        if kind == "pump_response_mismatch"
                        else build(auto_supply=False)
                    )
                    for t in (0, 1, 1, 1, 1, 1, 1, 5.99):
                        engine.step(record, 1000 + t, t)
                        self.assertNotIn(kind, engine.s["alarms"])
                    engine.step(record, 1006, 6)
                    self.assertIn(kind, engine.s["alarms"])

    def test_unsettled_startup(self) -> None:
        """Do not wait for unrelated bits to agree before issuing a confirmed STOP."""
        self.poll(sample(high_water=True))
        self.poll(sample(high_water=True, pump2_running=True))
        self.assertEqual(self.engine.s["quality"], "unknown")
        self.assertIn("high_water", self.engine.s["alarms"])
        self.poll(sample(high_water=True, pump2_running=True))
        self.assertEqual(self.engine.s["quality"], "good")
        self.assertEqual(self.engine.s["pumps"]["pump2"]["starts"], 0)

    def test_interrupted_candidate(self) -> None:
        """Malformed data, a failed read and a stalled poll each break consecutive evidence."""
        high = sample(high_water=True)
        for gap in (sample(high_water=1), {"ok": False}):
            self.poll(high)
            self.poll(gap)
            self.assertFalse(self.engine.s["alarms"])
        self.poll(high)
        self.clock.t += 60
        self.poll(high)
        self.assertFalse(self.engine.s["alarms"])
        self.poll(high)
        self.assertIn("high_water", self.engine.s["alarms"])

    def test_status_uses_confirmed_inputs_immediately(self) -> None:
        """Repeated STATUS requests cannot turn a single high into a warning."""
        status = self.engine.homeowner
        self.poll(sample())
        self.assertEqual(status.request_web()["advice"], "unknown")
        self.poll(sample())
        self.poll(sample(high_water=True))
        with patch("core.monitor_service.read_once") as read:
            for _ in range(2):
                result = status.request_web()
                self.assertFalse(result["checking"])
                self.assertEqual(result["advice"], "normal")
            self.assertFalse(self.engine.s["alarms"])
            self.poll(sample(high_water=True))
            self.assertEqual(status.web_status()["advice"], "stop")
            self.assertIn("high_water", self.engine.s["alarms"])
            self.assertFalse(status.request_web()["checking"])
            read.assert_not_called()

    def test_status_rejects_failed_and_stale_readings_immediately(self) -> None:
        """Neither bad data nor a stalled reader can give a healthy standalone reply."""
        self.poll(sample())
        self.poll(sample())
        self.clock.t += self.engine.c["status_max_age_seconds"]
        self.assertEqual(self.engine.homeowner.request_web()["advice"], "normal")
        self.clock.t += 0.1
        self.assertEqual(self.engine.homeowner.request_web()["advice"], "unknown")
        self.poll(sample())
        self.poll(sample())
        self.poll({"ok": False})
        self.assertEqual(self.engine.homeowner.request_web()["advice"], "unknown")
        self.assertFalse(self.engine.homeowner.pending)

    def test_one_shot_diagnostic(self) -> None:
        """Expose one raw High Water result without declaring it confirmed."""
        record = sample(high_water=True)
        config = self.engine.c
        with patch("core.monitor_service.read_once", return_value=record) as read:
            with patch("builtins.print") as output:
                run_owned(self.root / "config.json", config, None, self.root / "ram", once=True)
        read.assert_called_once_with(config)
        report = json.loads(output.call_args.args[0])
        self.assertEqual(report["acquisition"], record)
        self.assertEqual(report["quality"], "unknown")
        self.assertIsNone(report["inputs"])
        self.assertFalse(report["alarms"])

    def test_retired_float_timer(self) -> None:
        """An old setting cannot override the shared count or discard station settings."""
        config = standalone(self.root)
        config["panel"].update(float_sequence_grace_seconds=90, response_grace_seconds=7)
        upgraded = materialize(config)
        self.assertNotIn("float_sequence_grace_seconds", upgraded["panel"])
        self.assertEqual(upgraded["panel"]["response_grace_seconds"], 7)

    def test_count_owned_by_filter(self) -> None:
        """Change one threshold and exercise both input and condition confirmation."""
        with patch("core.panel_inputs.CONFIRMATION_READINGS", 3):
            high = sample(high_water=True)
            self.poll(high)
            self.poll(high)
            self.assertFalse(self.engine.s["alarms"])
            self.poll(high)
            self.assertEqual(set(self.engine.s["alarms"]), {"high_water"})
            self.poll(high)
            self.assertNotIn("float_sequence", self.engine.s["alarms"])
            self.poll(high)
            self.assertIn("float_sequence", self.engine.s["alarms"])
