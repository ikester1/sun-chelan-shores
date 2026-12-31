"""Fault-injection coverage for automatic recovery, pairing and durable notices."""

import copy
import json
from pathlib import Path
import threading
from unittest.mock import patch
from tests.observations import SettledEngine
from core.subscriptions import Subscriptions, read_records
from core.pairing import read_pairing
from core.homeowner_status import STORAGE_PROBLEM, homeowner_message
from core.sms_text import MONITOR_REINITIALIZE_REQUIRED, STORAGE_RESTORED
from core.administration import Control
from tests.delivery_fixture import StandaloneDelivery


class CorruptStorageTests(StandaloneDelivery):
    # Give four fictional households private files and a real service controller.
    def setUp(self):
        super().setUp()
        # Keep startup settings independent of mutations made by the running engine.
        self.c = copy.deepcopy(self.c)
        self.path = self.root / "config.json"
        self.path.write_text(json.dumps(self.c))
        self.e.control = Control(self.e, self.path)
        records = self.e.subscriptions.load()
        records[self.phones[0]].update(administrator=True, periodic_status=True)
        self.e.subscriptions.save(records)
        self.e.subscriptions.save(records)
        self.tick(0)
        self.log.clear()

    # Settings and input acquisition are independent faults, never one supersession slot.
    def test_settings_and_input_faults_keep_independent_notices(self):
        from core.sms_text import UNAVAILABLE

        self.e.pairing.restore_error = "unrecoverable pairing test record"
        self.e.storage_health()
        self.e.alarm("input_communication_failure", True, self.clock.time())
        self.flush()
        texts = self.personal()
        self.assertEqual(texts.count(MONITOR_REINITIALIZE_REQUIRED), 1)
        self.assertEqual(texts.count("MONITOR PROBLEM\n  " + UNAVAILABLE), 1)
        self.assertEqual(
            [number for number, text in self.log if MONITOR_REINITIALIZE_REQUIRED in text],
            [self.phones[0]],
        )

    # A reboot intentionally skips orderly saves and discards RAM.
    def reboot(self):
        self.e = SettledEngine(copy.deepcopy(self.c), clock=self.clock)
        self.e.control = Control(self.e, self.path)

    # Poll current input, then service deadlines and storage recovery off the input path.
    def tick(self, t, inputs=None):
        self.clock.t = t
        self.e.step({"ok": True, "inputs": inputs or self.normal})
        self.e.check_storage()
        self.e.messaging_progress()
        self.flush()

    # Runtime repair preserves the complete known-good list and stays quiet.
    def test_live_corruption_restores_permissions_and_preferences_quietly(self):
        records = self.e.subscriptions.cached_records()
        self.e.subscriptions.path.write_text("torn")
        self.tick(60)
        self.assertEqual(self.e.s["quality"], "good")
        self.assertEqual(self.e.subscriptions.cached_records(), records)
        self.assertEqual(read_records(self.e.subscriptions.path, 100, True), records)
        self.assertIsNone(self.e.subscriptions.recovery_error)
        self.assertEqual(self.personal(), [])

    # A checksummed full backup heals cold startup without warning/restored chatter.
    def test_cold_corruption_uses_backup_and_reboots_stay_quiet(self):
        records = self.e.subscriptions.cached_records()
        self.e.subscriptions.path.write_text("torn")
        self.reboot()
        self.tick(1)
        for t in range(2, 12):
            self.reboot()
            self.tick(t)
        self.assertEqual(self.personal(), [])
        self.assertEqual(self.e.subscriptions.cached_records(), records)
        self.tick(12, dict.fromkeys(self.normal, True))
        self.assertEqual(sum("A septic tank is too full." in m for m in self.personal()), 1)

    # No valid copy means no guesses or defaults; local STATUS states the limitation.
    def test_both_copies_lost_never_seed_package_defaults(self):
        self.e.subscriptions.path.write_text("torn")
        Path(str(self.e.subscriptions.path) + ".bak").write_text("torn")
        self.c["recipients"] = ["+12065550999"]
        self.reboot()
        self.tick(1)
        self.assertEqual(self.e.subscriptions.cached_recipients(), [])
        self.assertEqual(self.e.s["quality"], "good")
        self.assertTrue(self.e.control.settings()["subscription_recovery"])
        self.assertTrue(self.e.subscriptions.recovery_error)
        self.assertEqual(self.log, [])
        self.e.receive_sms(self.phones[0], "STATUS")
        self.tick(2)
        self.assertTrue(
            any(
                text.startswith("MONITOR PROBLEM\n  " + STORAGE_PROBLEM) for text in self.personal()
            )
        )

    # An unchecksummed backup is not sufficient evidence for automatic restoration.
    def test_backup_requires_fingerprint_even_if_marker_is_lost(self):
        backup = Path(str(self.e.subscriptions.path) + ".bak")
        backup.write_text(self.phones[0] + "\tAlice\tstatus=on\tadmin=on\n")
        Path(str(self.e.subscriptions.path) + ".established").unlink()
        self.e.subscriptions.path.write_text("torn")
        self.reboot()
        self.tick(1)
        self.assertIsNotNone(self.e.subscriptions.recovery_error)
        self.assertEqual(self.e.subscriptions.cached_records(), {})

    # Invalid primary contents cannot overwrite a valid backup during automatic repair.
    def test_bad_primary_never_overwrites_good_backup(self):
        backup = Path(str(self.e.subscriptions.path) + ".bak")
        before = backup.read_bytes()
        self.e.subscriptions.path.write_text("torn")
        with self.assertRaises(ValueError):
            self.e.subscriptions.save(self.e.subscriptions.cached_records())
        self.assertEqual(backup.read_bytes(), before)
        self.assertTrue(self.e.subscriptions.recover())
        self.assertEqual(backup.read_bytes(), before)

    # Integrity metadata distinguishes deliberate empty lists from truncation.
    def test_truncated_empty_and_missing_primary_are_faults(self):
        for missing in (False, True):
            with self.subTest(missing=missing):
                self.e.subscriptions.path.write_text("")
                if missing:
                    self.e.subscriptions.path.unlink()
                self.reboot()
                self.assertIsNotNone(self.e.subscriptions.recovery_error)
                self.e.subscriptions.save(self.e.subscriptions.recovery_records, confirmed=True)
        self.e.subscriptions.save({})
        self.reboot()
        self.assertIsNone(self.e.subscriptions.recovery_error)
        self.assertEqual(self.e.subscriptions.cached_recipients(), [])

    # Pairing failure cannot resurrect the number from configuration or replay an old transaction.
    def test_pairing_corruption_stays_independent_and_notice_survives_reboots(self):
        self.e.pairing.path.write_text("{torn")
        Path(str(self.e.pairing.path) + ".bak").write_text("{torn")
        self.c["partner"] = {
            "number": "+12065550999",
            "service": "enabled",
            "name": "Old configuration",
        }
        self.reboot()
        self.tick(1)
        self.assertFalse(self.e.station_link.enabled)
        self.assertIsNotNone(self.e.pairing.restore_error)
        self.assertEqual(self.personal(), [MONITOR_REINITIALIZE_REQUIRED])
        for t in range(2, 12):
            self.reboot()
            self.tick(t)
        self.assertEqual(self.personal(), [MONITOR_REINITIALIZE_REQUIRED])
        reply = self.e.pairing.command(self.phones[0], "PAIR REMOVE", web=True)
        self.assertIn("enter code", reply)
        self.e.pairing.command(
            self.phones[0], "PAIR CONFIRM " + self.e.pairing.op["code"], web=True
        )
        self.flush()
        self.tick(12)
        self.assertEqual(self.personal().count(STORAGE_RESTORED), 1)
        self.assertIsNone(self.e.pairing.restore_error)

    # Both kinds of damage share one incident until all recovery conditions are satisfied.
    def test_two_faults_do_not_send_two_warnings_or_premature_recovery(self):
        self.e.subscriptions.path.write_text("torn")
        self.e.pairing.path.write_text("torn")
        Path(str(self.e.pairing.path) + ".bak").write_text("torn")
        self.reboot()
        self.tick(1)
        self.tick(2)
        self.assertEqual(self.personal(), [MONITOR_REINITIALIZE_REQUIRED])
        self.assertNotIn("Septic readings look normal", homeowner_message(self.e.snapshot()))

    # Runtime checks catch pairing loss without stopping acquisition or repeating messages.
    def test_live_pairing_loss_and_torn_integrity_record(self):
        self.e.pairing.path.unlink()
        self.tick(60)
        self.tick(120)
        self.assertEqual(self.personal(), [])
        self.assertEqual(self.e.s["quality"], "good")
        self.assertEqual(
            read_pairing(self.e.pairing.path)["partner"], self.e.pairing.state["partner"]
        )

    # A legacy file is validated and upgraded once, without changing its chosen preferences.
    def test_legacy_migration_and_checksum_validation(self):
        folder = self.root / "legacy"
        folder.mkdir()
        path = folder / "phones"
        path.write_text(self.phones[0] + "\tAlice\tstatus=on\tadmin=on\n")
        store = Subscriptions(path)
        self.assertTrue(store.cached_records()[self.phones[0]]["administrator"])
        self.assertTrue(path.read_text().startswith("# subscribers-sha256:"))
        path.write_text(path.read_text().replace("Alice", "Alixe"))
        with self.assertRaises(ValueError):
            read_records(path, 100)

    # Failed automatic writes remain degraded, warn once, then close the known incident.
    def test_failed_recovery_warns_once_and_retries_without_losing_candidate(self):
        self.e.subscriptions.path.write_text("torn")
        self.reboot()
        with patch.object(
            self.e.subscriptions.storage,
            "replace_durable",
            side_effect=OSError("storage unavailable"),
        ):
            self.tick(1)
            self.tick(61)
        self.assertIsNotNone(self.e.subscriptions.recovery_error)
        self.assertEqual(self.personal(), ["MONITOR PROBLEM\n  " + STORAGE_PROBLEM])
        self.tick(121)
        self.tick(181)
        self.assertIsNone(self.e.subscriptions.recovery_error)
        self.assertEqual(
            self.personal(), ["MONITOR PROBLEM\n  " + STORAGE_PROBLEM, STORAGE_RESTORED]
        )

    # Saving an unconfirmed repair stage cannot turn damaged pairing into healthy standalone status.
    def test_pairing_repair_latch_survives_a_saved_stage_and_reboot(self):
        self.e.pairing.path.write_text("{torn")
        Path(str(self.e.pairing.path) + ".bak").write_text("{torn")
        self.reboot()
        self.tick(1)
        self.e.pairing.save()
        self.reboot()
        self.tick(2)
        self.assertIsNotNone(self.e.pairing.restore_error)
        self.assertFalse(self.e.station_link.active)
        self.assertNotIn("Septic readings look normal", homeowner_message(self.e.snapshot()))

    # Legacy missing relationship data cannot reuse an endpoint after a known earlier software start.
    def test_missing_legacy_pairing_does_not_reactivate_configuration(self):
        self.e.pairing.path.unlink()
        Path(str(self.e.pairing.path) + ".bak").unlink()
        marker = Path(str(self.e.subscriptions.path) + ".established")
        marker.write_text(marker.read_text().replace("pairing=crc32\n", ""))
        self.c["partner"] = {
            "number": "+12065550999",
            "service": "enabled",
            "name": "Old configuration",
        }
        self.reboot()
        self.tick(1)
        self.assertIsNotNone(self.e.pairing.restore_error)
        self.assertFalse(self.e.station_link.enabled)
        self.assertEqual(self.personal(), [MONITOR_REINITIALIZE_REQUIRED])

    # Existing software history prevents default seeding even if all phone/pairing metadata vanished.
    def test_wiped_phone_metadata_with_known_history_never_seeds_defaults(self):
        for suffix in ("", ".bak", ".established", ".pairing.json"):
            Path(str(self.e.subscriptions.path) + suffix).unlink(missing_ok=True)
        self.c["recipients"] = ["+12065550999"]
        self.reboot()
        self.tick(1)
        self.assertEqual(self.e.subscriptions.cached_recipients(), [])
        self.assertIsNotNone(self.e.subscriptions.recovery_error)
        self.assertFalse(self.e.subscriptions.path.exists())
        self.assertEqual(self.log, [])

    # A blocked settings read on diagnostics cannot hold up high-water detection or household sends.
    def test_blocked_validation_does_not_block_urgent_delivery(self):
        entered = threading.Event()
        release = threading.Event()

        def blocked():
            entered.set()
            release.wait(5)
            return self.e.subscriptions.cached_records()

        self.e.next_storage_check = 0
        with patch.object(self.e.subscriptions, "load", side_effect=blocked):
            worker = threading.Thread(target=self.e.check_storage)
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                self.tick_without_diagnostics()
                self.assertTrue(worker.is_alive())
                self.assertEqual(sum("A septic tank is too full." in m for m in self.personal()), 1)
            finally:
                release.set()
                worker.join(2)
        self.assertFalse(worker.is_alive())

    # Drive polling and the existing sender while diagnostic validation is deliberately held.
    def tick_without_diagnostics(self):
        self.e.step({"ok": True, "inputs": dict.fromkeys(self.normal, True)})
        self.e.messaging_progress()
        self.flush()
