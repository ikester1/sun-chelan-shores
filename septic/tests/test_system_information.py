"""Shared STATUS DETAILS/diagnostic fault injection; no real resource exhaustion or cellular I/O."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from core.configuration import load
from core.monitoring_engine import Engine
from core.system_information import (
    SystemInformation,
    command_output,
    sysinfo_message,
    linux_observations,
    offline_report,
    diagnostic_sections,
    station_info_lines,
)
from core.software_version import VERSION
from core.sms_text import status_message
from tests.observations import sample


class SystemInformationTests(unittest.TestCase):
    # Use private RAM paths and the real simulator observation adapter.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        folder = Path(self.temp.name)
        self.config = load("targets/simulator/config.json")
        self.config.update(
            station_role="standalone",
            partner={"number": ""},
            simulator_partner_port=None,
            simulator_peer_number="",
        )
        self.fixture = folder / "diagnostic-overrides.json"
        self.config.update(
            volatile_directory=str(folder),
            subscriptions_file=str(folder / "phones"),
            counter_snapshot_directory=str(folder / "counters"),
            recipients=[],
            diagnostic_fixture_file=str(self.fixture),
        )
        self.engine = Engine(self.config)
        self.engine.step(sample(), 999, -1)
        self.engine.step(sample(), 1000, 0)
        self.observation = {
            "boot_id": "test-boot",
            "device_uptime_seconds": 100,
            "monitor_rss_bytes": 1024 * 1024,
            "monitor_threads": 5,
            "open_files": 9,
            "files": {"service.log": 0},
            "storage": {
                "free_bytes": 50 * 1024 * 1024,
                "total_bytes": 100 * 1024 * 1024,
                "free_inodes": 50,
                "total_inodes": 100,
            },
            "temporary": {"free_bytes": 50 * 1024 * 1024, "total_bytes": 100 * 1024 * 1024},
            "ram": {"available_bytes": 50 * 1024 * 1024, "total_bytes": 100 * 1024 * 1024},
            "cpu_ticks": {"busy": 10, "total": 100},
            "cellular": {"registered": True},
            "clock": {"verified": True},
        }
        self.overrides = {}
        self.save_overrides()
        self.info = SystemInformation(self.engine, lambda _: copy.deepcopy(self.observation))
        self.engine.system_information = self.info

    # Inject raw measurements before the common normalizer/evaluator, never preformatted answers.
    def save_overrides(self):
        self.fixture.write_text(json.dumps(self.overrides))

    # Advance both clocks deterministically through collection and common report generation.
    def collect(self, t=1):
        self.save_overrides()
        return self.info.collect(1000 + t, t)

    # All storage and process resource failures have an actionable common finding.
    def test_resource_faults_and_recovery(self):
        cases = [
            ({"storage": {"free_bytes": 0, "total_bytes": 100}}, "storage_low"),
            ({"temporary": {"free_bytes": 1, "total_bytes": 100}}, "temporary_low"),
            ({"ram": {"available_bytes": 1, "total_bytes": 100}}, "ram_low"),
            (
                {
                    "storage": {
                        "free_bytes": 50,
                        "total_bytes": 100,
                        "free_inodes": 0,
                        "total_inodes": 100,
                    }
                },
                "storage_inodes",
            ),
            ({"files": {"service.log": 262144}}, "log_growth"),
            ({"temperature_c": 75}, "temperature"),
            ({"cellular": {"registered": False}}, "cellular"),
            ({"clock": {"verified": False}}, "clock"),
        ]
        for overrides, code in cases:
            with self.subTest(code=code):
                self.overrides = overrides
                report = self.collect()
                found = next(f for f in report["findings"] if f["code"] == code)
                self.assertTrue(found["action"])
                self.assertIn(found["message"], sysinfo_message(report))
                self.overrides = {}
                self.assertNotIn(code, [f["code"] for f in self.collect(2)["findings"]])

    # Memory, descriptor and thread growth are calculated from a process baseline.
    def test_resource_leaks_are_detected(self):
        self.collect()
        self.observation.update(
            monitor_rss_bytes=20 * 1024 * 1024, open_files=200, monitor_threads=50
        )
        codes = {f["code"] for f in self.collect(2)["findings"]}
        self.assertTrue({"memory_growth", "open_files_growth", "monitor_threads_growth"} <= codes)

    # CPU spikes are tolerated but a sustained busy period produces a finding.
    def test_cpu_sustained_not_single_spike(self):
        self.collect()
        self.observation["cpu_ticks"] = {"busy": 110, "total": 200}
        self.assertNotIn("cpu_high", [f["code"] for f in self.collect(2)["findings"]])
        self.observation["cpu_ticks"] = {"busy": 210, "total": 300}
        self.assertIn("cpu_high", [f["code"] for f in self.collect(63)["findings"]])
        self.observation["cpu_ticks"] = {"busy": 211, "total": 400}
        self.assertNotIn("cpu_high", [f["code"] for f in self.collect(64)["findings"]])

    # Unknown/malformed fields cannot become healthy zeros or crash command handling.
    def test_malformed_unavailable_and_wrong_counter_scope(self):
        self.overrides = {
            "storage": None,
            "temporary": "bad",
            "ram": [],
            "cpu_ticks": {"busy": "bad"},
            "cellular": None,
            "clock": None,
            "sms_totals": {"scope": "monitor_only", "sent": 99, "received": 99},
            "temperature_c": float("nan"),
        }
        text = sysinfo_message(self.collect())
        self.assertIn("Storage free: unavailable", text)
        self.assertIn("Memory available: unavailable", text)
        self.assertIn("Device-wide text-message counts: unavailable", text)
        self.assertNotIn("99 sent", text)
        self.assertNotIn("nan", text)

    # Only correctly scoped full-device totals are labeled as since-power-up traffic.
    def test_verified_device_counts_include_unknown_external_traffic(self):
        self.overrides = {
            "sms_totals": {"scope": "all_device_since_boot", "sent": 123, "received": 45}
        }
        text = sysinfo_message(self.collect())
        self.assertIn("Text messages since power-up: 123 sent; 45 received", text)
        self.overrides["sms_totals"]["sent"] = True
        self.assertIn(
            "Device-wide text-message counts: unavailable", sysinfo_message(self.collect(2))
        )

    # Boot-scoped free-space trends survive only a monitor restart and reset on device boot.
    def test_storage_growth_baseline_survives_monitor_restart(self):
        self.collect()
        self.observation["storage"]["free_bytes"] = 30 * 1024 * 1024
        restarted = SystemInformation(self.engine, lambda _: copy.deepcopy(self.observation))
        report = restarted.collect(1002, 2)
        self.assertEqual(report["observations"]["storage"]["used_growth_bytes"], 20 * 1024 * 1024)
        self.observation["boot_id"] = "different-boot"
        report = restarted.collect(1003, 3)
        self.assertEqual(report["observations"]["storage"]["used_growth_bytes"], 0)

    # STATUS DETAILS remains public; ordinary HELP omits it and STATUS has no software uptime.
    def test_sms_contract_and_version(self):
        self.engine.step(sample())
        self.engine.step(sample())
        self.info.collect()
        text = self.engine.receive_sms("2065550101", "STATUS DETAILS")
        self.assertIn("Software: " + VERSION, text)
        self.assertIn("Monitor running for: ", text)
        self.assertNotIn(
            "STATUS DETAILS", self.engine.receive_sms("2065550101", "HELP").splitlines()
        )
        status = status_message(self.engine.snapshot())
        self.assertNotIn("Monitor active", status)
        self.assertNotIn("Software", status)
        self.assertIn("NORMAL", status)

    # Rendering reorganizes cached information without performing new system or modem calls.
    def test_sysinfo_single_station_has_no_appended_status_report(self):
        self.engine.step(sample())
        self.engine.step(sample())
        with patch.object(
            self.info, "collector", side_effect=AssertionError("Unexpected collection")
        ):
            text = self.engine.request_sysinfo()
        self.assertEqual(text.splitlines().count(self.config["system_name"]), 1)
        self.assertEqual(text.splitlines().count("Monitor"), 1)
        self.assertEqual(text.count("Regular Pumping"), 1)
        self.assertNotIn("Tank and Controller", text)
        self.assertNotIn("Approximate Pump Totals", text)
        self.assertNotIn("Septic System Status", text)
        self.assertNotIn("Link Between Monitors", text)
        for field in (
            "Today:",
            "This month:",
            "This year:",
            "Pump 1:",
            "Pump 2:",
            "Phone:",
            "Storage available:",
            "Memory available:",
            "Software:",
            "Monitor software restarts:",
            "Diagnostic readings:",
        ):
            self.assertIn(field, text)

    # Both public routes apply identical strict thresholds and retain exact evidence in Health.
    def test_summary_and_expanded_health(self):
        from core.administration import Control

        controller = Control(self.engine, self.fixture.parent / "config.json")
        self.collect(0)
        for elapsed in (5, 5.1, 45, 45.1):
            with (
                patch.object(self.engine.clock, "monotonic", return_value=elapsed),
                patch.object(self.engine.clock, "time", return_value=1000 + elapsed),
            ):
                health = controller.visitor("visitor_state")
                for text in (health["information"], self.engine.request_sysinfo()):
                    self.assertEqual("Septic readings:" in text, elapsed > 5)
                    self.assertEqual("Diagnostic readings:" in text, elapsed > 45)
                    self.assertNotIn("Tank and Controller", text)
                    self.assertNotIn("Starts:", text)
                details = {s["title"]: dict(s["rows"]) for s in health["diagnostics"]}
                self.assertIn("ago", details["Input Readings"]["Latest successful read"])
                self.assertIn("second", details["Software and Monitor"]["Diagnostic readings age"])
                self.assertIn("High Water alarm", details["Tank and Controller"])
                self.assertIn(
                    "Starts: 0", details["Storage and Pump Totals"]["Approximate Pump Totals"]
                )
        self.engine.step(sample())
        self.engine.step(sample())
        self.engine.pending_rules["pump_response_mismatch"] = 0
        self.assertIn("Tank and Controller", self.engine.request_sysinfo())
        self.engine.pause_observations("PLUMBER")
        text = self.engine.request_sysinfo()
        self.assertIn("suspended until 8 PM", text)
        self.assertNotIn("Septic readings:", text)
        self.assertNotIn("Last reported septic readings:", text)
        self.assertNotIn("Pumping now.", text)

    # Missing ages remain explicit even before the first valid measurement.
    def test_missing_ages(self):
        text = "\\n".join(station_info_lines({"name": "Lift Station"}, {"quality": "unknown"}))
        self.assertIn("septic readings: age unavailable", text)
        self.assertIn("Diagnostic readings: unavailable", text)
        self.assertIn("Activity unavailable.", text)

    # Missing peer floats cannot become OFF.
    def test_station_sections_keep_distinct_ages_and_diagnostics(self):
        state = {
            "quality": "good",
            "input_age_seconds": 40,
            "generated_at": 1000,
            "alarms": {},
            "pumps": {},
            "unexpected_messages": 5,
            "pending_problems": ["pump_response_mismatch"],
        }
        info = {
            "name": "Hill Equipment",
            "number": "+12065550181",
            "uptime": 100,
            "diagnostic_age": 20,
            "software_restarts": 7,
            "send_failures": 2,
            "counts": {"sent": 123, "received": 45},
            "version": "1.44",
            "findings": ["A diagnostic warning"],
        }
        state["periodic_baseline"] = {"at": 900, "unexpected": [3, 0]}
        text = "\n".join(station_info_lines(info, state))
        self.assertIn("Septic readings: 40 sec ago", text)
        self.assertNotIn("Diagnostic readings:", text)
        self.assertIn("High Water alarm: UNKNOWN", text)
        self.assertNotIn("High Water alarm: OFF", text)
        for field in (
            "Text messages since power-up: 123 sent; 45 received",
            "Monitor software restarts: 7",
            "2 text-send failures",
            "WARNING: A diagnostic warning",
            "Unexpected text messages: 2",
            "Activity Since",
        ):
            self.assertIn(field, text)

    # Stale input reads, failed saves and stalled collection are made explicit.
    def test_stale_readings_and_save_failures(self):
        self.collect()
        self.engine.s["counter_snapshot"]["error"] = "read-only filesystem"
        codes = {f["code"] for f in self.info.snapshot(1100, 100)["findings"]}
        self.assertTrue({"inputs_stale", "diagnostics_stale", "save_failed"} <= codes)

    # Backlog age and transport failures remain visible independent of command-test completion.
    def test_message_backlog(self):
        self.collect()
        record = self.engine.queue_message(1000, "test", "+12065550101", 40)
        record["_queued_mono"] = 0
        self.engine.messages.failure_count = 1
        report = self.info.snapshot(1001, 300)
        self.assertIn("sms_backlog", [f["code"] for f in report["findings"]])
        self.assertEqual(report["sms"]["failure_count"], 1)
        self.assertNotIn("recent_errors", report["sms"])

    # Keep only aggregate API failure counts after a successful retry, separate from device totals.
    def test_send_retry_history(self):
        self.engine.messages.retry_seconds = (0,)
        self.engine.communication_tests.start("2065550101")

        # Fail only the artificial send; no real modem is accessed.
        def failed(*_):
            raise OSError("SIM unavailable")

        self.engine.messages.send_one(failed, self.engine.lock)
        result = self.engine.communication_tests.snapshot()[0]
        self.assertEqual(result["send_attempts"], 1)
        self.assertIsNone(result["send_error"])
        self.engine.messages.send_one(lambda *_: "TEST_ONLY", self.engine.lock)
        report = self.info.snapshot()
        self.assertEqual(report["sms"]["scope"], "monitor_queue")
        self.assertNotIn("recent_errors", report["sms"])
        self.assertEqual(report["sms"]["failure_count"], 1)
        self.assertIsNotNone(report["sms"]["last_part_submitted_at"])
        self.assertEqual(report["sms"]["attempt_count"], 2)
        self.assertEqual(report["sms"]["terminal_unsent"], 0)

    # A blocked diagnostic collector cannot hold the engine lock or delay initial high water.
    def test_slow_diagnostics_do_not_delay_high_water(self):
        entered = threading.Event()
        release = threading.Event()

        # Pause only the private fixture collector; never exhaust actual resources.
        def slow(_):
            entered.set()
            release.wait(3)
            return copy.deepcopy(self.observation)

        self.info.collector = slow
        thread = threading.Thread(target=self.info.collect, daemon=True)
        thread.start()
        self.assertTrue(entered.wait(1))
        try:
            began = time.monotonic()
            self.engine.step(sample(high_water=True))
            self.engine.step(sample(high_water=True))
            self.assertLess(time.monotonic() - began, 0.5)
            self.assertIn("high_water", self.engine.s["alarms"])
        finally:
            release.set()
            thread.join(2)

    # Pseudo-files use MemAvailable, and missing kernel fields remain explicitly unavailable.
    def test_linux_collector_missing_files_is_honest(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
            proc = Path(folder)
            (proc / "meminfo").write_text("MemTotal: 1000 kB\nMemFree: 100 kB\nCached: 500 kB\n")
            data = linux_observations(self.config, proc)
            self.assertIsNone(data["ram"]["available_bytes"])
            self.assertIn("process", data["errors"])
            self.assertNotIn("device_uptime_seconds", data)

    # Useful common diagnostics work without an engine, but cannot claim monitoring is running.
    def test_offline_diagnostics(self):
        report = offline_report(self.config)
        self.assertFalse(report["monitor_running"])
        self.assertEqual(report["version"], VERSION)
        self.assertIn("monitor_stopped", [f["code"] for f in report["findings"]])

    # Local command fixtures prove output retention, boundedness and timeout cleanup.
    def test_bounded_command_diagnostics(self):
        text = "$(not-a-shell); literal"
        result = command_output(
            [
                sys.executable,
                "-c",
                'import sys;print(sys.argv[1]);print("bad SIM",file=sys.stderr);sys.exit(2)',
                text,
            ]
        )
        self.assertEqual(result["exit_code"], 2)
        self.assertIn(text, result["output"])
        self.assertIn("bad SIM", result["output"])
        with self.assertRaises(TimeoutError):
            command_output([sys.executable, "-c", "import time;time.sleep(2)"], 0.05)
        with self.assertRaises(ValueError):
            command_output([sys.executable, "-c", 'print("x"*1000)'], limit=100)

    # Native normalization accepts supported status fields without equating data access with SMS service.
    def test_native_status_normalization(self):
        from targets.advantech.adapter import system_observations

        # Provide vendor-shaped outputs without running any modem commands.
        def output(command, timeout):
            return {
                "exit_code": 0,
                "output": {
                    "mobile": "Registration : Home Network\nOperator : Example\nSignal Strength : -90 dBm",
                    "sys": "Temperature : 45 C",
                    "module": "SIM Status : Ready",
                }[command[1]],
            }

        with patch("core.system_information.command_output", side_effect=output) as called:
            report = system_observations(self.config, {})
        self.assertTrue(report["cellular"]["registered"])
        self.assertEqual(report["temperature_c"], 45)
        self.assertEqual(report["sim_state"], "Ready")
        self.assertEqual(report["sms_totals"]["scope"], "unavailable")
        self.assertEqual(
            [call.args[0] for call in called.call_args_list],
            [["status", "mobile"], ["status", "sys"], ["status", "module"]],
        )
        self.assertTrue(all(call.args[1] == 15 for call in called.call_args_list))

    # Pending storage writes only become overdue after their scheduled deadline and grace.
    def test_changed_totals_overdue_without_false_idle_warning(self):
        self.collect()
        self.engine.counter_store.next_due = 1
        self.assertIn(
            "save_overdue", [f["code"] for f in self.info.snapshot(1100, 100)["findings"]]
        )
        self.engine.counter_store.saved = {
            pump: {
                key: self.engine.s["pumps"][pump][key]
                for key in ("starts", "observed_runtime_seconds")
            }
            for pump in ("pump1", "pump2")
        }
        self.assertNotIn(
            "save_overdue", [f["code"] for f in self.info.snapshot(1100, 100)["findings"]]
        )

    # An active inspection and a blocked SIM are visible without inventing septic conditions.
    def test_inspection_and_sim_readiness(self):
        self.engine.s["monitor_mode"] = "PLUMBER"
        self.overrides = {"sim_state": "PIN required"}
        report = self.collect()
        codes = {f["code"] for f in report["findings"]}
        self.assertTrue({"inspection", "sim_not_ready"} <= codes)
        self.assertIn("SIM: PIN required", sysinfo_message(report))

    # Keep ordinary diagnostic values readable and distinguish unavailable evidence.
    def test_readable_sections_preserve_unknowns_and_traffic_scope(self):
        report = self.collect()
        sections = diagnostic_sections(report)
        rows = {label: value for group in sections for label, value in group["rows"]}
        self.assertEqual(rows["Monitor software"], VERSION)
        self.assertEqual(rows["All-device SMS sent since power-up"], "Unavailable")
        self.assertIn("MB", rows["Storage free"])
        report["observations"]["sms_totals"] = {
            "scope": "all_device_since_boot",
            "sent": 12,
            "received": 8,
        }
        report["observations"]["cellular"]["operator"] = {"unexpected": "structure"}
        rows = {
            label: value for group in diagnostic_sections(report) for label, value in group["rows"]
        }
        self.assertEqual(rows["All-device SMS sent since power-up"], "12")
        self.assertEqual(rows["All-device SMS received since power-up"], "8")
        self.assertEqual(rows["Operator"], "Unavailable")
        self.assertTrue(all(isinstance(value, str) for value in rows.values()))

    # Expired/exhausted messages and admission failures must not disappear into a healthy summary.
    def test_unsent_and_rejected_messages_are_visible(self):
        expired = self.engine.queue_message(1000, "expired", "+12065550101", 20)
        expired["_queued_mono"] = self.engine.clock.monotonic() - self.engine.messages.max_age - 1
        self.engine.messages.retry_seconds = ()
        self.engine.queue_message(1000, "exhausted", "+12065550102", 20)

        def fail(*args):
            raise OSError("test failure")

        while self.engine.messages.send_one(fail, self.engine.lock):
            pass
        self.engine.messages.rejected = 1
        report = self.collect()
        self.assertEqual(report["sms"]["terminal_unsent"], 2)
        self.assertTrue(any(f["code"] == "sms_not_sent" for f in report["findings"]))
        self.assertTrue(
            any(
                row[0] == "Messages not submitted since software start"
                for section in report["sections"]
                for row in section["rows"]
            )
        )

    # Consequential resource findings and persistent clock uncertainty qualify; unknown cannot clear.
    def test_problem_history_resources(self):
        self.overrides = {
            "clock": {"verified": False},
            "ram": {"available_bytes": 1, "total_bytes": 100},
        }
        self.collect(1)
        records = self.engine.problem_details.monitor_records
        self.assertEqual(records[-1].first, ("ram_low",))
        self.collect(2)
        self.assertEqual(records[-1].latest, ("clock", "ram_low"))
        self.overrides = {}
        self.collect(3)
        self.assertIsNone(records[-1].ended)
        self.overrides = {"clock": {"verified": True}}
        self.collect(4)
        self.assertIsNotNone(records[-1].ended)
