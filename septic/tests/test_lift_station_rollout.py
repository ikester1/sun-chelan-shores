"""First-install and late-pairing coverage through real engine and SMS queues."""

from pathlib import Path
import tempfile
import unittest
from tests.status_expectations import LOCAL_HEALTHY

from core.sms_text import HIGH_FELL, RECOVERED, RESTORED, ALARM_TEXT, UNAVAILABLE
from tests.station_fixture import A, B, OTHER, OWNER

from tests.lift_fixture import HIGH_WATER, LiftStationHarness


class LiftStationRolloutTests(unittest.TestCase):
    # All sends and files belong to this test, even when a peer is configured.
    def make_harness(self, **kwargs):
        folder = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(folder.cleanup)
        return LiftStationHarness(Path(folder.name), **kwargs)

    # Healthy STATUS and STATUS DETAILS stand on local evidence and never reference a future peer.
    def test_unpaired_commands_use_local_observations_and_subscriber_authority(self):
        h = self.make_harness()
        h.tick(0)
        h.enroll()
        h.tick(1)
        h.tick(2)  # Finish any scheduled and new-subscriber messages first.
        h.delivered.clear()
        h.text(OWNER, "STATUS")
        self.assertFalse(h.delivered)
        h.tick(3)
        self.assertEqual(len(h.delivered), 1)
        number, report, _ = h.delivered[0]
        self.assertEqual(number, OWNER)
        self.assertIn(LOCAL_HEALTHY, report)
        self.assertNotIn("Sand Filter", report)
        self.assertNotIn("No action needed.", report)
        diagnostics = h.text(OWNER, "STATUS DETAILS")
        self.assertNotIn("Sand Filter", diagnostics)
        self.assertNotIn("Link Between Monitors", diagnostics)
        self.assertNotIn("PING", h.text(OWNER, "HELP"))
        self.assertIn("UNSUBSCRIBE", h.text(OWNER, "HELP"))
        self.assertIn("Morgan", h.text(OWNER, "LIST"))
        self.assertIn("unsubscribed", h.text(OTHER, "UNSUBSCRIBE").lower())
        self.assertNotIn(OTHER, h.lift.subscriptions.cached_records())
        self.assertFalse(h.wire)

    # The unpaired station sends local warnings and the qualified all-clear to both subscribers.
    def test_unpaired_water_warning_and_recovery_complete_locally(self):
        h = self.make_harness()
        h.tick(0)
        h.enroll()
        h.tick(1)
        h.delivered.clear()
        h.tick(2, HIGH_WATER)
        h.tick(3, HIGH_WATER)
        for second in range(4, 365):
            h.tick(second)
        self.assertNotIn(RECOVERED, [text.partition("\n")[2] for _, text, _ in h.delivered])
        h.tick(365)
        for number in (OWNER, OTHER):
            messages = [text.partition("\n")[2] for dest, text, _ in h.delivered if dest == number]
            self.assertEqual(
                sum(
                    text.startswith(
                        "STOP WATER USE\n  " + ALARM_TEXT["high_water"][1].splitlines()[0]
                    )
                    for text in messages
                ),
                1,
            )
            self.assertEqual(messages.count("LIMIT WATER USE\n  " + HIGH_FELL), 0)
            self.assertEqual(messages.count(RECOVERED), 1)
        self.assertFalse(h.wire)

    # Failure to reach a previously configured peer preserves local authority and urgent warnings.
    def test_configured_peer_absent_keeps_local_alarm_and_withholds_full_reassurance(self):
        h = self.make_harness(configured_peer=True)
        h.tick(0)
        h.enroll()
        h.text(OWNER, "STATUS")
        for second in range(1, 91):
            h.tick(second)
        messages = [text for number, text, _ in h.delivered if number == OWNER]
        self.assertTrue(any("No reply to this STATUS request." in text for text in messages))
        self.assertTrue(h.lift.station_link.outage_notified)
        self.assertIn("Morgan", h.text(OWNER, "LIST"))
        h.delivered.clear()
        h.tick(91, HIGH_WATER)
        h.tick(92, HIGH_WATER)
        for second in range(93, 488):
            h.tick(second)
        messages = [text.partition("\n")[2] for number, text, _ in h.delivered if number == OWNER]
        self.assertTrue(
            any(
                text.startswith("STOP WATER USE\n  " + ALARM_TEXT["high_water"][1].splitlines()[0])
                for text in messages
            )
        )
        self.assertTrue(
            any(
                "Please keep limiting water use." in text
                and "no current readings from Sand Filter" in text
                and "text STATUS directly to Sand Filter at (206) 555-0181." in text
                and "will text you" not in text
                for text in messages
            )
        )
        self.assertNotIn(RECOVERED, messages)
        self.assertNotIn("high_water", h.lift.s["alarms"])
        self.assertTrue(any(source == A and dest == B for source, dest, _ in h.wire))

    # Missing local data cannot clear an alarm, even across a reboot with no peer.
    def test_unpaired_restart_and_reading_gap_keep_high_water_unresolved(self):
        h = self.make_harness()
        h.tick(0)
        h.enroll()
        h.tick(1)
        h.tick(2, HIGH_WATER)
        h.tick(3, HIGH_WATER)
        h.delivered.clear()
        h.restart()
        missing = {"ok": False, "error": "No sample"}
        for second in range(4, 35):
            h.tick(second, missing)
        messages = [text.partition("\n")[2] for dest, text, _ in h.delivered if dest == OWNER]
        self.assertIn("MONITOR PROBLEM\n  " + UNAVAILABLE, messages)
        self.assertNotIn(RECOVERED, messages)
        self.assertIn("high_water", h.lift.s["alarms"])

        for second in range(35, 396):
            h.tick(second)
        messages = [text.partition("\n")[2] for dest, text, _ in h.delivered if dest == OWNER]
        self.assertIn(RESTORED, messages)
        self.assertNotIn(RECOVERED, messages)
        h.tick(396)
        messages = [text.partition("\n")[2] for dest, text, _ in h.delivered if dest == OWNER]
        self.assertEqual(messages.count(RECOVERED), 1)
        self.assertFalse(h.wire)

    # A cold restart with locally recoverable storage restores all subscriber attributes.
    def test_unpaired_restart_recovers_local_list_without_peer_traffic(self):
        h = self.make_harness()
        h.tick(0)
        h.enroll()
        h.tick(1)
        h.tick(2)
        expected = h.lift.subscriptions.cached_records()
        h.restart()
        h.tick(3)
        self.assertEqual(h.lift.subscriptions.cached_records(), expected)
        # The retained backup is the previous valid revision of the whole list.
        h.text(OTHER, "SUBSCRIBE Riley")
        self.assertNotEqual(h.lift.subscriptions.cached_records(), expected)
        h.lift.subscriptions.path.write_text("corrupt subscriber contents\n")
        h.delivered.clear()
        h.restart()
        h.tick(4)
        self.assertEqual(h.lift.subscriptions.cached_records(), expected)
        self.assertFalse(h.lift.subscriptions.recovery_error)
        self.assertFalse(h.lift.station_link.enabled)
        self.assertFalse(h.wire)
        self.assertFalse(h.delivered)
