"""Weekly cadence, missed deadlines and recovery, without modifying live data."""

from datetime import datetime
import tempfile
import unittest
from tests.private_station import private_root, standalone
from zoneinfo import ZoneInfo
from core.daily_status import DailyStatus
from core.monitoring_engine import Engine
from core.counter_snapshots import CounterSnapshots, decode, encode
from core import linux_storage as storage
from tests.observations import sample


# Use Pacific calendar time for the station fixtures.
def at(day, hour=10, minute=0):
    return (
        datetime.fromisoformat(day)
        .replace(hour=hour, minute=minute, tzinfo=ZoneInfo("America/Los_Angeles"))
        .timestamp()
    )


class DailyStatusTests(unittest.TestCase):
    # Wednesday uses local ten across zones/DST and never repeats after a clean restart.
    def test_weekly_local_deadline_zones_dst_and_restart(self):
        for zone in ("America/Los_Angeles", "America/New_York", "Europe/London"):
            schedule = DailyStatus(zone)
            for day in ("2026-10-28", "2026-11-04", "2026-11-25", "2027-03-17", "2027-11-10"):
                with self.subTest(zone=zone, day=day):
                    dt = datetime.fromisoformat(day).replace(tzinfo=ZoneInfo(zone))
                    self.assertFalse(schedule.due(dt.replace(hour=8).timestamp()))
                    self.assertFalse(schedule.due(dt.replace(hour=9, minute=59).timestamp()))
                    self.assertTrue(schedule.due(dt.replace(hour=10).timestamp()))
                    schedule = DailyStatus(zone, schedule.state)
                    self.assertFalse(schedule.due(dt.replace(hour=10, second=5).timestamp()))
            # Idle weekdays do not become late weekly sends.
            for day in (11, 12, 13, 14, 15, 16):
                self.assertFalse(
                    schedule.due(datetime(2027, 11, day, 10, tzinfo=ZoneInfo(zone)).timestamp())
                )

    # Neither a missed minute nor a clock rollback can trigger a late check-in.
    def test_wednesday_only_and_no_catch_up(self):
        schedule = DailyStatus(
            "America/Los_Angeles", {"checked_date": "2026-11-01", "activity": False}
        )
        self.assertFalse(schedule.due(at("2026-11-04", 10, 1)))
        self.assertFalse(schedule.due(at("2026-11-05")))
        self.assertFalse(schedule.due(at("2026-11-08")))
        self.assertTrue(schedule.due(at("2026-11-11")))
        self.assertFalse(schedule.due(at("2026-11-04"), pumping=True))

    # Pump activity survives restart but only Wednesday sends a check-in, once per date.
    def test_weekly_checkpoint_and_restart(self):
        engine = self.subscribed_station()
        config = engine.c
        monday = at("2026-10-26")
        engine.step(sample(pump1_running=True), monday - 1, -1)
        engine.step(sample(pump1_running=True), monday, 0)
        self.assertFalse(engine.outbox)
        engine.checkpoint_counters(monday, 0, shutdown=True)
        restored = Engine(config)
        self.assertTrue(restored.daily_status.state["activity"])
        wednesday = at("2026-10-28")
        restored.step(sample(), wednesday - 1, -1)
        restored.step(sample(), wednesday, 0)
        restored.step(sample(), wednesday + 1, 1)
        self.assertEqual(len(restored.outbox), 1)
        self.assertIn("Weekly Update", restored.outbox[0]["message"])
        self.assertFalse(restored.daily_status.state["activity"])
        restored.checkpoint_counters(wednesday + 1, 1, shutdown=True)
        restarted = Engine(config)
        restarted.step(sample(), wednesday + 2, 0)
        restarted.step(sample(), wednesday + 3, 1)
        self.assertFalse(restarted.outbox)

    # Check v2 snapshot migration and invalid schedule rejected.
    def test_v2_snapshot_migration_and_invalid_schedule_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            store = CounterSnapshots(directory, storage)
            store.checkpoint(store.totals, at("2026-10-26"), 0, shutdown=True)
            payload = decode(store.paths[0].read_bytes())
            payload["version"] = 2
            del payload["activity"]
            del payload["panel_alarm"]
            del payload["periodic_status"]
            store.paths[0].write_bytes(encode(payload))
            recovered = CounterSnapshots(directory, storage)
            self.assertFalse(recovered.periodic_status["activity"])
            self.assertTrue(recovered.upgrade_pending)
            recovered.checkpoint(recovered.totals, at("2026-10-26"), 0, shutdown=True)
            payload = decode(recovered.paths[recovered.active].read_bytes())
            for invalid in (
                {"checked_date": "bad", "activity": False},
                {"checked_date": None, "activity": 1},
            ):
                payload["periodic_status"] = invalid
                with self.assertRaises(ValueError):
                    decode(encode(payload))

    # A first failed read cannot trigger an unsolicited startup notification.
    def test_quiet_start_with_unavailable_reader(self):
        engine = self.subscribed_station()
        engine.step({"ok": False, "error": "reader unavailable"}, at("2026-10-26", 7), 0)
        self.assertFalse(engine.outbox)

    # Give one opted-in household a private monitor and persistent checkpoint directory.
    def subscribed_station(self):
        config = standalone(private_root(self))
        engine = Engine(config)
        engine.subscriptions.command("2065550101", "SUBSCRIBE Alice")
        engine.subscriptions.command("2065550101", "UPDATES ON")
        return engine
