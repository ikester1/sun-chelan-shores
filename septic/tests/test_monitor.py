"""Behavioral checks for the prototype; no physical hardware or real SMS.

Run `python3 -m unittest -v` from the project directory. Alarm tests use an
isolated RAM state and injected clocks. Modbus tests use an actual loopback TCP
socket with a controlled fake device, including fragmented and rejected replies.
These tests do not establish router compatibility, flash endurance or delivery.
"""

from core.configuration import load as load_template
from concurrent.futures import ThreadPoolExecutor
import copy
import socket
import tempfile
import struct
import sys
import threading
import unittest
from unittest.mock import patch
from core.monitoring_engine import Engine
from tests.observations import SettledEngine
from core.panel_inputs import valid_record
from core.monitor_service import read_once
from core.sms_text import alarm_message, local_status_message as status_message, warning_context
from core.panel_input_reader import tcp_read
from tests.observations import sample


CONFIG = load_template("targets/simulator/config.json")
CONFIG.update(
    station_role="standalone",
    partner={"number": ""},
    simulator_partner_port=None,
    simulator_peer_number="",
)


class AlarmTests(unittest.TestCase):
    """Exercise alarm transitions, conservative accounting and reader failures."""

    # Isolate each test from the live monitor and shorten alarm thresholds.
    def setUp(self):
        """Isolate each test from the live monitor and shorten alarm thresholds."""
        self.c = copy.deepcopy(CONFIG)
        self.c.update(long_run_seconds=2, lag_start_limit=2)
        self.c["reminders"]["critical_intervals_seconds"] = [10]
        self.c["reminders"]["warning_intervals_seconds"] = [10]
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        self.c["volatile_directory"] = self.temp.name
        self.c["counter_snapshot_directory"] = self.temp.name + "/counter-snapshots"
        self.c.pop("subscriptions_file", None)
        self.e = SettledEngine(self.c)

    # Advance wall and monotonic clocks explicitly; no real-time waiting.
    def step(self, record, t):
        """Advance wall and monotonic clocks explicitly; no real-time waiting."""
        self.e.step(record, 1000 + t, t)

    # Setup takes precedence over a visit. A visit publishes status but ignores the reader.
    def test_setup_then_visit_then_fresh_baseline(self):
        self.e = Engine(self.c)
        self.e.visits.times = (0, 900, 950, 1002)
        self.e.c["setup_pending"] = True
        with patch.object(self.e, "publish") as publish:
            self.step(sample(high_water=True), 0)
            publish.assert_not_called()
            self.assertFalse(self.e.confirmation.raw)
            self.e.c["setup_pending"] = False
            self.step(sample(high_water=True), 1)
            publish.assert_called_once_with()
            self.assertEqual(self.e.s["quality"], "inspection")
            self.assertEqual(self.e.s["last_poll"], 1001)
            self.assertIsNone(self.e.previous)
            self.assertNotIn("high_water", self.e.s["alarms"])
        self.step(sample(pump1_running=True), 2)
        self.assertIsNone(self.e.previous)
        self.step(sample(pump1_running=True), 3)
        self.assertEqual(self.e.s["monitor_mode"], "NORMAL")
        self.assertTrue(self.e.current_sample_valid)
        self.assertTrue(self.e.s["inputs"]["pump1_running"])
        self.assertEqual(self.e.s["pumps"]["pump1"]["starts"], 0)

    # Retirement can finish during validation. Discard the reading when the lock is retaken.
    def test_retirement_during_validation_discards_sample(self):
        self.e = Engine(self.c)
        self.step(sample(high_water=True), 0)
        validating, resume = threading.Event(), threading.Event()

        # Let the main thread retire the monitor while the reader has a complete result.
        def pause_validation(record, config):
            valid = valid_record(record, config)
            validating.set()
            self.assertTrue(resume.wait(5))
            return valid

        with (
            patch("core.monitoring_engine.valid_record", pause_validation),
            patch.object(self.e, "publish") as publish,
            ThreadPoolExecutor(max_workers=1) as workers,
        ):
            task = workers.submit(self.step, sample(high_water=True), 1)
            try:
                self.assertTrue(validating.wait(5))
                self.assertTrue(self.e.lock.acquire(blocking=False))
                try:
                    self.e.monitor_setup.out_of_service = True
                finally:
                    self.e.lock.release()
            finally:
                resume.set()
                task.result(timeout=5)
            publish.assert_not_called()
        self.assertFalse(self.e.confirmation.confirmed)
        self.assertNotIn("high_water", self.e.s["alarms"])
        self.assertIsNone(self.e.previous)

    # High water takes priority. No other thread may read a half-updated pump decision.
    def test_panel_observation_runs_once_under_lock_before_pump_warnings(self):
        self.e = Engine(self.c)
        self.step(sample(pump1_running=True), -1)
        self.step(sample(pump1_running=True), 0)
        self.step(sample(high_water=True, pump1_running=True), 1)
        observe = self.e.panel.observe

        # Try the lock from another thread because the polling thread can reacquire it.
        def can_read():
            if not self.e.lock.acquire(blocking=False):
                return False
            self.e.lock.release()
            return True

        # Check the actual alarm state at the point where panel causes become available.
        def check_order(inputs, mono):
            self.assertFalse(worker.submit(can_read).result(timeout=5))
            self.assertIn("high_water", self.e.s["alarms"])
            self.assertNotIn("pump1_long_run", self.e.s["alarms"])
            return observe(inputs, mono)

        with (
            ThreadPoolExecutor(max_workers=1) as worker,
            patch.object(self.e.panel, "observe", side_effect=check_order) as observer,
        ):
            self.step(sample(high_water=True, pump1_running=True), 2)
            observer.assert_called_once()
        self.assertIn("pump1_long_run", self.e.s["alarms"])

    # While a status write is blocked, another thread can already see the complete decision.
    def test_slow_report_releases_lock_after_decisions(self):
        self.e = Engine(self.c)
        self.step(sample(high_water=True, pump1_running=True), 0)
        writing, resume = threading.Event(), threading.Event()

        # Hold only the report writer, leaving the engine available for a status request.
        def pause_write(path, state, limit, storage):
            writing.set()
            self.assertTrue(resume.wait(5))
            self.assertIn("high_water", state["alarms"])

        with (
            patch("core.monitoring_engine.write_status", pause_write),
            ThreadPoolExecutor(max_workers=1) as workers,
        ):
            task = workers.submit(self.step, sample(high_water=True, pump1_running=True), 1)
            try:
                self.assertTrue(writing.wait(5))
                self.assertTrue(self.e.lock.acquire(blocking=False))
                try:
                    self.assertIn("high_water", self.e.s["alarms"])
                    self.assertTrue(self.e.s["pumps"]["pump1"]["running"])
                    self.assertEqual(self.e.last_mono, 1)
                finally:
                    self.e.lock.release()
            finally:
                resume.set()
                task.result(timeout=5)

    # The exact cutoff still earns time. After a stall the baseline needs reconfirmation.
    def test_stall_boundary_preserves_panel_count_but_excludes_missing_time(self):
        self.e = Engine(self.c)
        limit = self.e.c["reader_timeout_seconds"] + 2 * self.e.c["poll_seconds"]
        active = sample(panel_alarm=True, pump1_running=True)
        self.step(active, -1)
        self.step(active, 0)
        self.step(active, limit)
        self.assertEqual(self.e.s["panel_alarm"]["seconds"], limit)
        self.assertEqual(self.e.s["pumps"]["pump1"]["observed_runtime_seconds"], limit)
        late = 2 * limit + 1
        self.step(active, late)
        self.assertEqual(self.e.s["quality"], "unknown")
        self.step(active, late + 1)
        self.assertEqual(self.e.s["quality"], "good")
        self.assertEqual(self.e.s["panel_alarm"]["count"], 1)
        self.assertEqual(self.e.s["panel_alarm"]["seconds"], limit)
        self.assertEqual(self.e.s["pumps"]["pump1"]["current_observed_run_seconds"], 0)
        self.assertFalse(self.e.float_history["panel_alarm"]["change_observed"])
        self.step(active, late + 2)
        self.assertEqual(self.e.s["pumps"]["pump1"]["observed_runtime_seconds"], limit + 1)
        self.assertEqual(self.e.s["panel_alarm"]["seconds"], limit + 1)

    # One gap can span many failures. Wall-clock changes must not move the timeout.
    def test_failed_reads_use_elapsed_time_and_preserve_other_alarms(self):
        self.e = Engine(self.c)
        self.step(sample(high_water=True, panel_alarm=True), -1)
        self.step(sample(high_water=True, panel_alarm=True), 0)
        failed = {"ok": False, "error": "lost contact"}
        self.e.step(failed, 1001, 1)
        self.e.step(failed, 9000, 30)
        self.assertNotIn("input_communication_failure", self.e.s["alarms"])
        self.e.step(failed, 1002, 31)
        self.assertIn("input_communication_failure", self.e.s["alarms"])
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertEqual(self.e.s["last_good"], 1000)
        self.assertFalse(self.e.confirmation.raw)
        self.assertIsNone(self.e.s["panel_alarm"]["active"])
        self.assertEqual([e["kind"] for e in self.e.events].count("observation_gap"), 1)
        self.step(sample(panel_alarm=True), 32)
        self.assertIn("input_communication_failure", self.e.s["alarms"])
        self.step(sample(panel_alarm=True), 33)
        self.assertNotIn("input_communication_failure", self.e.s["alarms"])
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertEqual(self.e.s["panel_alarm"]["count"], 2)
        self.assertEqual(self.e.s["panel_alarm"]["seconds"], 0)

    # An active alarm survives data gaps; restart is a fresh session and re-alerts.
    def test_high_water_startup_gap_reminder_clear_and_restart_realerts(self):
        """An active alarm survives data gaps; restart is a fresh session and re-alerts."""
        self.e = Engine(self.c)
        high = sample(high_water=True)
        self.step(high, 0)
        self.assertFalse(self.e.s["alarms"])
        self.step(high, 1)
        self.assertEqual(
            sum(
                r["message"].partition("\n")[2]
                == warning_context(
                    alarm_message("high_water", "raise"), self.e.snapshot(), ["high_water"], "raise"
                )
                for r in self.e.outbox
            ),
            1,
        )
        self.step({"ok": False, "error": "disconnected"}, 2)
        self.assertIn("high_water", self.e.s["alarms"])
        # A new process does not reload status output or restore old alarms.
        e2 = Engine(self.c)
        e2.step(high, 1003, 3)
        self.assertFalse(e2.s["alarms"])
        e2.step(high, 1004, 4)
        self.assertEqual(
            sum(
                r["message"].partition("\n")[2]
                == warning_context(
                    alarm_message("high_water", "raise"), self.e.snapshot(), ["high_water"], "raise"
                )
                for r in self.e.outbox
            ),
            1,
        )
        self.assertEqual(
            sum(
                r["message"].partition("\n")[2]
                == warning_context(
                    alarm_message("high_water", "raise"), e2.snapshot(), ["high_water"], "raise"
                )
                for r in e2.outbox
            ),
            1,
        )
        for t in range(5, 16):
            e2.step(high, 1000 + t, t)
        self.assertEqual(
            sum(
                "Please stop all water use now. Please make sure someone has called the plumber."
                in r["message"]
                for r in e2.outbox
            ),
            1,
        )
        e2.step(sample(), 1016, 16)
        self.assertIn("high_water", e2.s["alarms"])
        for t in range(17, 318):
            e2.step(sample(), 1000 + t, t)
        self.assertNotIn("high_water", e2.s["alarms"])

    # Credit observed operation only; missing time must not invent starts.
    def test_counts_runtime_no_credit_for_gap(self):
        """Credit observed operation only; missing time must not invent starts."""
        self.step(sample(), 0)
        running = sample(pump1_running=True)
        self.step(running, 1)
        self.step(running, 2)
        self.step(running, 3)
        self.assertIn("pump1_long_run", self.e.s["alarms"])
        self.step({"ok": False}, 4)
        self.step(running, 100)
        self.assertEqual(self.e.s["pumps"]["pump1"]["starts"], 1)
        self.assertEqual(self.e.s["pumps"]["pump1"]["observed_runtime_seconds"], 2)
        for t in range(101, 403):
            self.step(sample(), t)
        self.assertNotIn("pump1_long_run", self.e.s["alarms"])
        e2 = SettledEngine(self.c)
        self.assertEqual(e2.s["pumps"]["pump1"]["starts"], 0)

    # Check high water duration in reminder recovery and status.
    def test_high_water_duration_in_reminder_recovery_and_status(self):
        self.step(sample(), 0)
        for t in range(1, 122):
            self.step(sample(high_water=True), t)
        active = self.e.s["high_water_condition"]
        self.assertTrue(active["start_observed"])
        self.assertEqual(active["observed_seconds"], 120)
        self.assertIn(
            "Septic tank level too high for 2 min",
            status_message(self.e.snapshot(now=1121, mono=121)),
        )
        self.assertTrue(any("Please stop all water use" in r["message"] for r in self.e.outbox))
        self.step(sample(), 122)
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertIn("Septic tank alarm lasted 2 min.", status_message(self.e.snapshot()))
        self.step(sample(), 123)
        self.assertEqual(self.e.s["high_water_condition"]["observed_seconds"], 121)
        self.assertIn("high_water", self.e.s["alarms"])
        for t in range(124, 483):
            self.step(sample(), t)
        self.assertTrue(
            any("The septic tank level is back to normal." in r["message"] for r in self.e.outbox)
        )

    # Check high water startup duration is a lower bound and resets on new condition.
    def test_high_water_startup_duration_is_a_lower_bound_and_resets_on_new_condition(self):
        for t in range(66):
            self.step(sample(high_water=True), t)
        self.assertFalse(self.e.s["high_water_condition"]["start_observed"])
        self.assertIn(
            "Septic tank level too high for ≥1 min",
            status_message(self.e.snapshot(now=1065, mono=65)),
        )
        self.step(sample(), 66)
        self.assertIn("Septic tank alarm lasted ≥1 min.", status_message(self.e.snapshot()))
        self.step(sample(high_water=True), 67)
        self.assertTrue(self.e.s["high_water_condition"]["active"])
        self.assertTrue(self.e.s["high_water_condition"]["start_observed"])
        self.assertEqual(self.e.s["high_water_condition"]["observed_seconds"], 0)
        self.assertNotIn("Septic tank alarm lasted", status_message(self.e.snapshot()))
        restarted = SettledEngine(self.c)
        self.assertIsNone(restarted.s["high_water_condition"])

    # Check high water gap does not count unknown time or sum separate segments.
    def test_high_water_gap_does_not_count_unknown_time_or_sum_separate_segments(self):
        self.step(sample(), 0)
        for t in range(1, 32):
            self.step(sample(high_water=True), t)
        self.step({"ok": False}, 32)
        self.step({"ok": False}, 900)
        self.assertEqual(self.e.s["high_water_condition"]["observed_seconds"], 30)
        for t in range(1000, 1011):
            self.step(sample(high_water=True), t)
        self.step(sample(), 1011)
        self.assertEqual(self.e.s["high_water_condition"]["observed_seconds"], 30)
        text = status_message(self.e.snapshot())
        self.assertIn(
            "Septic tank level was too high for at least 30 sec. Monitoring was interrupted.", text
        )
        self.assertNotIn("Septic tank alarm lasted 16 min", text)
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertFalse(
            any("The septic tank level is back to normal." in r["message"] for r in self.e.outbox)
        )

    # Check high water poll stall and wall clock change do not invent duration.
    def test_high_water_poll_stall_and_wall_clock_change_do_not_invent_duration(self):
        self.step(sample(), 0)
        for t in range(1, 5):
            self.step(sample(high_water=True), t)
        # Wall time jumps by an hour; monotonic time advances one second.
        self.e.step(sample(high_water=True), 4600, 5)
        self.assertEqual(self.e.s["high_water_condition"]["observed_seconds"], 4)
        self.e.step(sample(), 4601, 1000)  # stalled polling is an observation gap
        self.assertEqual(self.e.s["high_water_condition"]["observed_seconds"], 4)
        self.assertTrue(self.e.s["high_water_condition"]["observation_interrupted"])
        self.assertIn(
            "at least 4 sec. Monitoring was interrupted", status_message(self.e.snapshot())
        )

    # Check alarm uses current run duration before sending.
    def test_alarm_uses_current_run_duration_before_sending(self):
        # The sender checks age against the same elapsed clock as these injected samples.
        clock = patch.object(self.e.clock, "monotonic", side_effect=lambda: self.e.current_mono)
        clock.start()
        self.addCleanup(clock.stop)
        self.step(sample(), 0)
        self.step(sample(pump1_running=True), 1)
        self.step(sample(pump1_running=True), 2)
        for t in range(3, 34):
            self.step(sample(pump1_running=True), t)
        self.assertTrue(self.e.s["pumps"]["pump1"]["run_start_observed"])
        self.assertTrue(
            any("A septic pump is running longer than usual" in r["message"] for r in self.e.outbox)
        )
        self.step({"ok": False}, 34)
        self.step(sample(pump1_running=True), 35)
        self.assertFalse(self.e.s["pumps"]["pump1"]["run_start_observed"])

    # Check last run tracks observation and retains gap uncertainty.
    def test_last_run_tracks_observation_and_retains_gap_uncertainty(self):
        self.step(sample(), 0)
        self.assertIsNone(self.e.s["pumps"]["pump1"]["last_seen_running"])
        self.step(sample(pump1_running=True), 1)
        self.step(sample(pump1_running=True), 2)
        self.step(sample(), 3)
        self.assertEqual(self.e.s["pumps"]["pump1"]["last_seen_running"], 1002)
        self.step({"ok": False}, 4)
        self.step(sample(), 5)
        self.assertTrue(self.e.s["pumps"]["pump1"]["last_run_time_uncertain"])
        self.assertEqual(self.e.s["pumps"]["pump1"]["last_seen_running"], 1002)
        self.step(sample(pump1_running=True), 6)
        self.assertFalse(self.e.s["pumps"]["pump1"]["last_run_time_uncertain"])
        self.assertEqual(self.e.s["pumps"]["pump1"]["last_seen_running"], 1006)

    # Check latest problem retained without expiry and reset on restart.
    def test_latest_problem_retained_without_expiry_and_reset_on_restart(self):
        self.step(sample(panel_alarm=True), -1)
        self.step(sample(panel_alarm=True), 0)
        self.step(sample(), 1)
        last = self.e.s["last_abnormal"].copy()
        self.assertEqual(last["name"], "panel_alarm")
        self.step(sample(), 86401)
        report = status_message(self.e.snapshot(now=87401, mono=86401))
        self.assertIn("Previous problem (detected 1 day ago); has ended:", report)
        self.assertIn(last["description"], report)
        self.assertNotIn("System operating normally", report)
        self.assertEqual(self.e.s["last_abnormal"], last)
        new = SettledEngine(self.c)
        self.assertIsNone(new.s["last_abnormal"])

    # Check clearing older alarm does not replace latest.
    def test_clearing_older_alarm_does_not_replace_latest(self):
        self.e.alarm("high_water", True, 1000)
        self.e.alarm("pump1_failed_to_run", True, 1001)
        self.e.alarm("high_water", False, 1002)
        self.assertEqual(self.e.s["last_abnormal"]["name"], "pump1_failed_to_run")
        self.assertIsNone(self.e.s["last_abnormal"]["cleared_at"])
        self.e.alarm("pump1_failed_to_run", False, 1003)
        self.assertEqual(self.e.s["last_abnormal"]["cleared_at"], 1003)
        self.assertIn(
            "Pump 1 was not running when pumping was needed.", status_message(self.e.snapshot())
        )

    # Check pending motor problem is not reported as normal.
    def test_pending_motor_problem_is_not_reported_as_normal(self):
        self.step(sample(), 0)
        self.step(sample(pump1_running=True), 1)
        report = status_message(self.e.snapshot(now=1001, mono=1))
        self.assertIn("Checking a possible problem:", report)
        self.assertNotIn("System operating normally", report)

    # A running alarm can report the scheduled request without claiming raw float positions.
    def test_running_alarm_includes_current_float_cause(self):
        # The sender checks age against the same elapsed clock as these injected samples.
        clock = patch.object(self.e.clock, "monotonic", side_effect=lambda: self.e.current_mono)
        clock.start()
        self.addCleanup(clock.stop)
        self.step(sample(), 0)
        self.step(sample(lead_request=True, s1_request=True, pump1_running=True), 1)
        self.step(sample(lead_request=True, s1_request=True, pump1_running=True), 2)
        for t in range(3, 34):
            self.step(sample(lead_request=True, s1_request=True, pump1_running=True), t)
        messages = [
            r["message"]
            for r in self.e.outbox
            if "A septic pump is running longer than usual" in r["message"]
        ]
        self.assertEqual(len(messages), 1)
        self.assertNotIn("Stop Float", messages[0])
        self.assertNotIn("Lead Float ON.", messages[0])
        text = status_message(self.e.snapshot(now=1033, mono=33))
        self.assertIn("Scheduled pumping signal: ON", text)

    # Distinguish impossible float order from repeated valid lag activations.
    def test_lag_frequency_and_sequence(self):
        """Distinguish impossible float order from repeated valid lag activations."""
        self.e.c["pumping_watch"] = {"enabled": False}
        self.step(sample(), 0)
        self.step(sample(s2_request=True), 1)
        self.assertNotIn("float_sequence", self.e.s["alarms"])
        self.step(sample(s2_request=True), 2)
        self.assertIn("float_sequence", self.e.s["alarms"])
        self.assertNotIn("lag_float", self.e.s["alarms"])
        self.step(sample(), 3)
        self.step(sample(lead_request=True, s1_request=True, s2_request=True), 4)
        self.assertNotIn("float_sequence", self.e.s["alarms"])
        self.assertIn("frequent_lag_float", self.e.s["alarms"])

    # The string false must not clear an alarm or masquerade as a boolean.
    def test_invalid_boolean_is_unknown(self):
        """The string false must not clear an alarm or masquerade as a boolean."""
        self.step(sample(high_water=True), 0)
        bad = sample()
        bad["inputs"]["high_water"] = "false"
        self.step(bad, 1)
        self.assertEqual(self.e.s["quality"], "unknown")
        self.assertIn("high_water", self.e.s["alarms"])

    # A hanging adapter returns a failed sample within the parent timeout.
    def test_reader_timeout(self):
        """A hanging adapter returns a failed sample within the parent timeout."""
        c = dict(
            CONFIG,
            reader_command=[sys.executable, "-c", "import time;time.sleep(2)"],
            reader_timeout_seconds=0.05,
        )
        self.assertFalse(read_once(c)["ok"])

    # Successful-looking JSON cannot override an unsuccessful process exit.
    def test_reader_nonzero_valid_json_rejected(self):
        """Successful-looking JSON cannot override an unsuccessful process exit."""
        c = dict(
            CONFIG,
            reader_command=[sys.executable, "-c", "import sys;print('{\"ok\":true}');sys.exit(1)"],
        )
        self.assertFalse(read_once(c)["ok"])

    # Diagnostic chatter on stdout is rejected instead of interpreted.
    def test_reader_malformed(self):
        """Diagnostic chatter on stdout is rejected instead of interpreted."""
        c = dict(CONFIG, reader_command=[sys.executable, "-c", 'print("garbage")'])
        self.assertFalse(read_once(c)["ok"])


class ModbusTests(unittest.TestCase):
    """Verify wire decoding and response checks against a one-request fake device."""

    # Serve a supplied payload or deliberate protocol fault on an ephemeral port.
    def query(self, fc, values, bad_tid=False, exception=False, delay=0.0, timeout=1.0):
        """Serve a supplied payload or deliberate protocol fault on an ephemeral port.

        values is the response data byte string, excluding function/byte count.
        The fixture validates that the adapter requested the expected seven inputs.
        """
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        errors = []

        # Handle one request; collect thread errors for the test to inspect.
        def serve():
            """Handle one request; collect thread errors for the test to inspect."""
            try:
                with server:
                    with server.accept()[0] as s:
                        request = b""
                        while len(request) < 12:
                            request += s.recv(12 - len(request))
                        tid, proto, length, unit, fn, addr, count = struct.unpack(
                            ">HHHBBHH", request
                        )
                        if fn != fc or addr != 0 or count != 7:
                            raise AssertionError("unexpected request")
                        pdu = (
                            bytes([fc | 128, 2]) if exception else bytes([fc, len(values)]) + values
                        )
                        # Fragment response to exercise partial TCP reads.
                        packet = (
                            struct.pack(
                                ">HHHB", (tid + int(bad_tid)) & 65535, 0, len(pdu) + 1, unit
                            )
                            + pdu
                        )
                        for byte in packet:
                            s.sendall(bytes([byte]))
                            if delay:
                                import time

                                time.sleep(delay)
            except Exception as e:
                errors.append(e)

        thread = threading.Thread(target=serve)
        thread.start()
        c = copy.deepcopy(CONFIG["reader"])
        c.update(
            host="127.0.0.1",
            port=port,
            unit=1,
            address=0,
            timeout_seconds=timeout,
            function=fc,
            count=7,
            mapping={
                key: {"offset": i}
                for i, key in enumerate(
                    (
                        "high_water",
                        "s2_request",
                        "lead_request",
                        "s1_request",
                        "pump1_running",
                        "pump2_running",
                        "control_power_ok",
                    )
                )
            },
        )
        try:
            return tcp_read(c)
        finally:
            thread.join(2)
            self.assertFalse(thread.is_alive())
            # Broken pipe is expected when client rejects a bad header early.
            self.assertTrue(
                all(isinstance(e, (BrokenPipeError, ConnectionResetError)) for e in errors), errors
            )

    # Decode bit-packed inputs in least-significant-bit-first order.
    def test_discrete_inputs(self):
        """Decode bit-packed inputs in least-significant-bit-first order."""
        r = self.query(2, bytes([0b00101111]))
        self.assertTrue(r["inputs"]["high_water"])
        self.assertFalse(r["inputs"]["pump1_running"])
        self.assertTrue(r["inputs"]["pump2_running"])

    # Map unsigned big-endian registers to boolean status inputs.
    def test_registers(self):
        """Map unsigned big-endian registers to boolean status inputs."""
        r = self.query(3, struct.pack(">7H", 1, 0, 1, 0, 1, 0, 0))
        self.assertTrue(r["inputs"]["pump1_running"])
        self.assertFalse(r["inputs"]["s2_request"])

    # Ignore no mismatch: another transaction is not a valid current sample.
    def test_wrong_transaction_rejected(self):
        """Ignore no mismatch: another transaction is not a valid current sample."""
        with self.assertRaises(ValueError):
            self.query(2, bytes([0]), bad_tid=True)

    # A device exception is a failed observation rather than input data.
    def test_modbus_exception_rejected(self):
        """A device exception is a failed observation rather than input data."""
        with self.assertRaisesRegex(ValueError, "Modbus exception"):
            self.query(2, bytes([0]), exception=True)

    # Trickling valid bytes within individual socket timeouts cannot extend the entire read.
    def test_partial_tcp_progress_does_not_extend_deadline(self):
        with self.assertRaises(TimeoutError):
            self.query(2, bytes([0]), delay=0.04, timeout=0.2)


if __name__ == "__main__":
    unittest.main()
