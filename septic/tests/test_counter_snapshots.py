"""Approximate persistent meters: bounded writes, recovery and live input safety."""

from core.configuration import load as load_template
import copy
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from core.counter_snapshots import CounterSnapshots, SIZE, encode, decode, empty_totals
from tests.observations import SettledEngine
from core import linux_storage as storage
from tests.observations import sample

NOW = 1800000000


class SnapshotTests(unittest.TestCase):
    # Run setUp.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "counters"
        self.store = CounterSnapshots(self.path, storage, now=NOW, mono=0)
        self.totals = empty_totals()

    # Check periodic timestamp even when idle and no per poll writes.
    def test_periodic_timestamp_even_when_idle_and_no_per_poll_writes(self):
        for t in (0, 1, 3600, 43199):
            self.assertFalse(self.store.checkpoint(self.totals, NOW + t, t))
        self.assertFalse(self.path.exists())
        self.assertTrue(self.store.checkpoint(self.totals, NOW + 43200, 43200))
        first = self.store.paths[0].read_bytes()
        self.assertEqual(len(first), SIZE)
        self.assertTrue(self.store.checkpoint(self.totals, NOW + 86400, 86400))
        self.assertEqual(self.store.paths[0].read_bytes(), first)
        self.assertEqual(self.store.sequence, 2)
        restored = CounterSnapshots(self.path, storage, now=NOW + 90000)
        self.assertEqual(restored.sequence, 2)
        self.assertEqual(restored.startup_gap_seconds, 3600)
        self.assertEqual(len(list(self.path.iterdir())), 2)

    # Check alternates in place and shutdown skips unchanged.
    def test_alternates_in_place_and_shutdown_skips_unchanged(self):
        for n in range(3):
            self.totals["pump1"]["starts"] = n + 1
            self.assertTrue(self.store.checkpoint(self.totals, NOW + n, n, shutdown=True))
            if n == 0:
                inode = self.store.paths[0].stat().st_ino
        self.assertEqual(self.store.paths[0].stat().st_ino, inode)
        self.assertEqual(decode(self.store.paths[0].read_bytes())["sequence"], 3)
        self.assertEqual(decode(self.store.paths[1].read_bytes())["sequence"], 2)
        self.assertFalse(self.store.checkpoint(self.totals, NOW + 4, 4, shutdown=True))

    # Check interrupted write keeps last committed and retry target.
    def test_interrupted_write_keeps_last_committed_and_retry_target(self):
        self.totals["pump1"]["starts"] = 7
        self.store.checkpoint(self.totals, NOW, 0, shutdown=True)
        good = self.store.paths[0].read_bytes()
        self.totals["pump1"]["starts"] = 8

        # Run partial.
        def partial(path, payload):
            path.write_bytes(payload[:80])
            raise OSError("power failure during write")

        with patch.object(storage, "write_fixed_snapshot", side_effect=partial):
            self.assertFalse(self.store.checkpoint(self.totals, NOW + 43200, 43200))
        self.assertEqual(self.store.sequence, 1)
        self.assertEqual(self.store.paths[0].read_bytes(), good)
        recovered = CounterSnapshots(self.path, storage, now=NOW + 43201)
        self.assertEqual(recovered.totals["pump1"]["starts"], 7)
        self.assertIsNone(recovered.restore_warning)
        self.assertIsNone(recovered.error)
        self.assertFalse(self.store.checkpoint(self.totals, NOW + 43201, 43201))
        self.assertTrue(self.store.checkpoint(self.totals, NOW + 43500, 43500))
        self.assertEqual(self.store.paths[0].read_bytes(), good)

    # Check bad checksum and both corrupt never silently claim complete totals.
    def test_bad_checksum_and_both_corrupt_never_silently_claim_complete_totals(self):
        self.store.checkpoint(self.totals, NOW, 0, shutdown=True)
        data = self.store.paths[0].read_bytes().replace(b'"starts":0', b'"starts":9', 1)
        self.store.paths[0].write_bytes(data)
        restored = CounterSnapshots(self.path, storage, now=NOW + 1)
        self.assertTrue(restored.totals_incomplete)
        self.assertIsNotNone(restored.error)
        restored.checkpoint(self.totals, NOW + 301, 300)
        again = CounterSnapshots(self.path, storage, now=NOW + 302)
        self.assertTrue(again.totals_incomplete)
        with self.assertRaises(ValueError):
            decode(data)

    # Check invalid fields do not validate even with matching checksum.
    def test_invalid_fields_do_not_validate_even_with_matching_checksum(self):
        self.store.checkpoint(self.totals, NOW, 0, shutdown=True)
        payload = decode(self.store.paths[0].read_bytes())
        for field, value in (("sequence", -1), ("version", True), ("saved_at", -1)):
            invalid = copy.deepcopy(payload)
            invalid[field] = value
            with self.assertRaises(ValueError):
                decode(encode(invalid))
        for value in (-1, True):
            invalid = copy.deepcopy(payload)
            invalid["totals"]["pump1"]["starts"] = value
            with self.assertRaises(ValueError):
                decode(encode(invalid))

    # Check clock reversal does not drive save cadence or invent downtime.
    def test_clock_reversal_does_not_drive_save_cadence_or_invent_downtime(self):
        self.store.checkpoint(self.totals, NOW, 0, shutdown=True)
        recovered = CounterSnapshots(self.path, storage, now=NOW - 10, mono=0)
        self.assertIsNone(recovered.startup_gap_seconds)
        self.assertFalse(recovered.checkpoint(self.totals, NOW - 100, 43199))
        self.assertTrue(recovered.checkpoint(self.totals, NOW - 100, 43200))

    # Run engine.
    def engine(self):
        c = load_template("targets/simulator/config.json")
        c.update(
            station_role="standalone",
            partner={"number": ""},
            simulator_partner_port=None,
            simulator_peer_number="",
        )
        c["volatile_directory"] = self.temp.name
        c["subscriptions_file"] = str(Path(self.temp.name) / "subscriptions.txt")
        c["counter_snapshot_directory"] = str(self.path)
        return SettledEngine(c)

    # A restart before the first checkpoint must not report a storage failure.
    def test_fresh_restart_and_valid_fallback_are_quiet(self):
        e = self.engine()
        self.assertFalse(e.counter_store.error)
        resumed = self.engine()
        self.assertIsNone(resumed.counter_store.error)
        self.assertNotIn("counter_snapshot_failure", resumed.s["alarms"])
        self.assertFalse(
            [r for r in resumed.problem_details.monitor_records if r.family == "counter_storage"]
        )
        resumed.checkpoint_counters(shutdown=True)
        resumed.counter_store.paths[1].write_bytes(b"torn")
        recovered = self.engine()
        self.assertNotIn("counter_snapshot_failure", recovered.s["alarms"])
        self.assertFalse(
            [r for r in recovered.problem_details.monitor_records if r.family == "counter_storage"]
        )
        self.assertTrue(recovered.counter_store.upgrade_pending)
        recovered.checkpoint_counters(shutdown=True)
        self.assertIsNone(recovered.counter_store.error)
        self.assertFalse(recovered.counter_store.upgrade_pending)
        for path in recovered.counter_store.paths:
            self.assertEqual(decode(path.read_bytes())["totals"], empty_totals())
        for path in recovered.counter_store.paths:
            path.write_bytes(b"bad")
        lost = self.engine()
        self.assertIn("counter_snapshot_failure", lost.s["alarms"])
        self.assertTrue(lost.counter_store.totals_incomplete)
        self.assertTrue(
            [r for r in lost.problem_details.monitor_records if r.family == "counter_storage"]
        )

    # Check restart restores totals excludes downtime and does not add start.
    def test_restart_restores_totals_excludes_downtime_and_does_not_add_start(self):
        e = self.engine()
        for t, running in ((0, False), (1, True), (2, True), (3, True)):
            e.step(sample(lead_request=True, s1_request=True, pump1_running=running), NOW + t, t)
        self.assertEqual(e.s["pumps"]["pump1"]["starts"], 1)
        self.assertEqual(e.s["pumps"]["pump1"]["observed_runtime_seconds"], 2)
        e.checkpoint_counters(now=NOW + 3, mono=3, shutdown=True)
        resumed = self.engine()
        resumed.step(sample(lead_request=True, s1_request=True, pump1_running=True), NOW + 3600, 0)
        resumed.step(sample(lead_request=True, s1_request=True, pump1_running=True), NOW + 3601, 1)
        self.assertEqual(resumed.s["pumps"]["pump1"]["starts"], 1)
        self.assertEqual(resumed.s["pumps"]["pump1"]["observed_runtime_seconds"], 3)
        self.assertFalse(resumed.s["pumps"]["pump1"]["run_start_observed"])
        resumed.step(sample(), NOW + 3602, 2)
        resumed.step(sample(lead_request=True, s1_request=True, pump1_running=True), NOW + 3603, 3)
        self.assertEqual(resumed.s["pumps"]["pump1"]["starts"], 2)

    # Check failed save warns retries and does not clear high water.
    def test_failed_save_warns_retries_and_does_not_clear_high_water(self):
        e = self.engine()
        with patch.object(storage, "write_fixed_snapshot", side_effect=OSError("read only")):
            self.assertFalse(e.checkpoint_counters(NOW, e.started_mono + 43200))
        self.assertIn("counter_snapshot_failure", e.s["alarms"])
        e.step(sample(high_water=True), NOW + 1, 1)
        self.assertIn("high_water", e.s["alarms"])
        e.checkpoint_counters(NOW + 301, e.started_mono + 43500)
        self.assertNotIn("counter_snapshot_failure", e.s["alarms"])
        self.assertIn("high_water", e.s["alarms"])

    # Check slow snapshot does not hold alarm engine memory lock.
    def test_slow_snapshot_does_not_hold_alarm_engine_memory_lock(self):
        e = self.engine()
        entered = threading.Event()
        release = threading.Event()
        e.step(sample(), NOW, 0)
        original = storage.write_fixed_snapshot

        # Run slow.
        def slow(path, payload):
            entered.set()
            release.wait(3)
            original(path, payload)

        with patch.object(storage, "write_fixed_snapshot", side_effect=slow):
            worker = threading.Thread(
                target=lambda: e.checkpoint_counters(NOW, e.started_mono + 43200)
            )
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                self.assertTrue(e.lock.acquire(timeout=0.5))
                e.lock.release()
                e.step(
                    sample(lead_request=True, s1_request=True, high_water=True, pump1_running=True),
                    NOW + 1,
                    1,
                )
                self.assertIn("high_water", e.s["alarms"])
                self.assertEqual(e.activity.rows[0][0], 1)
            finally:
                release.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(e.counter_store.saved_activity[3][0], 0)
        self.assertTrue(e.checkpoint_counters(NOW + 2, 2, shutdown=True))
        self.assertEqual(self.engine().activity.rows[0][0], 1)

    # Older slots must load without inventing any calendar totals.
    def test_calendar_upgrade_and_invalid_snapshot_fallback(self):
        self.totals["pump1"]["starts"] = 23
        self.store.checkpoint(self.totals, NOW, 0, shutdown=True)
        old = decode(self.store.paths[0].read_bytes())
        old["version"] = 5
        del old["activity"]
        self.store.paths[0].write_bytes(encode(old))
        e = self.engine()
        self.assertEqual(e.s["pumps"]["pump1"]["starts"], 23)
        self.assertIsNone(e.activity.record())
        e.step(sample(), NOW, 0)
        e.step(sample(lead_request=True, s1_request=True, pump1_running=True), NOW + 1, 1)
        e.checkpoint_counters(NOW + 1, 1, shutdown=True)
        saved = decode(self.store.paths[1].read_bytes())
        self.assertEqual(saved["activity"][3], [1, 0, 0])
        for invalid in (False, -1, 2, 1.0):
            bad = copy.deepcopy(saved)
            bad["activity"][3][0] = invalid
            self.store.paths[1].write_bytes(encode(bad))
            self.assertEqual(self.engine().s["pumps"]["pump1"]["starts"], 23)
        e.reset_totals()
        for slot in self.store.paths:
            self.assertIsNone(decode(slot.read_bytes())["activity"])

    # Check history start is preserved across snapshots and restarts.
    def test_history_start_is_preserved_across_snapshots_and_restarts(self):
        self.assertEqual(self.store.totals_started_at, NOW)
        self.store.checkpoint(self.totals, NOW + 43200, 43200)
        restored = CounterSnapshots(self.path, storage, now=NOW + 90000, mono=0)
        self.assertEqual(restored.totals_started_at, NOW)
        restored.checkpoint(self.totals, NOW + 133200, 43200)
        latest = decode(restored.paths[restored.active].read_bytes())
        self.assertEqual(latest["version"], 6)
        self.assertEqual(latest["totals_started_at"], NOW)
        self.assertNotEqual(latest["saved_at"], NOW)

    # Check legacy snapshot upgrade preserves totals without inventing origin.
    def test_legacy_snapshot_upgrade_preserves_totals_without_inventing_origin(self):
        self.totals["pump1"]["starts"] = 23
        self.store.checkpoint(self.totals, NOW, 0, shutdown=True)
        payload = decode(self.store.paths[0].read_bytes())
        payload["version"] = 1
        del payload["activity"]
        del payload["panel_alarm"]
        del payload["periodic_status"]
        del payload["totals_started_at"]
        original = encode(payload)
        self.store.paths[0].write_bytes(original)
        restored = CounterSnapshots(self.path, storage, now=NOW + 5000, mono=0)
        self.assertEqual(restored.totals["pump1"]["starts"], 23)
        self.assertIsNone(restored.totals_started_at)
        self.assertTrue(restored.checkpoint(restored.totals, NOW + 5001, 1, shutdown=True))
        self.assertEqual(restored.paths[0].read_bytes(), original)
        latest = decode(restored.paths[1].read_bytes())
        self.assertEqual(latest["version"], 6)
        self.assertIsNone(latest["totals_started_at"])
        again = CounterSnapshots(self.path, storage, now=NOW + 6000)
        self.assertEqual(again.totals["pump1"]["starts"], 23)
        self.assertIsNone(again.totals_started_at)

    # Check corrupt history or invalid startup clock cannot invent start date.
    def test_corrupt_history_or_invalid_startup_clock_cannot_invent_start_date(self):
        self.path.mkdir()
        self.store.paths[0].write_text("broken")
        failed = CounterSnapshots(self.path, storage, now=NOW)
        self.assertTrue(failed.totals_incomplete)
        self.assertEqual(failed.totals_started_at, NOW)
        with tempfile.TemporaryDirectory() as temp:
            unclocked = CounterSnapshots(temp, storage, now=0)
            self.assertIsNone(unclocked.totals_started_at)
            unclocked.checkpoint(self.totals, NOW, 43200)
            restored = CounterSnapshots(temp, storage, now=NOW + 1)
            self.assertIsNone(restored.totals_started_at)

    # Check origin field is checked and required for new format.
    def test_origin_field_is_checked_and_required_for_new_format(self):
        self.store.checkpoint(self.totals, NOW, 0, shutdown=True)
        payload = decode(self.store.paths[0].read_bytes())
        for value in (-1, True, "today"):
            invalid = copy.deepcopy(payload)
            invalid["totals_started_at"] = value
            with self.assertRaises(ValueError):
                decode(encode(invalid))
        del payload["totals_started_at"]
        with self.assertRaises(ValueError):
            decode(encode(payload))
