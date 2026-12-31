"""Bounded batch retries, administrator failure reports and current-state relay delivery."""

import copy
import unittest
from tests.status_expectations import REASSURANCE
from unittest.mock import patch
from tests.observations import SettledEngine
from core.inter_monitor_protocol import encode
from tests.delivery_fixture import PairedDelivery, StandaloneDelivery

NOTICE = "Couldn't send a message to any subscriber. The monitor needs a check."


class BatchTests(StandaloneDelivery):
    # Use four subscribers and a real shared queue with private durable state.
    def setUp(self):
        super().setUp()
        self.e.step({"ok": True, "inputs": self.normal})

    # Losing one weekly recipient must not cancel retries for the remaining households.
    def test_weekly_opt_out_during_batch(self):
        for phone in self.phones:
            self.e.subscriptions.command(phone, "UPDATES ON")
        self.e.homeowner.request(weekly=True)
        self.e.step({"ok": True, "inputs": self.normal})
        self.e.homeowner.poll()
        self.e.subscriptions.command(self.phones[0], "UPDATES OFF")
        attempted = []

        # Fail every eligible send in this pass.
        def fail(number, text, stamp):
            attempted.append(number)
            raise OSError()

        while self.e.messages.send_one(fail, self.e.lock):
            pass
        self.assertEqual(attempted, self.phones[1:])
        self.e.subscriptions.command(self.phones[1], "UPDATES OFF")
        self.clock.t += 30
        self.e.step({"ok": True, "inputs": self.normal})
        self.flush()
        self.assertEqual([n for n, _ in self.log], self.phones[2:])
        self.e.broadcast("Warning", critical=True)
        self.flush()
        self.assertEqual([n for n, t in self.log if "Warning" in t], self.phones)

    # Any success ends the whole batch after every subscriber has been attempted.
    def test_partial_success_does_not_retry_failed_recipient(self):
        attempted = []
        submitted = []
        self.e.broadcast("Example", on_submitted=lambda: submitted.append(True))

        def send(number, *args):
            attempted.append(number)
            if number == self.phones[0]:
                raise OSError("private diagnostic detail")
            return "TEST_ONLY"

        while self.e.messages.send_one(send, self.e.lock):
            pass
        self.assertEqual(attempted, self.phones)
        self.assertEqual(submitted, [True])
        self.assertEqual(self.e.messages.failure_count, 1)
        self.clock.t = 1000
        self.assertFalse(self.e.messages.send_one(send, self.e.lock))
        self.assertTrue(all("error" not in r and "_attempt_errors" not in r for r in self.e.outbox))

    # A threaded sender and communication-progress worker cannot wait for routine flash writes.
    def test_threaded_episode_writes_are_deferred(self):
        from unittest.mock import patch

        self.e.defer_episode_writes = True
        with patch.object(
            self.e.episodes,
            "flush",
            side_effect=AssertionError("storage worker owns routine flush"),
        ):
            self.e.broadcast("Example")
            while self.e.messages.send_one(lambda *_: "SUBMITTED", self.e.lock):
                pass
            self.e.messaging_progress()

    # Native status exposes only aggregate failures, not automatic per-household delivery history.
    def test_native_sending_does_not_retain_recipient_history(self):
        from types import SimpleNamespace

        self.e.transport = SimpleNamespace(SMS_MODE="SUBMITTED")
        self.e.broadcast("Example")

        def send(number, *args):
            if number == self.phones[0]:
                raise OSError("private modem detail")
            return "SUBMITTED"

        while self.e.messages.send_one(send, self.e.lock):
            pass
        self.assertEqual(self.e.recent("outbox"), [])
        report = self.e.system_information.snapshot()["sms"]
        self.assertEqual(report["failure_count"], 1)
        self.assertEqual(report["terminal_unsent"], 1)
        self.assertIsNotNone(report["last_attempt_at"])
        self.assertIsNotNone(report["last_part_submitted_at"])
        self.assertNotIn("recent_errors", report)

    # Four complete passes use the agreed delays and report only one exhausted logical batch.
    def test_all_fail_retries_whole_batch(self):
        attempts = []

        def fail(number, *args):
            attempts.append((self.clock.t, number))
            raise OSError("no service")

        with patch.object(self.e, "failed_subscriber_batch") as exhausted:
            self.e.broadcast("Example")
            for at in (0, 30, 150, 750):
                self.clock.t = at
                while self.e.messages.send_one(fail, self.e.lock):
                    pass
            self.assertEqual(exhausted.call_count, 1)
        self.assertEqual(attempts, [(at, n) for at in (0, 30, 150, 750) for n in self.phones])
        self.assertEqual(self.e.messages.failure_count, 16)
        self.assertFalse(self.e.messages.pending)

    # Pending outdated warnings collapse to the existing incident recovery.
    def test_recovered_before_any_delivery(self):
        self.e.step({"ok": True, "inputs": self.high})
        for at in range(1, 363):
            self.clock.t = at
            self.e.step({"ok": True, "inputs": self.normal})
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("septic tank level is back to normal.", self.personal()[0])

    # A warning plus two undelivered reminders becomes one useful recovery, without a replay burst.
    def test_pending_reminders_collapse_after_recovery(self):
        for at in range(3063):
            self.clock.t = at
            self.e.step({"ok": True, "inputs": self.high if at < 2701 else self.normal})
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("septic tank level is back to normal.", self.personal()[0])

    # Protected items make admission impossible even after evicting routine work.
    def test_impossible_batch_keeps_unrelated_traffic(self):
        from core.sms_queues import Outgoing

        self.e.messages = Outgoing(5, 1, clock=self.clock)
        for _ in range(3):
            self.e.queue_message(self.clock.time(), "Urgent", self.phones[0], 0)
        old = self.e.queue_message(self.clock.time(), "Routine", self.phones[1], 30)
        before = list(self.e.messages.pending)
        self.assertFalse(self.e.broadcast("Urgent batch", critical=True))
        self.assertEqual(old["status"], "QUEUED")
        self.assertEqual(self.e.messages.pending, before)
        self.assertEqual(self.e.messages.rejected, 0)

    # Urgent subscriber batches can displace delayed low-priority traffic instead of waiting behind it.
    def test_critical_batch_preempts_low_priority_queue(self):
        from core.sms_queues import Outgoing

        self.e.messages = Outgoing(4, 1, clock=self.clock)
        old = [
            self.e.queue_message(self.clock.time(), "Service", "+12065550109", 40) for _ in range(3)
        ]
        for r in old:
            r["_due"] = 600
        self.assertTrue(self.e.broadcast("URGENT: Example", critical=True))
        self.assertTrue(all(r["status"] == "QUEUE_FULL" for r in old))
        self.flush()
        self.assertEqual(self.personal(), ["URGENT: Example"])

    # A quietly repaired storage fault cannot later send an obsolete warning or unexplained restoration.
    def test_storage_repair_before_delivery_stays_quiet(self):
        self.e.subscriptions.recovery_error = "Temporary storage failure"
        self.e.storage_health()
        self.e.subscriptions.recovery_error = None
        self.e.storage_health()
        self.flush()
        self.assertEqual(self.personal(), [])

    # A later fault must invalidate both the old text and its completion receipt.
    def test_settings_restoration_is_bound_to_repair(self):
        from core.sms_text import STORAGE_RESTORED
        from core.alert_episodes import STORAGE_EPISODE

        def fault(active):
            self.e.subscriptions.recovery_error = "Unavailable" if active else None
            self.e.storage_health()

        fault(True)
        self.flush()
        self.assertIn(STORAGE_EPISODE, self.e.episodes.records)
        fault(False)
        self.assertTrue(self.e.storage_notice_queued)
        fault(True)
        self.flush()
        self.assertFalse(any(STORAGE_RESTORED in msg for msg in self.personal()))
        self.assertIn(STORAGE_EPISODE, self.e.episodes.records)
        fault(False)
        self.flush()
        self.assertEqual(sum(STORAGE_RESTORED in msg for msg in self.personal()), 1)
        self.assertNotIn(STORAGE_EPISODE, self.e.episodes.records)

    # A suspended observation cannot generate a household warning.
    def test_inspection_label_survives_preparation(self):
        self.e.visits.times = (0, 0, 1, self.clock.time() + 300)
        self.e.step({"ok": True, "inputs": self.high})
        self.flush()
        self.assertFalse(self.personal())

    # Counters are runtime-only, while corrupted cooldown state cannot crash startup.
    def test_count_resets_and_corrupt_state_recovers(self):
        self.e.messages.failure_count = 12
        self.e.episodes.path.parent.mkdir(parents=True, exist_ok=True)
        self.e.episodes.path.write_text("{broken")
        e = SettledEngine(self.c, clock=self.clock)
        self.assertEqual(e.messages.failure_count, 0)
        self.assertIsNotNone(e.episodes.error)


class FailedReportTests(PairedDelivery):
    # One administrator and one ordinary subscriber share both private monitor lists.
    def setUp(self):
        super().setUp()
        self.admin = self.phone
        self.ordinary = "+12065550102"
        records = {
            self.admin: {"name": "Owner", "administrator": True, "periodic_status": False},
            self.ordinary: {"name": "Other", "administrator": False, "periodic_status": False},
        }
        for e in self.engines:
            e.subscriptions.save(copy.deepcopy(records))

    # Send a real compact failure report and drive ordinary transport/receive handling.
    def report(self):
        self.assertTrue(
            self.a.station_link.notification(
                NOTICE, audience="administrators", purpose="delivery_failure"
            )
        )
        self.flush()
        self.b.messaging_progress()

    # Read only actual successful administrator notifications, excluding diagnostic protocol traffic.
    def notices(self):
        return [text for text in self.delivered if text.endswith(NOTICE)]

    # The source name survives the actual relay without site-specific rewriting.
    def test_failure_report_uses_configured_station_name(self):
        self.a.c["system_name"] = "Harbor Transfer"
        self.b.c["system_name"] = "Ridge Treatment"
        self.a.station_link.name = "Ridge Treatment"
        self.b.station_link.name = "Harbor Transfer"
        self.a.failed_subscriber_batch()
        self.flush()
        self.b.messaging_progress()
        self.flush()
        expected = "Harbor Transfer\n" + NOTICE
        notices = [text for text in self.delivered if expected in text]
        self.assertEqual(len(notices), 1)
        self.assertFalse(any(word in notices[0] for word in ("Lakeside", "our HOA")))
        records = [r for r in self.b.outbox if expected in r["message"]]
        self.assertEqual({r["recipient"] for r in records}, {self.admin})

    # The whole report transaction is two one-part hook-safe SMS, including its minimal ACK.
    def test_small_report_transaction_and_administrator_only(self):
        for payload in (
            {
                "kind": "event",
                "text": NOTICE,
                "audience": "administrators",
                "purpose": "delivery_failure",
                "critical": False,
                "notice_key": "delivery_failure",
                "order": [1, 1],
                "generated_at": 1000,
            },
            {"kind": "ack", "reply": "ABC", "result": 2},
        ):
            frames = encode("123", payload)
            self.assertLessEqual(len(frames), 2)
            self.assertTrue(
                all(len(frame) <= 160 and " " not in frame and "=" not in frame for frame in frames)
            )
        self.report()
        self.assertEqual(len(self.notices()), 1)
        records = [r for r in self.b.outbox if r["message"].endswith(NOTICE)]
        self.assertEqual({r["recipient"] for r in records}, {self.admin})
        self.assertFalse(self.a.station_link.pending)

    # Exhausted Lakeside subscriber retries generate one real report and one administrator notice.
    def test_exhausted_batch_reports_through_real_link(self):
        self.a.broadcast("A septic warning needs attention.")

        for at in (0, 30, 150, 750):
            self.clock.t = at
            self.flush(failed_sender=self.a)
        self.assertEqual(self.a.messages.failure_count, 8)
        self.assertEqual(len(self.notices()), 1)
        self.assertFalse(self.a.station_link.pending)

    # Persistent notice writes must leave the observation lock available.
    def test_failure_notice_persistence_does_not_hold_engine_lock(self):
        import threading
        from unittest.mock import patch

        original = self.b.episodes.flush

        def flush():
            acquired = []

            def observe():
                with self.b.lock:
                    acquired.append(True)

            worker = threading.Thread(target=observe, daemon=True)
            worker.start()
            worker.join(1)
            self.assertEqual(acquired, [True])
            original()

        with patch.object(self.b.episodes, "flush", side_effect=flush):
            self.report()
        self.assertEqual(len(self.notices()), 1)

    # Suppression measures from the last notice, not the latest report; expiry itself is quiet.
    def test_24_hour_window_and_no_timed_reminder(self):
        self.report()
        first = self.b.episodes.send_failure["last_notice"]
        self.clock.t = 86399
        self.report()
        self.assertEqual(len(self.notices()), 1)
        self.assertEqual(self.b.episodes.send_failure["last_notice"], first)
        self.clock.t = 86401
        self.b.messaging_progress()
        self.flush()
        self.assertEqual(len(self.notices()), 1)
        self.report()
        self.assertEqual(len(self.notices()), 2)
        self.assertFalse(any("working again" in text for text in self.delivered))

    # A normal restart retains the cooldown without retaining any household receipt history.
    def test_restart_preserves_suppression(self):
        self.report()
        self.clock.t = 100
        self.b = SettledEngine(self.b.c, clock=self.clock)
        self.engines[1] = self.b
        self.report()
        self.assertEqual(len(self.notices()), 1)
        self.assertIsNotNone(self.b.episodes.send_failure["last_notice"])

    # A wall-clock jump cannot expire a running process's monotonic cooldown early.
    def test_clock_jump_does_not_spam(self):
        self.report()
        self.clock.origin += 172800
        self.clock.t = 1
        self.report()
        self.assertEqual(len(self.notices()), 1)

    # Duplicate transfers acknowledge receipt without consuming another notice slot.
    def test_duplicate_report_is_not_a_new_failure(self):
        self.a.station_link.notification(
            NOTICE, audience="administrators", purpose="delivery_failure"
        )
        identifier, item = next(reversed(self.a.station_link.pending.items()))
        payload = copy.deepcopy(item["payload"])
        self.flush()
        self.a.station_link.emit(identifier, payload)
        self.flush()
        self.assertEqual(len(self.notices()), 1)

    # A failed administrator text never recursively creates another failed-batch report.
    def test_failed_admin_notice_is_not_recursive(self):
        self.b.station_link.send_failure_notice(NOTICE)

        def fail(*args):
            raise OSError("no service")

        for at in (0, 30, 150, 750):
            self.clock.t = at
            while self.b.messages.send_one(fail, self.b.lock):
                pass
        self.assertFalse(
            any(
                item["payload"]["kind"] == "send_failure"
                for item in self.b.station_link.pending.values()
            )
        )
        self.assertIsNotNone(self.b.episodes.send_failure["last_notice"])

    # A damaged startup counter cannot silently suppress a genuine warning handoff.
    def test_unknown_start_counter_favors_warning(self):
        self.b.software_restarts = None
        self.b.alarm("high_water", True, self.clock.time())
        self.flush()
        self.assertTrue(
            any(
                "A septic tank is too full." in text or "Please limit water use" in text
                for text in self.delivered
            )
        )
        self.assertFalse(any(REASSURANCE in text for text in self.delivered))

    # A lower report sequence cannot replace a later warning even after a wall-clock change.
    def test_old_report_cannot_restore_healthy_state(self):
        old = self.b.station_link.exchange()
        self.b.alarm("high_water", True, self.clock.time())
        new = self.b.station_link.exchange()
        self.assertTrue(self.a.station_link.accept_exchange(new))
        self.clock.origin -= 100
        self.assertFalse(self.a.station_link.accept_exchange(old))
        self.assertIn("high_water", self.a.station_link.remote["status"]["alarms"])


class CancellationTests(unittest.TestCase):
    # Cancelling during deferred preparation or a failed send must prevent requeue.
    def test_active_cancellation_prevents_retry(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event, RLock
        from core.sms_queues import Outgoing

        for case, expected, discarded in (
            ("defer", "CANCELLED", []),
            ("send", "CANCELLED", []),
            ("batch", "CANCELLED", ["discarded"]),
            ("retry", "RETRY_PENDING", []),
        ):
            with self.subTest(case=case):
                queue = Outgoing(retry_seconds=(30,))
                entered, release = Event(), Event()
                callbacks = []
                record = {
                    "kind": "operational",
                    "recipient": "phone",
                    "message": "warning",
                    "time": 0,
                }

                # Pause the active worker until the main thread decides whether to cancel.
                def wait_for_cancellation(*, entered=entered, release=release):
                    entered.set()
                    if not release.wait(5):
                        raise TimeoutError("Test did not release the active worker")

                # Defer before any transport attempt.
                def prepare():
                    wait_for_cancellation()
                    return False

                # Fail an in-flight transport attempt after the cancellation window.
                def send(*_):
                    wait_for_cancellation()
                    raise OSError("Send failed")

                if case == "defer":
                    record["_prepare"] = prepare
                records = [record]
                if case == "batch":
                    pending = dict(record, recipient="other")
                    records.append(pending)
                    group = {
                        "records": records,
                        "remaining": 2,
                        "success": False,
                        "cancelled": False,
                        "attempt": 0,
                        "priority": 10,
                        "on_discard": lambda callbacks=callbacks: callbacks.append("discarded"),
                    }
                    record["_batch"] = pending["_batch"] = group
                for item in records:
                    queue.submit(item, 10)
                with ThreadPoolExecutor(1) as workers:
                    worker = workers.submit(queue.send_one, send, RLock())
                    try:
                        self.assertTrue(entered.wait(2))
                        if case != "retry":
                            queue.cancel("operational")
                    finally:
                        release.set()
                    self.assertTrue(worker.result(2))
                self.assertEqual(queue.preparation_failures, 0)
                self.assertEqual(queue.attempt_count, int(case != "defer"))
                self.assertEqual(record["status"], expected)
                self.assertEqual(len(queue.pending), int(case == "retry"))
                self.assertIsNone(queue.active_record)
                self.assertEqual(callbacks, discarded)
