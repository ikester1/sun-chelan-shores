"""Shared service behavior, not an emulation of carrier delivery guarantees."""

from core.configuration import load as load_template
import ast
from pathlib import Path
import tempfile
import threading
import unittest
from core.target_selection import target_for
from core.sms_queues import Incoming, Outgoing
from core.monitoring_engine import Engine
from targets.simulator.adapter import engine_phone_snapshot
from tests.observations import sample


# Run record.
def record(number):
    return {"recipient": number, "message": "test", "time": 1000}


class MessagingTests(unittest.TestCase):
    # Check shared code does not import simulator implementations.
    def test_shared_code_does_not_import_simulator_implementations(self):
        for path in Path("core").glob("*.py"):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                modules = (
                    [node.module or ""]
                    if isinstance(node, ast.ImportFrom)
                    else [name.name for name in node.names]
                    if isinstance(node, ast.Import)
                    else []
                )
                self.assertFalse(
                    any(name.startswith("targets.simulator") for name in modules), str(path)
                )

    # Check capacity reserves high water and prefers it to routine.
    def test_capacity_reserves_high_water_and_prefers_it_to_routine(self):
        outgoing = Outgoing(4, 1)
        routine = [record(n) for n in range(4)]
        for item in routine:
            outgoing.submit(item, 30)
        self.assertEqual(routine[-1]["status"], "QUEUE_FULL")
        high = record("high")
        outgoing.submit(high, 0)
        alarm = record("other warning")
        outgoing.submit(alarm, 10)
        self.assertEqual(routine[0]["status"], "QUEUE_FULL")
        self.assertLessEqual(len(outgoing.pending), 4)
        sent = []
        while outgoing.send_one(lambda n, *_: sent.append(n) or "TEST_ONLY", threading.Lock()):
            pass
        self.assertEqual(sent, ["high", "other warning", 1, 2])
        self.assertEqual(outgoing.rejected, 2)

    # Check full critical queue reports rejection.
    def test_full_critical_queue_reports_rejection(self):
        outgoing = Outgoing(3, 1)
        items = [record(n) for n in range(4)]
        for item in items:
            outgoing.submit(item, 0)
        self.assertEqual(items[-1]["status"], "QUEUE_FULL")
        self.assertEqual(len(outgoing.pending), 3)

    # Check failure is explicit and does not stop other recipients.
    def test_failure_is_explicit_and_does_not_stop_other_recipients(self):
        outgoing = Outgoing(4, 1)
        a, b = record("a"), record("b")
        outgoing.submit(a, 10)
        outgoing.submit(b, 10)

        # Run send.
        def send(n, *_):
            if n == "a":
                raise TimeoutError("modem deadline")
            return "SUBMITTED"

        outgoing.send_one(send, threading.Lock())
        outgoing.send_one(send, threading.Lock())
        self.assertEqual(a["status"], "FAILED")
        self.assertNotIn("error", a)
        self.assertEqual(outgoing.failure_count, 1)
        self.assertEqual(b["status"], "SUBMITTED")

    # Check extra sender thread cannot make concurrent transport calls.
    def test_extra_sender_thread_cannot_make_concurrent_transport_calls(self):
        outgoing = Outgoing(4, 1)
        for n in range(2):
            outgoing.submit(record(n), 10)
        entered, release = threading.Event(), threading.Event()
        calls = []

        # Run send.
        def send(n, *_):
            calls.append(n)
            entered.set()
            if not release.wait(2):
                raise TimeoutError("test did not release sender")
            return "TEST_ONLY"

        threads = [
            threading.Thread(target=outgoing.send_one, args=(send, threading.Lock()))
            for _ in range(2)
        ]
        try:
            threads[0].start()
            self.assertTrue(entered.wait(1))
            threads[1].start()
            self.assertEqual(calls, [0])
        finally:
            release.set()
            for thread in threads:
                if thread.ident:
                    thread.join(2)
        self.assertEqual(calls, [0, 1])

    # Check incoming handoff is bounded and defers processing.
    def test_incoming_handoff_is_bounded_and_defers_processing(self):
        calls = []
        incoming = Incoming(
            lambda sender, body: calls.append((sender, body)) or "reply", capacity=1
        )
        future = incoming.submit("2065550101", "SUBSCRIBE Alice")
        self.assertFalse(future.done())
        self.assertEqual(calls, [])
        with self.assertRaises(ValueError):
            incoming.submit("2065550102", "HELP")
        self.assertTrue(incoming.process_one())
        self.assertEqual(future.result(), "reply")
        self.assertEqual(calls, [("2065550101", "SUBSCRIBE Alice")])
        self.assertFalse(incoming.process_one())

    # A submit already inside admission succeeds and drains even if stop races with it.
    def test_incoming_stop_fences_admission_and_drains_accepted_work(self):
        from unittest.mock import patch

        processed = []
        incoming = Incoming(lambda sender, body: processed.append(body) or body)
        first = incoming.submit("x", "first")
        appending, release, stopping = (threading.Event() for _ in range(3))
        accepted = []
        put = incoming.pending.put_nowait

        def hold_second(item):
            appending.set()
            if not release.wait(3):
                raise TimeoutError("Test did not release submission")
            put(item)

        def stop_receiver():
            stopping.set()
            incoming.run(stopping)

        submitter = threading.Thread(
            target=lambda: accepted.append(incoming.submit("x", "second")), daemon=True
        )
        receiver = threading.Thread(target=stop_receiver, daemon=True)
        with patch.object(incoming.pending, "put_nowait", side_effect=hold_second):
            try:
                submitter.start()
                self.assertTrue(appending.wait(2))
                receiver.start()
                self.assertTrue(stopping.wait(2))
                self.assertFalse(first.done())
            finally:
                release.set()
                submitter.join(3)
                if receiver.ident is not None:
                    receiver.join(3)
        self.assertFalse(receiver.is_alive())
        self.assertTrue(incoming.drained)
        self.assertEqual([first.result(0), accepted[0].result(0)], ["first", "second"])
        self.assertEqual(processed, ["first", "second"])
        with self.assertRaisesRegex(ValueError, "stopping"):
            incoming.submit("x", "late")

    # Check incoming bad request does not kill consumer.
    def test_incoming_bad_request_does_not_kill_consumer(self):
        # Run process.
        def process(sender, body):
            if body == "bad":
                raise ValueError("bad sender")
            return body

        incoming = Incoming(process)
        bad = incoming.submit("x", "bad")
        good = incoming.submit("x", "HELP")
        incoming.process_one()
        incoming.process_one()
        with self.assertRaises(ValueError):
            bad.result()
        self.assertEqual(good.result(), "HELP")

    # Check slow transport does not hold engine or stop high water detection.
    def test_slow_transport_does_not_hold_engine_or_stop_high_water_detection(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as ram:
            c = load_template("targets/simulator/config.json")
            c.update(
                station_role="standalone",
                partner={"number": ""},
                simulator_partner_port=None,
                simulator_peer_number="",
            )
            c.update(volatile_directory=ram, counter_snapshot_directory=ram + "/counters")
            c.pop("subscriptions_file", None)
            engine = Engine(c)
            engine.sms(1000, "routine", routine_status=True)
            # Initial members have routine messages OFF, so explicitly queue a reply.
            engine.sms(1000, "reply", recipient="TEST_RECIPIENT")
            entered, release = threading.Event(), threading.Event()

            # Run slow send.
            def slow_send(*_):
                entered.set()
                release.wait(2)
                return "TEST_ONLY"

            worker = threading.Thread(
                target=engine.messages.send_one, args=(slow_send, engine.lock)
            )
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                self.assertTrue(engine.lock.acquire(timeout=0.2))
                engine.lock.release()
                engine.step(sample(high_water=True), 1000, 0)
                engine.step(sample(high_water=True), 1001, 1)
                self.assertIn("high_water", engine.s["alarms"])
                self.assertTrue(any(item[0] == 0 for item in engine.messages.pending))
                self.assertFalse(engine_phone_snapshot(engine)["messages"])
            finally:
                release.set()
                worker.join(2)
            engine.send_pending_sms()
            self.assertTrue(engine_phone_snapshot(engine)["messages"])

    # Check hardware adapter cannot fall back to simulator.
    def test_hardware_adapter_cannot_fall_back_to_simulator(self):
        from core.configuration import load

        adapter = target_for({"target": "advantech"})
        self.assertIn("advantech", adapter.__name__)
        with self.assertRaisesRegex(ValueError, "prerequisites incomplete"):
            adapter.validate_config(load("targets/advantech/config.json"))

    # A failed recipient waits for retry while every other ready recipient proceeds.
    def test_retry_backoff_does_not_block_other_recipients(self):
        from unittest.mock import patch

        outgoing = Outgoing(200, 10, retry_seconds=(10, 30), max_age=120)
        lock = threading.Lock()
        calls = []
        with patch("time.monotonic", return_value=1000) as mono:
            items = [record(i) for i in range(100)]
            for item in items:
                outgoing.submit(item, 20)

            # Fail exactly one recipient until the cellular path recovers.
            def send(number, *_):
                calls.append(number)
                if number == 0:
                    raise TimeoutError("recipient unavailable")
                return "SUBMITTED"

            while outgoing.send_one(send, lock):
                pass
            self.assertEqual(calls, list(range(100)))
            self.assertEqual(items[0]["status"], "RETRY_PENDING")
            self.assertTrue(all(m["status"] == "SUBMITTED" for m in items[1:]))
            mono.return_value = 1010
            outgoing.send_one(send, lock)
            self.assertEqual(items[0]["_due"], 1040)
            mono.return_value = 1040
            outgoing.send_one(lambda *_: "SUBMITTED", lock)
            self.assertEqual(items[0]["status"], "SUBMITTED")
            self.assertNotIn("error", items[0])
            self.assertFalse(outgoing.pending)

    # Retry exhaustion and expiry remain bounded with vendor-owned long-message sending.
    def test_retry_exhaustion_and_expiry(self):
        from unittest.mock import patch

        lock = threading.Lock()
        with patch("time.monotonic", return_value=0) as mono:
            queue = Outgoing(10, 1, retry_seconds=(5,), max_age=20)
            item = record("a")
            item["message"] = "x" * 300
            queue.submit(item, 20)
            calls = []

            # A submission error can be ambiguous; no phone receipt is inferred.
            def send(number, text, stamp):
                calls.append(text)
                raise RuntimeError("temporary failure")

            queue.send_one(send, lock)
            mono.return_value = 5
            queue.send_one(send, lock)
            self.assertEqual(item["status"], "FAILED")
            self.assertEqual(calls, ["x" * 300, "x" * 300])
            expired = record("b")
            queue.submit(expired, 20)
            mono.return_value = 26
            queue.send_one(lambda *_: self.fail("Expired message was transmitted"), lock)
            self.assertEqual(expired["status"], "EXPIRED")
            self.assertFalse(queue.pending)

    # Invalid transport return values are failures, never reported as submitted.
    def test_bad_transport_result_and_cancelled_retry(self):
        lock = threading.Lock()
        queue = Outgoing(10, 1, retry_seconds=(10,))
        item = record("a")
        item["kind"] = "test"
        queue.submit(item, 40)
        queue.send_one(lambda *_: "DELIVERED", lock)
        self.assertEqual(item["status"], "RETRY_PENDING")
        self.assertNotIn("error", item)
        self.assertEqual(queue.failure_count, 1)
        queue.cancel("test")
        self.assertEqual(item["status"], "CANCELLED")
        self.assertFalse(queue.send_one(lambda *_: self.fail("Cancelled retry sent"), lock))

    # Normal simulator and native services share exactly the same retry schedule.
    def test_targets_share_retry_defaults(self):
        from core.configuration import load

        simulator = load("targets/simulator/config.json")
        native = load("targets/advantech/config.json")
        self.assertEqual(simulator["sms_retry_seconds"], [30, 120, 600])
        self.assertEqual(simulator["sms_retry_seconds"], native["sms_retry_seconds"])
