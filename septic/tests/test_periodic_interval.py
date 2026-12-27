"""Periodic deltas, OFF wording and bounded baseline persistence."""

import tempfile
import unittest
from core.sms_text import periodic_baseline
from core.daily_status import validate_schedule
from core.counter_snapshots import CounterSnapshots, encode, decode
from core import linux_storage


# Supply explicit cumulative meters and history origin independent of display wording.
def state():
    return {
        "generated_at": 1793462400.0,
        "quality": "good",
        "alarms": {},
        "pump_modes": {},
        "system_name": "Lakeside",
        "display_timezone": "America/Los_Angeles",
        "pumps": {
            p: {"starts": 82, "observed_runtime_seconds": 43200.0} for p in ("pump1", "pump2")
        },
        "counter_snapshot": {"totals_started_at": 1790000000.0},
    }


class PeriodicIntervalTests(unittest.TestCase):
    # The existing fixed-size alternating snapshots carry baselines without extra files.
    def test_snapshot_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            store = CounterSnapshots(td, linux_storage)
            baseline = periodic_baseline(state())
            baseline["local"] = [1790000000.0, 82, 43200.0, 82, 43200.0]
            baseline["peer"] = list(baseline["local"])
            baseline["number"] = "+12065550181"
            schedule = {"checked_date": "2026-11-01", "activity": False, "baseline": baseline}
            validate_schedule(schedule)
            self.assertTrue(
                store.checkpoint(
                    store.totals, 1793462400.0, 0, shutdown=True, periodic_status=schedule
                )
            )
            restored = CounterSnapshots(td, linux_storage)
            self.assertEqual(restored.periodic_status, schedule)
            payload = decode(store.paths[0].read_bytes())
            self.assertEqual(len(encode(payload)), 1024)

    # Corrupt baselines cannot enter a valid checksummed snapshot.
    def test_invalid_baseline(self):
        baseline = periodic_baseline(state())
        baseline["local"] = [None, -1, 0, 0, 0]
        with self.assertRaises(ValueError):
            validate_schedule({"checked_date": None, "activity": False, "baseline": baseline})

    # The schedule baseline changes in RAM without adding an early flash checkpoint.
    def test_baseline_change_keeps_checkpoint_interval(self):
        with tempfile.TemporaryDirectory() as td:
            store = CounterSnapshots(td, linux_storage)
            schedule = {
                "checked_date": None,
                "activity": False,
                "baseline": periodic_baseline(state()),
            }
            self.assertTrue(
                store.checkpoint(
                    store.totals, 1793462400.0, 0, shutdown=True, periodic_status=schedule
                )
            )
            saved = store.paths[0].read_bytes()
            schedule["baseline"]["at"] += 3600
            self.assertFalse(
                store.checkpoint(store.totals, 1793466000.0, 3600, periodic_status=schedule)
            )
            self.assertEqual(store.paths[0].read_bytes(), saved)

    # Unexpected-message deltas share interval/grouping, without changing baselines on a query.
    def test_unexpected_counts_both_stations(self):
        from core.sms_text import sysinfo_report

        value = state()
        peer = state()
        value["unexpected_messages"] = 0
        peer["unexpected_messages"] = 0
        baseline = periodic_baseline(value)
        value["periodic_baseline"] = baseline
        value["unexpected_messages"] = 4
        peer["unexpected_messages"] = 2
        peer["periodic_baseline"] = {"at": baseline["at"], "unexpected": [0, 0]}

        def info(name):
            return {"name": name, "number": "", "anomalies": {}}

        peer_text = sysinfo_report(peer, info("Sand Filter"), {}, local_only=True)
        link = {
            "configured": True,
            "name": "Sand Filter",
            "summary": "Cellular link between the monitors is OK.",
        }
        text = sysinfo_report(value, info("Lakeside"), link, peer_report=peer_text)
        self.assertEqual(text.count("Unexpected text messages:"), 2)
        self.assertEqual(baseline["unexpected"], [0, 0])
        value["unexpected_messages"] = 0
        self.assertNotIn("Unexpected text messages:", sysinfo_report(value, info("Lakeside"), {}))
