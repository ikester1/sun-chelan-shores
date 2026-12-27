"""Cold-start recovery with independent storage and the real authenticated wire exchange."""

import json
from pathlib import Path
import tempfile
import unittest

from core import configuration
from core.durable_records import paths, read_pair, write_pair
from core.administration import Control
from core.monitoring_engine import Engine
from tests.station_fixture import EnrollmentPair


# Introduce the distinct loss modes without relying on live installation data.
def damage(path, kind):
    if kind == "missing":
        path.unlink(missing_ok=True)
    elif kind == "empty":
        path.write_text("")
    elif kind == "truncated":
        path.write_text('{"_generation":')
    elif kind == "invalid":
        path.write_text("[]")
    else:
        value = json.loads(path.read_text())
        value["crc32"] = "00000000" if value.get("crc32") != "00000000" else "11111111"
        path.write_text(json.dumps(value))


class LocalRecoveryTests(unittest.TestCase):
    # Separate processes must merge against the committed configuration, not an earlier copy.
    def test_configuration_transaction_across_processes(self):
        import subprocess, sys

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = configuration.load("targets/simulator/config.json")
            configuration.write(path, config)
            with configuration.transaction(path):
                code = """from core import configuration
import sys
path=sys.argv[1]
print('ready',flush=True)
configuration.save(path, configuration.load(path), {'site_name':'Updated site'})
"""
                child = subprocess.Popen(
                    [sys.executable, "-B", "-c", code, str(path)], stdout=subprocess.PIPE, text=True
                )
                try:
                    self.assertEqual(child.stdout.readline().strip(), "ready")
                    configuration.save(path, config, {"station_number": "+12065550170"})
                finally:
                    child.stdout.close()
            try:
                self.assertEqual(child.wait(timeout=5), 0)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
            saved = configuration.load(path)
            self.assertEqual(saved["station_number"], "+12065550170")
            self.assertEqual(saved["site_name"], "Updated site")

    # All failure forms leave the other validated local copy authoritative and repair it.
    def test_independent_copies(self):
        for kind in ("missing", "empty", "truncated", "invalid", "checksum"):
            for index in (0, 1):
                with (
                    self.subTest(kind=kind, index=index),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    path = Path(directory) / "record.json"
                    write_pair(path, {"name": "Installation"})
                    damage(paths(path)[index], kind)
                    self.assertEqual(read_pair(path, repair=True)[1], {"name": "Installation"})
                    self.assertEqual(paths(path)[0].read_bytes(), paths(path)[1].read_bytes())

    # Exercise the actual configuration and anchor validators for every single-file failure.
    def test_local_configuration_and_anchor_repair(self):
        for kind in ("missing", "empty", "truncated", "invalid", "checksum"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "config.json"
                config = configuration.load("targets/simulator/config.json")
                config.update(site_name="Local identity", commissioning_enabled=True)
                configuration.write(path, config)
                damage(path, kind)
                self.assertEqual(configuration.load(path)["site_name"], "Local identity")
                self.assertEqual(path.read_bytes(), paths(path)[1].read_bytes())
                anchor = configuration.anchor_path(path)
                damage(anchor, kind)
                self.assertTrue(configuration.load(path)["commissioning_enabled"])
                self.assertEqual(anchor.read_bytes(), paths(anchor)[1].read_bytes())

    # Check all supported failure shapes for counts and both alternating counter snapshots.
    def test_counters_and_start_count(self):
        from core.counter_snapshots import CounterSnapshots, empty_totals
        from core.software_starts import record_start
        from core import linux_storage

        now = 1800000000
        for kind in ("missing", "empty", "truncated", "invalid", "checksum"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory)
                config = {"counter_snapshot_directory": directory, "volatile_directory": directory}
                self.assertEqual(record_start(config), (0, None))
                self.assertEqual(record_start(config), (1, None))
                starts = folder / "software-starts.json"
                damage(starts, kind)
                self.assertEqual(record_start(config), (2, None))
                if kind == "invalid":
                    for slot in paths(starts):
                        damage(slot, kind)
                    self.assertIsNone(record_start(config)[0])
                    self.assertEqual(starts.read_text(), "[]")
                counters = CounterSnapshots(folder, linux_storage, interval=1, retry=1, now=now)
                totals = empty_totals()
                totals["pump1"]["starts"] = 4
                counters.checkpoint(totals, now + 1, 1)
                counters.checkpoint(totals, now + 2, 2)
                damage(counters.paths[counters.active], kind)
                survivor = CounterSnapshots(folder, linux_storage, now=now + 3)
                self.assertEqual(survivor.totals["pump1"]["starts"], 4)
                for slot in counters.paths:
                    if slot.exists() or kind != "checksum":
                        damage(slot, kind)
                lost = CounterSnapshots(folder, linux_storage, now=now + 4)
                self.assertEqual(lost.totals_incomplete, kind != "missing")
                self.assertEqual(lost.totals_started_at, now + 4)
                self.assertEqual(lost.totals, empty_totals())

    # Threshold errors return release values without invalidating known identity.
    def test_threshold_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = configuration.load("targets/simulator/config.json")
            config.update(site_name="Test station", long_run_seconds=-1)
            configuration.write(path, config)
            actual = configuration.load(path)
            self.assertEqual(actual["site_name"], "Test station")
            self.assertEqual(
                actual["long_run_seconds"], configuration.LONG_RUN_DEFAULTS[actual["panel_profile"]]
            )

    # Losing both full copies never assumes a reported pump position or enables an uncommissioned unit.
    def test_configuration_anchor(self):
        for kind in ("missing", "empty", "truncated", "invalid", "checksum"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "config.json"
                config = configuration.load("targets/simulator/config.json")
                config.update(commissioning_enabled=True, system_name="Test station")
                configuration.write(path, config)
                for slot in paths(path):
                    damage(slot, kind)
                actual = configuration.load(path)
                self.assertEqual(actual["station_role"], config["station_role"])
                self.assertTrue(actual["commissioning_enabled"])
                self.assertEqual(
                    actual["panel"]["pump_modes"], {"pump1": "unknown", "pump2": "unknown"}
                )
                for slot in paths(configuration.anchor_path(path)):
                    damage(slot, kind)
                actual = configuration.load(path)
                self.assertFalse(actual["commissioning_enabled"])
                self.assertIn("commissioning", actual["recovery_flags"])


class PeerRecoveryTests(EnrollmentPair):
    # Complete the normal enrollment then let both monitors retain their peer mirrors.
    def mirror_pair(self):
        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        for engine in self.engines:
            engine.messaging_progress()
        self.flush()
        for engine in self.engines:
            recovery = engine.monitor_setup.identity_recovery
            self.assertIsNotNone(recovery.mirror(recovery.context()))
        self.expected = [configuration.identity(engine.c) for engine in self.engines]

    # Recreate an engine without access to its old RAM state.
    def cold(self, index, pairing=False, keys=False):
        engine = self.engines[index]
        path = engine.control.config_path
        for slot in paths(path):
            damage(slot, "truncated")
        if pairing:
            for slot in paths(engine.pairing.path):
                damage(slot, "checksum")
        if keys:
            for slot in engine.monitor_setup.key_paths:
                damage(slot, "empty")
        actual = Engine(configuration.load(path))
        actual.control = Control(actual, path)
        self.engines[index] = actual
        self.a, self.b = self.engines
        return actual

    # Only the current signed peer may repair local identity and finalized pairing.
    def test_peer_repairs_both_records(self):
        self.mirror_pair()
        actual = self.cold(0, pairing=True)
        self.assertIn("identity", actual.c["recovery_flags"])
        self.assertFalse(actual.station_link.active)
        for engine in self.engines:
            engine.messaging_progress()
        self.flush()
        self.assertEqual(actual.c["system_name"], self.expected[0]["system_name"])
        self.assertTrue(actual.station_link.active)
        self.assertEqual(actual.c["recovery_flags"], ["pump_switches"])
        self.assertEqual(
            configuration.load(actual.control.config_path)["panel"]["pump_modes"],
            {"pump1": "unknown", "pump2": "unknown"},
        )

    # One key, mirror and pairing copy may each fail independently at cold startup.
    def test_local_pair_key_mirror_repair(self):
        self.mirror_pair()
        base = self.a
        for kind in ("missing", "empty", "truncated", "invalid", "checksum"):
            with self.subTest(kind=kind):
                damage(base.pairing.path, kind)
                damage(base.monitor_setup.key_paths[0], kind)
                damage(base.monitor_setup.identity_recovery.path, kind)
                path = base.control.config_path
                base = Engine(configuration.load(path))
                base.control = Control(base, path)
                self.assertTrue(base.station_link.active)
                recovery = base.monitor_setup.identity_recovery
                self.assertIsNotNone(recovery.mirror(recovery.context()))
                self.assertIsNone(base.pairing.restore_error)
                self.assertEqual(
                    base.monitor_setup.key_paths[0].read_bytes(),
                    base.monitor_setup.key_paths[1].read_bytes(),
                )

    # Losing one lifecycle slot does not revive a retired monitor or require repeating readiness.
    def test_lifecycle_and_readiness(self):
        from core.monitor_setup import checked_record

        self.mirror_pair()
        engine = self.a
        setup = engine.monitor_setup
        write_pair(setup.readiness_path, {"number": self.b.c["station_number"]})
        path = engine.control.config_path
        for kind in ("missing", "empty", "truncated", "invalid", "checksum"):
            with self.subTest(readiness=kind):
                damage(setup.readiness_path, kind)
                engine = Engine(configuration.load(path))
                engine.control = Control(engine, path)
                setup = engine.monitor_setup
                self.assertEqual(setup.ready_number, self.b.c["station_number"])
                self.assertTrue(engine.station_link.active)
        setup.remove("local")
        self.assertTrue(setup.out_of_service)
        for kind in ("missing", "empty", "truncated", "invalid", "checksum"):
            with self.subTest(retirement=kind):
                damage(setup.retirement_path, kind)
                engine = Engine(configuration.load(path))
                engine.control = Control(engine, path)
                setup = engine.monitor_setup
                self.assertTrue(setup.out_of_service)
                self.assertEqual(checked_record(setup.retirement_path)["phase"], "quiet")

    # A healthy peer can also replace the locally lost mirror, without trusting a guessed name.
    def test_missing_local_mirror_and_pair(self):
        self.mirror_pair()
        for slot in paths(self.a.monitor_setup.identity_recovery.path):
            damage(slot, "empty")
        actual = self.cold(0, pairing=True)
        for engine in self.engines:
            engine.messaging_progress()
        self.flush()
        self.assertTrue(actual.station_link.active)
        self.assertEqual(actual.station_link.name, self.expected[1]["system_name"])
        self.assertEqual(actual.c["recovery_flags"], ["pump_switches"])

    # The two recovering monitors answer from their independently stored mirrors.
    def test_both_cold_with_pairing_loss(self):
        self.mirror_pair()
        self.cold(0, pairing=True)
        self.cold(1, pairing=True)
        for engine in self.engines:
            engine.messaging_progress()
        self.flush()
        for index, engine in enumerate(self.engines):
            self.assertEqual(engine.c["system_name"], self.expected[index]["system_name"])
            self.assertTrue(engine.station_link.active)
            self.assertEqual(engine.c["recovery_flags"], ["pump_switches"])

    # Prior commissioning proof permits local monitoring without a remote response; identity stays degraded.
    def test_peer_unavailable_with_surviving_key(self):
        self.mirror_pair()
        actual = self.cold(0, pairing=True)
        actual.messaging_progress()
        self.flush(drop_ack=True)
        self.mono.return_value += 61
        actual.messaging_progress()
        self.assertIsNotNone(actual.monitor_setup.identity_recovery.context())
        self.assertFalse(actual.station_link.active)
        self.assertIn("identity", actual.c["recovery_flags"])
        self.assertIsNotNone(actual.snapshot()["storage_recovery"])
        recovery = actual.monitor_setup.identity_recovery
        tx = recovery.request
        self.mono.return_value += 61
        actual.messaging_progress()
        self.assertEqual(recovery.request, tx)
        self.assertGreaterEqual(recovery.next_try - self.mono.return_value, 7200)

    # Unavailable peer means no guessed identity; loss of both keys cannot be repaired by unsigned traffic.
    def test_peer_unavailable_and_keys_lost(self):
        self.mirror_pair()
        actual = self.cold(0, pairing=True, keys=True)
        actual.messaging_progress()
        self.flush()
        self.mono.return_value += 61
        actual.messaging_progress()
        self.assertFalse(actual.station_link.active)
        self.assertIn("identity", actual.c["recovery_flags"])
        self.assertIsNone(actual.monitor_setup.identity_recovery.context())
        self.assertIsNotNone(actual.snapshot()["storage_recovery"])
