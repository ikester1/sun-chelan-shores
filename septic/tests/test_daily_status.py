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
from tests.delivery_fixture import PairedDelivery
from tests.observations import sample, sand
from unittest.mock import patch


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

    def test_restart_just_before_weekly_deadline(self):
        """A restart one poll before the scheduled minute still permits one fresh update."""
        engine = self.subscribed_station()
        deadline = at("2026-11-04")
        engine.step(sample(), deadline - 2, 0)
        engine.checkpoint_counters(deadline - 2, 0, shutdown=True)
        restarted = Engine(engine.c)
        for second in range(3):
            restarted.step(sample(), deadline - 1 + second, second)
        updates = [r for r in restarted.outbox if "Weekly Update" in r["message"]]
        self.assertEqual(len(updates), 1)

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


class WeeklyAvailabilityTests(PairedDelivery):
    def setUp(self):
        """Subscribe a household before 10 AM Wednesday, then use only simulated transport."""
        self.prepare_pair(at("2026-11-04") - 2)
        self.a.subscriptions.command(self.phone, "UPDATES ON")
        self.b.subscriptions.save(self.a.subscriptions.cached_records())
        for method in ("time", "monotonic"):
            clock = patch("time." + method, getattr(self.clock, method))
            clock.start()
            self.addCleanup(clock.stop)

    def observe(self, missing=None, *, offline_until=0):
        """Keep a powered-down station silent. Restore service after the scheduled minute."""
        received = []
        for second in range(96):
            self.clock.t = second
            down = missing if 1 <= second < 70 else None
            if second == 70:
                self.a.texts_off = False
            for engine, record in ((self.a, sample()), (self.b, sand())):
                if engine is not down:
                    engine.step(record)
                    engine.messaging_progress()
            offline = 1 <= second < offline_until
            for _ in range(2):
                self.flush(
                    disconnected=bool(down) or offline, failed_sender=self.a if offline else None
                )
                for engine in self.engines:
                    if engine is not down:
                        engine.homeowner.poll()
            received.extend((second, text) for text in self.delivered if "Weekly Update" in text)
            self.delivered.clear()
        return received

    def test_primary_unavailable(self):
        """The secondary does not originate a duplicate update when Lift is down."""
        self.assertEqual(self.observe(self.a), [])

    def test_secondary_unavailable(self):
        """An unanswered request cannot turn cached readings into reassurance."""
        [(second, text)] = self.observe(self.b)
        self.assertEqual(second, 32)
        self.assertIn("Sand Filter - No reply", text)
        self.assertNotIn("Everything looks good", text)

    def test_shared_outage_retries_queued_report(self):
        """Restore both paths before the retry. A queued report still describes the missed check."""
        [(second, text)] = self.observe(offline_until=49)
        self.assertEqual(second, 62)
        self.assertIn("Sand Filter - No reply", text)
        self.assertNotIn("Everything looks good", text)

    def test_automatic_texts_disabled(self):
        """Re-enabling after the scheduled minute does not manufacture a late report."""
        self.a.texts_off = True
        self.assertEqual(self.observe(), [])
