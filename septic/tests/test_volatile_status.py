"""Verify bounded RAM retention and the file-based STATUS reply contract.

All generated files live in private temporary tmpfs directories. No real SMS,
router, or live simulator inputs are used. Publication failure is deliberately
injected to prove high-water processing does not depend on file storage.
"""

from core.configuration import load as load_template
import copy
import os
from pathlib import Path
import tempfile
import time
import unittest
from tests.status_expectations import LOCAL_HEALTHY, REASSURANCE
from unittest.mock import patch
from core.monitoring_engine import Engine
from core.sms_text import alarm_message, warning_context
from core.volatile_status import read_status
from core.linux_storage import require_ram_filesystem
from tests.observations import sample

CONFIG = load_template("targets/simulator/config.json")
CONFIG.update(
    station_role="standalone",
    partner={"number": ""},
    simulator_partner_port=None,
    simulator_peer_number="",
)


class VolatileStatusTests(unittest.TestCase):
    # Run setUp.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        self.c = copy.deepcopy(CONFIG)
        self.c["volatile_directory"] = self.temp.name
        self.c["counter_snapshot_directory"] = self.temp.name + "/counter-snapshots"
        self.c.pop("subscriptions_file", None)
        self.c["retention"] = {"events": 3, "test_messages": 2}
        self.e = Engine(self.c)
        self.path = Path(self.temp.name) / "status.txt"

    # Check bounded events messages and payloads.
    def test_bounded_events_messages_and_payloads(self):
        for i in range(10):
            self.e.event(i, "test", "é" * 3000)
            self.e.sms(i, "é" * 10000)
        self.assertEqual(len(self.e.events), 3)
        self.assertEqual(len(self.e.outbox), 2)
        self.assertEqual(self.e.dropped, {"events": 8, "test_messages": 8})
        self.assertTrue(all(len(r["detail"].encode()) <= 1024 for r in self.e.events))
        self.assertTrue(
            all(len(r["message"].encode()) <= self.c["status_max_bytes"] for r in self.e.outbox)
        )
        self.assertEqual([r["id"] for r in self.e.recent("events")], [11, 10, 9])

    # Writers and readers share one lock for ids, retention and coherent copies.
    def test_concurrent_event_history(self):
        from concurrent.futures import ThreadPoolExecutor

        def produce():
            for i in range(100):
                self.e.event(i, "thread", "detail")
                ids = [r["id"] for r in self.e.recent("events")]
                self.assertEqual(ids, sorted(set(ids), reverse=True))

        before = self.e.event_id
        with ThreadPoolExecutor(max_workers=4) as workers:
            list(workers.map(lambda _: produce(), range(4)))
        self.assertEqual(self.e.event_id, before + 400)
        self.assertEqual(self.e.dropped["events"], before + 400 - 3)
        self.assertEqual(
            [r["id"] for r in self.e.recent("events")], [before + 400, before + 399, before + 398]
        )

    # A delayed normal report must not overwrite an already published warning.
    def test_publication_sequences_prevent_regression(self):
        self.e.step(sample())
        older = self.e.capture_report()
        self.e.step(sample(high_water=True))
        newer = self.e.capture_report()
        self.e.publish_report(*newer)
        expected = self.path.read_bytes()
        self.e.publish_report(*older)
        self.assertEqual(self.path.read_bytes(), expected)
        self.assertNotEqual(older[1]["alarms"], newer[1]["alarms"])

    # Check snapshot is bounded replacement not history.
    def test_snapshot_is_bounded_replacement_not_history(self):
        self.e.step(sample())
        for _ in range(10):
            self.e.step(sample(lead_request=True))
        self.assertEqual(
            sorted(p.name for p in Path(self.temp.name).iterdir()),
            [
                "counter-snapshots",
                "status.txt",
                "subscriptions.txt",
                "subscriptions.txt.established",
                "subscriptions.txt.lock",
                "subscriptions.txt.pairing.json",
                "subscriptions.txt.pairing.json.bak",
                "subscriptions.txt.pairing.json.lock",
            ],
        )
        self.assertLessEqual(self.path.stat().st_size, self.c["status_max_bytes"])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        body = self.path.read_text()
        self.assertIn(LOCAL_HEALTHY, body)
        self.assertNotIn("Pump 1", body)
        self.assertNotIn("Tank and Controller", body)
        self.assertNotIn("No action needed.", body)
        self.assertNotIn("stop_float", body)

    # Check status sender authorized and uses file.
    def test_status_sender_authorized_and_uses_file(self):
        self.e.step(sample())
        # The hook must read the emitted report, not issue another Modbus read.
        with patch("core.monitor_service.read_once", side_effect=AssertionError("must not poll")):
            reply = self.e.request_status("TEST_RECIPIENT")
        self.assertEqual(reply, "")
        self.assertIn("TEST_RECIPIENT", self.e.homeowner.pending)
        self.e.step(sample())
        self.assertEqual(self.e.outbox[-1]["recipient"], "TEST_RECIPIENT")
        self.assertIn(REASSURANCE, self.e.outbox[-1]["message"])
        before = len(self.e.outbox)
        with self.assertRaises(ValueError):
            self.e.request_status("UNAUTHORIZED")
        self.assertEqual(len(self.e.outbox), before)

    # Check startup publication replaces previous good report.
    def test_startup_publication_replaces_previous_good_report(self):
        self.e.step(sample())
        self.assertIn(LOCAL_HEALTHY, self.path.read_text())
        new = Engine(self.c)
        new.publish()  # main() does this before starting reader/server.
        self.assertIn("Readings unavailable", self.path.read_text())
        self.assertNotIn(LOCAL_HEALTHY, self.path.read_text())

    # Check missing stale and future reports not healthy.
    def test_missing_stale_and_future_reports_not_healthy(self):
        self.assertIn(
            "A current status report is unavailable",
            read_status(
                self.path, self.c["status_max_age_seconds"], self.c["status_max_bytes"], time.time()
            ),
        )
        self.e.step(sample())
        old = time.time() - 60
        os.utime(self.path, (old, old))
        self.assertTrue(
            "last report is out of date"
            in read_status(
                self.path, self.c["status_max_age_seconds"], self.c["status_max_bytes"], time.time()
            )
        )
        future = time.time() + 60
        os.utime(self.path, (future, future))
        self.assertTrue(
            "last report is out of date"
            in read_status(
                self.path, self.c["status_max_age_seconds"], self.c["status_max_bytes"], time.time()
            )
        )

    # Check oversized report rejected.
    def test_oversized_report_rejected(self):
        self.path.write_text("x" * (self.c["status_max_bytes"] + 1))
        self.assertIn(
            "A current status report is unavailable",
            read_status(
                self.path, self.c["status_max_age_seconds"], self.c["status_max_bytes"], time.time()
            ),
        )

    # Check publication failure does not block high alarm.
    def test_publication_failure_does_not_block_high_alarm(self):
        with patch(
            "core.monitoring_engine.write_status", side_effect=OSError("simulated RAM file failure")
        ):
            self.e.step(sample(high_water=True))
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertTrue(
            any(
                r["message"].partition("\n")[2]
                == warning_context(
                    alarm_message("high_water", "raise"), self.e.snapshot(), ["high_water"], "raise"
                )
                for r in self.e.outbox
            )
        )
        self.assertIn("simulated RAM file failure", self.e.s["status_file_error"])
        self.e.step(sample(high_water=True))
        self.assertIsNone(self.e.s["status_file_error"])
        self.assertIn("A septic tank is too full.", self.path.read_text())

    # Check gap report never presents old feedback as current.
    def test_gap_report_never_presents_old_feedback_as_current(self):
        self.e.step(sample(pump1_running=True))
        self.e.step({"ok": False, "error": "connection lost"})
        body = read_status(
            self.path, self.c["status_max_age_seconds"], self.c["status_max_bytes"], time.time()
        )
        self.assertIn("Readings unavailable", body)
        self.assertNotIn("Pump 1 is running.", body)
        self.assertNotIn("Pump 1: stopped;", body)

    # Check restart does not load existing status file.
    def test_restart_does_not_load_existing_status_file(self):
        self.e.step(sample(), now=1000, mono=0)
        self.e.step(sample(pump1_running=True), now=1001, mono=1)
        self.assertEqual(self.e.s["pumps"]["pump1"]["starts"], 1)
        other = Engine(self.c)
        self.assertEqual(other.s["pumps"]["pump1"]["starts"], 0)
        self.assertEqual(len(other.outbox), 0)
        self.assertEqual(other.s["quality"], "unknown")

    # Check ram mount enforced.
    def test_ram_mount_enforced(self):
        self.assertEqual(require_ram_filesystem(self.temp.name), Path(self.temp.name))
        with self.assertRaises(ValueError):
            require_ram_filesystem("/home/pat/advantech/should-not-create-status-here")

    # Check lag window is bounded.
    def test_lag_window_is_bounded(self):
        self.e.c["pumping_watch"] = {"enabled": False}
        for i in range(10):
            self.e.step(sample(), now=1000 + i * 2, mono=i * 2)
            self.e.step(
                sample(lead_request=True, s1_request=True, s2_request=True),
                now=1001 + i * 2,
                mono=i * 2 + 1,
            )
        self.assertEqual(len(self.e.s["lag_starts"]), self.c["lag_start_limit"])
        self.assertIn("frequent_lag_float", self.e.s["alarms"])


if __name__ == "__main__":
    unittest.main()
