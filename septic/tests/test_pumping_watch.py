"""Observed abnormal pumping and administrative OFF/AUTO, without inferred flow."""

import copy
from unittest.mock import patch
from core.configuration import load
from core.pumping_watch import CyclingWatch, PumpingWatch
from core.sms_text import local_status_message as status_message
from tests.station_fixture import StandaloneStation
from tests.observations import hold_inputs, sample


class PumpingWatchTests(StandaloneStation):
    # Hold the Lead latch and first request on while varying the observed pump currents.
    def demand(self, t: int, **inputs: bool) -> None:
        self.e.step(sample(lead_request=True, s1_request=True, **inputs), 1000 + t, t)

    # Use the complete current samples with shortened policy windows and no rapid-start warning.
    def single_pump(self):
        self.c["pumping_watch"].update(same_pump_seconds=8, same_pump_starts=3)
        for t in range(41):
            on = t in (1, 5, 9)
            self.e.step(sample(lead_request=on, s1_request=on, pump2_running=on), 1000 + t, t)

    # A switch declaration cancels a queued advisory and hint before the next observation.
    @patch("time.monotonic", return_value=40)
    def test_off_cancels_pending_check(self, clock):
        self.single_pump()
        self.assertIn("pump1_idle", self.e.s["alarms"])
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        delivered = []
        entered, release = Event(), Event()
        record = next(r for r in self.e.outbox if "PUMP CHECK" in r["message"])
        prepare = record["_prepare"]

        # Hold the prepared subscriber text while a competing OFF command commits.
        def pause():
            text = prepare()
            entered.set()
            if not release.wait(4):
                raise TimeoutError("OFF command did not finish")
            return text

        # Dispatch the real queue without a modem.
        def drain():
            while self.e.messages.send_one(
                lambda number, text, stamp: delivered.append(text) or "TEST_ONLY", self.e.lock
            ):
                pass

        record["_prepare"] = pause
        with ThreadPoolExecutor(1) as workers:
            sending = workers.submit(drain)
            try:
                self.assertTrue(entered.wait(2))
                self.e.receive_sms(self.admin, "PUMP 1 OFF")
            finally:
                release.set()
            sending.result(timeout=2)
        self.assertEqual(self.e.messages.preparation_failures, 0)
        self.assertFalse(
            any("PUMP CHECK" in text or "intentionally switched" in text for text in delivered)
        )
        self.e.step(sample(), 1041, 41)
        self.assertNotIn("pump1_idle", self.e.s["alarms"])
        self.assertNotIn("pump1_idle", self.e.episodes.records)

    # The advisory cannot absorb a new demand warning, even with an OFF declaration.
    def test_single_pump_escalation(self):
        self.single_pump()
        self.c["pumping_watch"]["demand_seconds"] = 10
        hold_inputs(self.demand, range(41, 83), pump2_running=True)
        self.assertIn("pump1_idle", self.e.s["alarms"])
        self.assertIn("pumping_recovery", self.e.s["alarms"])
        self.assertTrue(any("LIMIT WATER USE" in m["message"] for m in self.e.outbox))
        self.e.receive_sms(self.admin, "PUMP 1 OFF")
        hold_inputs(self.demand, range(83, 95), pump2_running=True)
        self.assertNotIn("pump1_idle", self.e.s["alarms"])
        self.assertIn("pumping_recovery", self.e.s["alarms"])
        self.assertEqual(self.e.s["pumping_recovery_evidence"]["kind"], 0)

    # A declared OFF setting must not mask a missing response on the remaining motor.
    def test_remaining_pump_misses_start(self):
        self.e.receive_sms(self.admin, "PUMP 1 OFF")
        hold_inputs(self.demand, range(39))
        self.assertIn("pump_response_mismatch", self.e.s["alarms"])
        self.assertTrue(any("LIMIT WATER USE" in r["message"] for r in self.e.outbox))
        self.assertNotIn("pump1_idle", self.e.s["alarms"])

    # A running motor at the first sample is not a new start. Both defaults must be met.
    def test_single_pump_default_boundary(self):
        watch = PumpingWatch()
        for t in range(16):
            self.assertIsNone(watch.observe(sample(pump2_running=t % 2 == 1)["inputs"], t, self.c))
        self.assertIsNone(watch.observe(sample()["inputs"], 21600, self.c))
        self.assertEqual(
            watch.observe(sample()["inputs"], 21601, self.c),
            {"kind": 2, "pump": 2, "seconds": 21600},
        )

    # Exact cutoffs are inclusive. Calendar boundaries, pump roles and other motors are irrelevant.
    def test_rolling_start_windows(self):
        for count, window, recovery, code in ((4, 600, 3600, 1), (50, 86400, 86400, 2)):
            for late in (0, 1):
                watch = CyclingWatch()
                levels = None
                for n in range(count):
                    t = 36000 + round(n * window / (count - 1)) + (late if n else 0)
                    watch.start(1, t)
                    levels = watch.observe(t, levels)
                    expected = code if n == count - 1 and not late else 0
                    self.assertEqual(levels, [0, expected])
                if not late:
                    self.assertEqual(watch.observe(t + recovery - 1, levels), [0, code])
                    self.assertEqual(watch.observe(t + recovery, levels), [0, 0])
                watch.start(1, t + recovery + 1)
                self.assertLessEqual(len(watch.starts[1]), 50)

    # Keep a current baseline through steady demand. Gaps and visits break counts and quiet time.
    def test_cycling_with_continuous_request_and_interruptions(self):
        for t in range(7):
            self.demand(t, pump1_running=t % 2 == 0)
        self.assertNotIn("pump_cycling", self.e.s["alarms"])
        self.e.step({"ok": False}, 1007, 7)
        for t in range(8, 16):
            self.demand(t, pump1_running=t % 2 == 0)
        self.assertNotIn("pump_cycling", self.e.s["alarms"])
        self.demand(16, pump1_running=True)
        self.assertEqual(self.e.s["alarms"]["pump_cycling"]["evidence"], [1, 0])
        self.e.pause_observations("PLUMBER")
        self.assertFalse(any(self.e.cycling.starts))
        self.e.step(sample(pump1_running=True), 11000, 10000)
        self.assertIn("pump_cycling", self.e.s["alarms"])
        self.assertFalse(any(self.e.cycling.starts))
        self.assertEqual(self.e.cycling.quiet_since[0], 10000)

    # Pause a real engine step between the meter and warning. A concurrent report sees both together.
    def test_cycling_snapshot_is_atomic(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        for t in range(7):
            on = bool(t % 2)
            self.e.step(sample(lead_request=on, s1_request=on, pump1_running=on), 1000 + t, t)
        entered, release, reading = Event(), Event(), Event()
        observe = self.e.cycling.observe

        # Hold the observer inside the engine lock until the reader attempts its snapshot.
        def blocked(*args):
            entered.set()
            self.assertTrue(release.wait(5))
            return observe(*args)

        # Signal that a separate reader is ready to cross the snapshot boundary.
        def read():
            reading.set()
            return self.e.snapshot()

        with patch.object(self.e.cycling, "observe", blocked), ThreadPoolExecutor(2) as workers:
            step = workers.submit(self.demand, 7, pump1_running=True)
            try:
                self.assertTrue(entered.wait(5))
                report = workers.submit(read)
                self.assertTrue(reading.wait(5))
                self.assertFalse(self.e.lock.acquire(blocking=False))
                self.assertFalse(report.done())
            finally:
                release.set()
            step.result(5)
            state = report.result(5)
        self.assertEqual(state["pumps"]["pump1"]["starts"], 4)
        self.assertEqual(state["alarms"]["pump_cycling"]["evidence"], [1, 0])

    # Repeated normal lag and observed operation remain below the calibrated persistent threshold.
    def test_normal_lag_is_not_a_problem(self):
        for t in range(200):
            self.e.step(
                sample(
                    lead_request=True,
                    s1_request=True,
                    s2_request=t % 20 < 10,
                    pump1_running=True,
                    pump2_running=True,
                ),
                1000 + t,
                t,
            )
        self.assertNotIn("lag_float", self.e.s["alarms"])
        self.assertNotIn("frequent_lag_float", self.e.s["alarms"])
        self.assertNotIn("pumping_recovery", self.e.s["alarms"])

    # Uncleared demand warns without High Water or any need to identify a failed component.
    def test_uncleared_demand_and_recovery(self):
        # The sender checks age against the same elapsed clock as these injected samples.
        clock = patch.object(self.e.clock, "monotonic", side_effect=lambda: self.e.current_mono)
        clock.start()
        self.addCleanup(clock.stop)
        self.c["pumping_watch"]["demand_seconds"] = 10
        for t in range(42):
            self.e.step(
                sample(
                    lead_request=True,
                    s1_request=True,
                    s2_request=t % 3 == 0,
                    pump1_running=t % 4 < 2,
                    pump2_running=t % 3 == 0,
                ),
                1000 + t,
                t,
            )
        self.assertIn("pumping_recovery", self.e.s["alarms"])
        texts = [r["message"] for r in self.e.outbox]
        self.assertTrue(any("A plumber should check the septic pump." in text for text in texts))
        for t in range(43, 345):
            self.e.step(sample(), 1000 + t, t)
        self.assertNotIn("pumping_recovery", self.e.s["alarms"])

    # Single-pump streaks require both a time interval and several witnessed starts.
    def test_imbalance_and_declared_off(self):
        c = copy.deepcopy(self.c)
        c["pumping_watch"].update(same_pump_seconds=10, same_pump_starts=3, demand_seconds=100)
        watch = PumpingWatch()
        reason = None
        for t in range(15):
            reason = watch.observe(sample(pump1_running=t % 4 < 2)["inputs"], t, c) or reason
        self.assertEqual(reason["kind"], 2)
        self.assertEqual(reason["pump"], 1)
        watch.reset()
        c["panel"]["pump_modes"]["pump2"] = "off"
        for t in range(15):
            self.assertIsNone(watch.observe(sample(pump1_running=t % 4 < 2)["inputs"], t, c))

    # Acquisition gaps cannot be counted as continuous fault evidence or clear an active alarm.
    def test_gap_resets_evidence(self):
        self.c["pumping_watch"]["demand_seconds"] = 10
        hold_inputs(self.demand, range(9))
        self.e.step({"ok": False, "error": "timeout"}, 1009, 9)
        hold_inputs(self.demand, range(10, 18))
        self.assertNotIn("pumping_recovery", self.e.s["alarms"])
        hold_inputs(self.demand, range(18, 22))
        self.assertIn("pumping_recovery", self.e.s["alarms"])
        self.e.step({"ok": False, "error": "timeout"}, 1022, 22)
        self.assertIn("pumping_recovery", self.e.s["alarms"])

    # OFF records persist immediately, announce only actual changes and never control physical inputs.
    def test_sms_modes_permissions_persistence_and_status(self):
        self.assertIn("permission required", self.e.receive_sms("2065550102", "PUMP 1 OFF"))
        self.assertEqual(self.c["panel"]["pump_modes"]["pump1"], "auto")
        reply = self.e.receive_sms(self.admin, "PUMP 1 OFF")
        self.assertIn("ALTERNATING RELAY should be on B (Pump 2)", reply)
        self.assertEqual(load(self.path)["panel"]["pump_modes"]["pump1"], "off")
        count = sum("Pump 1 is recorded as OFF." in r["message"] for r in self.e.outbox)
        self.assertGreater(count, 0)
        self.e.receive_sms(self.admin, "PUMP 1 OFF")
        self.assertEqual(
            count, sum("Pump 1 is recorded as OFF." in r["message"] for r in self.e.outbox)
        )
        self.e.step(sample(), 1000, 0)
        text = status_message(self.e.snapshot(1000, 0))
        self.assertIn("Pump 1 is recorded as OFF.", text)
        reply = self.e.receive_sms(self.admin, "PUMP 2 OFF")
        self.assertIn("automatic pumping is unavailable", reply)
        self.assertIn("WARNING: Both pumps are OFF", status_message(self.e.snapshot(1000, 0)))
        reply = self.e.receive_sms(self.admin, "PUMP 1 AUTO")
        self.assertIn("ALTERNATING RELAY should be on A (Pump 1)", reply)
        self.e.receive_sms(self.admin, "PUMP 2 AUTO")
        self.assertTrue(
            any("Both switches recorded as AUTO" in r["message"] for r in self.e.outbox)
        )
        self.assertFalse(self.c.get("_restart_required", False))

    def test_switch_change_restarts_response_check(self) -> None:
        """A one-OFF timer cannot count as a both-OFF observation or vice versa."""
        self.e.control.pump_mode(1, "off")
        self.demand(0)
        self.demand(4)
        self.e.control.pump_mode(2, "off")
        self.demand(5)
        self.assertIsNone(self.e.relay_warning)
        self.e.control.pump_mode(2, "auto")
        self.demand(6)
        self.demand(10)
        self.assertIsNone(self.e.relay_warning)
        self.demand(11)
        self.assertEqual(self.e.relay_warning["settings"], ("off", "auto"))

    # A declared OFF pump still warns when its contactor indicates operation.
    def test_off_pump_indication_and_high_water(self):
        self.e.receive_sms(self.admin, "PUMP 1 OFF")
        hold_inputs(self.demand, range(8), s2_request=True, high_water=True, pump1_running=True)
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertIn("pump_response_mismatch", self.e.s["alarms"])

    # Switch changes during inspection must be explicit and authenticated, not hidden in test state.
    def test_web_invalid_and_token(self):
        with self.assertRaises(PermissionError):
            self.e.control.handle("pump_mode", {"pump": 1, "mode": "off"}, "bad")
        for data in (
            {"pump": True, "mode": "off"},
            {"pump": 3, "mode": "auto"},
            {"pump": 1, "mode": "hand"},
        ):
            with self.assertRaises(ValueError):
                self.e.control.handle("pump_mode", data, self.e.control.csrf)
        self.assertEqual(load(self.path)["panel"]["pump_modes"]["pump1"], "auto")

    # A failed durable write leaves live mode and notices unchanged; inspection uses the same declared mode.
    def test_failed_save_and_inspection_mode(self):
        with patch("core.storage.replace_durable", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.e.control.pump_mode(1, "off")
        self.assertEqual(self.e.c["panel"]["pump_modes"]["pump1"], "auto")
        totals = copy.deepcopy(self.e.s["pumps"])
        self.e.control.pump_mode(1, "off")
        self.assertEqual(self.e.s["pumps"], totals)

    # One intentionally disabled pump does not hide sustained unmet lag demand.
    def test_single_off_prolonged_lag(self):
        watch = PumpingWatch()
        c = copy.deepcopy(self.c)
        c["panel"]["pump_modes"]["pump1"] = "off"
        c["pumping_watch"]["single_pump_lag_seconds"] = 10
        x = sample(lead_request=True, s1_request=True, s2_request=True)["inputs"]
        self.assertIsNone(watch.observe(x, 0, c))
        self.assertIsNone(watch.observe(x, 10, c))
        self.assertIsNone(watch.observe(sample()["inputs"], 11, c))

    # Invalid policy edits fail validation before an administrator can replace saved settings.
    def test_invalid_policy(self):
        from core.configuration import validate

        for policy in (
            [],
            {"enabled": "yes"},
            {"demand_seconds": float("nan")},
            {"same_pump_starts": 1.5},
        ):
            candidate = copy.deepcopy(self.c)
            candidate["pumping_watch"] = policy
            with self.assertRaises(ValueError):
                validate(candidate)
