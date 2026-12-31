"""Two-way tests use real queues and shared policy, with private state and fake time."""

import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from core.administration import Control
from core.configuration import load
from core.monitoring_engine import Engine
from core.subscriptions import Subscriptions
from tests.observations import sample

A, B, C = "+12065550101", "+12065550102", "+12065550103"


class CommunicationTestTests(unittest.TestCase):
    # Allocate only isolated files and a transport that sends no actual messages.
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
        self.config.update(
            volatile_directory=str(folder),
            subscriptions_file=str(folder / "phones.txt"),
            counter_snapshot_directory=str(folder / "counters"),
            recipients=[],
            sms_retry_seconds=[],
            sms_segment_messages=False,
        )
        self.path = folder / "config.json"
        self.path.write_text(json.dumps(self.config))
        self.engine = Engine(self.config)
        for number, name in ((A, "Alice"), (B, "Bob"), (C, "Chris")):
            self.engine.subscriptions.command(number, "SUBSCRIBE " + name)
        self.engine.subscriptions.set_administrator(A, True)
        self.engine.subscriptions.take_admin_notices()
        self.control = Control(self.engine, self.path)

    # Get current text for just one destination, independent of queue segmentation.
    def texts(self, number):
        return [record["message"] for record in self.engine.outbox if record["recipient"] == number]

    # Administrator gets no queued notice, then send outcome, and final reply result.
    def test_admin_alias_roundtrip_and_destination_acknowledgment(self):
        self.assertEqual(self.engine.receive_sms(A, "TEST bob"), "")
        self.assertFalse(self.texts(A))
        self.engine.send_pending_sms()
        self.assertIn(
            "Test message sent to Bob (206) 555-0102. Waiting up to 5 minutes", self.texts(A)[0]
        )
        self.assertIn("Could you reply TEST within 5 minutes", self.texts(B)[0])
        self.assertEqual(
            self.engine.receive_sms(B, "TEST"),
            "TEST reply received. Two-way message test complete.",
        )
        self.engine.send_pending_sms()
        self.assertIn("reply received from Bob", self.texts(A)[-1])
        self.assertEqual(self.engine.communication_tests.snapshot()[0]["state"], "complete")
        self.assertEqual(
            self.texts(B)[-1].partition("\n")[2],
            "TEST reply received. Two-way message test complete.",
        )

    # Both paths share state and require an existing subscription.
    def test_browser_and_sms_share_subscriber_state(self):
        unknown = "+12065550199"
        with self.assertRaises(ValueError):
            self.control.handle("sms_test", {"recipient": unknown}, self.control.csrf)
        result = self.control.handle("sms_test", {"recipient": B}, self.control.csrf)
        self.assertEqual(result["state"], "queued")
        self.engine.send_pending_sms()
        self.engine.receive_sms(B, "test")
        state = self.control.handle("state")
        self.assertEqual(state["communication_tests"][0]["state"], "complete")
        self.assertNotIn(unknown, self.engine.subscriptions.recipients())

    # Reply timer begins only at successful submission, not time spent queued.
    def test_queue_delay_then_timeout_uses_monotonic_submission_time(self):
        with patch("time.monotonic", return_value=100):
            self.engine.communication_tests.start("Bob", A)
        with patch("time.monotonic", return_value=1100):
            self.engine.send_pending_sms()
        with patch("time.monotonic", return_value=1399):
            self.engine.communication_tests.poll()
        self.assertEqual(self.engine.communication_tests.snapshot()[0]["state"], "waiting")
        with patch("time.monotonic", return_value=1400):
            self.engine.communication_tests.poll()
        self.assertEqual(self.engine.communication_tests.snapshot()[0]["state"], "timed_out")
        self.assertIn("No TEST reply received from Bob", self.texts(A)[-1])

    # Failed submission reports failure and never announces waiting for a reply.
    def test_transport_failure_and_queue_rejection(self):
        self.engine.communication_tests.start("Bob", A)
        with patch.object(self.engine.transport, "send", side_effect=OSError("modem failed")):
            self.engine.messages.send_one(self.engine.transport.send, self.engine.lock)
        self.engine.communication_tests.poll()
        self.assertEqual(self.engine.communication_tests.snapshot()[0]["state"], "failed")
        self.assertIn("Could not send", self.texts(A)[0])
        self.assertNotIn("Waiting up", self.texts(A)[0])
        with patch.object(
            self.engine.messages,
            "submit",
            side_effect=lambda record, priority: record.update(status="QUEUE_FULL"),
        ):
            self.engine.communication_tests.start("Chris", A)
        self.engine.communication_tests.poll()
        self.assertEqual(self.engine.communication_tests.snapshot()[0]["state"], "failed")

    # A retry does not fail the test or start the response deadline prematurely.
    def test_retry_waits_for_final_outcome(self):
        self.engine.messages.retry_seconds = (10,)
        with patch("time.monotonic", return_value=100):
            self.engine.communication_tests.start("Bob", A)
            self.engine.messages.send_one(
                lambda *_: (_ for _ in ()).throw(OSError("retry")), self.engine.lock
            )
            self.engine.communication_tests.poll()
        self.assertEqual(self.engine.communication_tests.snapshot()[0]["state"], "queued")
        self.assertFalse(self.texts(A))
        with patch("time.monotonic", return_value=110):
            self.engine.send_pending_sms()
        self.assertEqual(self.engine.communication_tests.snapshot()[0]["state"], "waiting")

    # Wrong, unsolicited, stale and duplicate replies cannot complete another test.
    def test_wrong_or_late_reply_and_duplicate_request(self):
        self.assertIn("No communication test", self.engine.receive_sms(B, "TEST"))
        self.engine.communication_tests.start("Bob", A)
        with self.assertRaisesRegex(ValueError, "already active"):
            self.engine.communication_tests.start(B, A)
        self.assertIn("No communication test", self.engine.receive_sms(B, "TEST"))
        self.engine.send_pending_sms()
        self.assertIn("No communication test", self.engine.receive_sms(C, "TEST"))
        current = self.engine.communication_tests.tests[0]
        with patch("time.monotonic", return_value=current["_deadline"] + 1):
            self.assertIn("No communication test", self.engine.receive_sms(B, "TEST"))
        self.assertEqual(current["state"], "timed_out")

    # Only administrators can initiate by SMS, and SMS destinations must exist.
    def test_permissions_and_unknown_alias(self):
        self.assertIn("permission", self.engine.receive_sms(B, "TEST Alice"))
        self.assertIn("not subscribed", self.engine.receive_sms(A, "TEST 2065550199"))
        self.assertIn("No subscribed", self.engine.receive_sms(A, "TEST Unknown"))
        self.assertIn("TEST Morgan", self.engine.receive_sms(A, "SERVICE"))
        self.assertNotIn("TEST 'name'", self.engine.receive_sms(B, "HELP"))

    # Replies for a self-test produce one final acknowledgment, not two duplicates.
    def test_self_test_acknowledges_once(self):
        self.engine.receive_sms(A, "TEST Alice")
        self.engine.send_pending_sms()
        self.engine.receive_sms(A, "TEST")
        self.engine.send_pending_sms()
        self.assertEqual(sum("Two-way message test complete" in text for text in self.texts(A)), 1)

    # Bounded test slots do not grow indefinitely or displace active destinations.
    def test_bounded_state(self):
        manager = self.engine.communication_tests
        manager.capacity = 1
        manager.start("Bob", A)
        with self.assertRaisesRegex(ValueError, "slots"):
            manager.start("Chris", A)
        self.engine.send_pending_sms()
        self.engine.receive_sms(B, "TEST")
        manager.start("Chris", A)
        self.assertEqual(len(manager.snapshot()), 1)
        self.assertEqual(manager.snapshot()[0]["recipient"], C)

    # Test traffic never outranks high water, and does not alter monitored history/meters.
    def test_high_water_priority_and_state_isolation(self):
        self.engine.step(sample(), 1000, 0)
        before = copy.deepcopy(self.engine.s)
        self.engine.communication_tests.start("Bob", A)
        self.assertEqual(self.engine.s, before)
        self.engine.step(sample(high_water=True), 1001, 1)
        self.engine.step(sample(high_water=True), 1001, 1)
        sent = []
        self.engine.messages.send_one(
            lambda number, body, *_: sent.append(body) or "TEST_ONLY", self.engine.lock
        )
        self.assertIn("A septic tank is too full.", sent[0])
        self.assertIn("high_water", self.engine.s["alarms"])

    # A genuine immediate phone reply is retained while the send utility is still returning.
    def test_reply_during_transport_call_is_not_lost(self):
        self.engine.communication_tests.start("Bob", A)

        # Simulate the receive worker beating the native send utility's exit.
        def send(number, body, timestamp):
            self.assertEqual(self.engine.receive_sms(B, "TEST"), "")
            return "TEST_ONLY"

        self.engine.messages.send_one(send, self.engine.lock)
        self.engine.communication_tests.poll()
        self.assertEqual(self.engine.communication_tests.snapshot()[0]["state"], "complete")
        self.assertIn("Test message sent to Bob", self.texts(A)[0])
        self.assertIn("Two-way message test complete", self.texts(A)[1])
        self.assertEqual(
            self.texts(B)[-1].partition("\n")[2],
            "TEST reply received. Two-way message test complete.",
        )

    # Force the sender to try completing between the receiver's poll and its reply lookup.
    def test_reply_during_submission_commit(self):
        from concurrent.futures import ThreadPoolExecutor

        checks = self.engine.communication_tests
        checks.start("Bob", A)
        entered, release, attempted = threading.Event(), threading.Event(), threading.Event()
        poll = checks.poll

        # Probe the same lock the sender needs before publishing SUBMITTED.
        def send(*args):
            entered.set()
            if not release.wait(3):
                raise TimeoutError
            if not self.engine.lock.acquire(blocking=False):
                attempted.set()
            else:
                self.engine.lock.release()
            return "TEST_ONLY"

        # If unprotected, wait for submission to finish before continuing the lookup.
        def race():
            poll()
            release.set()
            self.assertTrue(attempted.wait(3))

        with ThreadPoolExecutor(1) as pool:
            sender = pool.submit(self.engine.messages.send_one, send, self.engine.lock)
            sender.add_done_callback(lambda _: attempted.set())
            self.assertTrue(entered.wait(3))
            with patch.object(checks, "poll", race):
                self.assertIsNone(checks.reply(B))
            self.assertTrue(sender.result(timeout=3))
        checks.poll()
        self.assertEqual(checks.snapshot()[0]["state"], "complete")

    # The input engine can detect high water while a test send is blocked in transport.
    def test_slow_transport_does_not_hold_observation_lock(self):
        self.engine.communication_tests.start("Bob", A)
        entered, release = threading.Event(), threading.Event()

        # Hold only the modem submission, not the monitoring lock.
        def slow_send(*args):
            entered.set()
            release.wait(2)
            return "TEST_ONLY"

        sender = threading.Thread(
            target=self.engine.messages.send_one, args=(slow_send, self.engine.lock)
        )
        sender.start()
        try:
            self.assertTrue(entered.wait(1))
            self.engine.step(sample(high_water=True), 1000, 0)
            self.engine.step(sample(high_water=True), 1000, 0)
            self.assertIn("high_water", self.engine.s["alarms"])
            self.assertTrue(
                any("A septic tank is too full." in r["message"] for r in self.engine.outbox)
            )
        finally:
            release.set()
            sender.join(2)
        self.assertFalse(sender.is_alive())


class SubscriberAliasTests(unittest.TestCase):
    # Keep legacy and new-label fixtures separate from the real phone list.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "phones.txt"
        self.store = Subscriptions(self.path)

    # Require one unique word, reject numeric ambiguity, and retain repeated SUBSCRIBE.
    def test_one_word_unique_and_case_insensitive(self):
        self.assertIn("subscribed", self.store.command(A, "SUBSCRIBE Pat"))
        self.assertIn("already", self.store.command(A, "SUBSCRIBE PAT"))
        before = self.path.read_bytes()
        for name in ("pat", "PAT"):
            self.assertIn("Someone else uses that name", self.store.command(B, "SUBSCRIBE " + name))
        for name in ("one two three four five", "2065550101"):
            self.assertNotIn("subscribed", self.store.command(B, "SUBSCRIBE " + name))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.store.resolve("pat"), A)
        self.assertEqual(self.store.resolve("(206) 555-0101"), A)
        self.assertIn("name is now Bob", self.store.command(A, "SUBSCRIBE Bob"))
        with self.assertRaises(ValueError):
            self.store.resolve("Pat")

    # Keep old subscriptions/roles intact while requiring explicit name corrections.
    def test_legacy_conflicts_are_preserved_and_not_guessed(self):
        self.path.write_text(
            A
            + "\tPat\tstatus=off\tadmin=on\n"
            + B
            + "\tPAT\tstatus=on\n"
            + C
            + "\tChris Smith\tstatus=off\n"
        )
        Path(str(self.path) + ".established").unlink()
        self.store = Subscriptions(self.path)
        self.assertTrue(self.path.read_text().startswith("# subscribers-sha256:"))
        self.assertEqual(len(self.store.name_issues()), 2)
        with self.assertRaisesRegex(ValueError, "More than one subscriber"):
            self.store.resolve("Pat")
        self.assertTrue(self.store.load()[A]["administrator"])
        self.assertEqual(self.store.resolve(A), A)
        self.store.command(B, "SUBSCRIBE Bob")
        self.store.command(C, "SUBSCRIBE Chris")
        self.assertEqual(self.store.resolve("pat"), A)
        self.assertEqual(self.store.name_issues(), {})

    # Role changes and web subscription changes resolve the same alias to its number.
    def test_administrator_alias_confirmation_is_bound_to_number(self):
        self.store.command(A, "SUBSCRIBE Alice")
        self.store.command(B, "SUBSCRIBE Bob")
        self.store.set_administrator(A, True)
        reply = self.store.command(A, "ADMIN GRANT bob")
        self.assertIn("Bob (206) 555-0102", reply)
        code = reply.split("ADMIN CONFIRM ")[1].split()[0]
        self.store.command(B, "SUBSCRIBE Robert")
        self.assertIn("granted", self.store.command(A, "ADMIN CONFIRM " + code))
        self.assertTrue(self.store.load()[B]["administrator"])
        self.store.set_administrator("Robert", False)
        self.assertFalse(self.store.load()[B]["administrator"])
