"""Bounded two-way SMS checks shared by browser and SMS, independent of polling."""

from core import sms_text as wording
from collections import deque
import threading
from core.subscriptions import phone_number
from core.intervals import format_interval

ACTIVE = ("queued", "waiting")
from core.sms_queues import SUBMISSION_SUCCESS, UNSUCCESSFUL_SEND


class CommunicationTests:
    # Keep only bounded RAM state; use the existing sender without adding workers.
    def __init__(self, engine, capacity=100, reply_seconds=300):
        self.clock = engine.clock
        self.engine = engine
        self.capacity, self.reply_seconds = capacity, reply_seconds
        self.lock = threading.RLock()
        self.tests = deque()
        self.sequence = 0

    # Start one destination check after resolving its name and any SMS permissions.
    def start(self, destination, requester=None):
        store = self.engine.subscriptions
        if requester is not None:
            requester = phone_number(requester)
            if not store.administrator_info(requester)[1]:
                raise PermissionError(wording.TEXT_TEST_ADMIN_REQUIRED)
        target = store.resolve(destination, require_member=requester is not None)
        with self.lock:
            if any(t["recipient"] == target and t["state"] in ACTIVE for t in self.tests):
                raise ValueError(wording.text_test_already_active(store.describe(target)))
            if len(self.tests) >= self.capacity:
                completed = next((t for t in self.tests if t["state"] not in ACTIVE), None)
                if completed is None:
                    raise ValueError(wording.TEXT_TEST_BUSY)
                self.tests.remove(completed)
            self.sequence += 1
            body = wording.TEXT_TEST_REQUEST
            record = self.engine.queue_message(
                self.clock.time(),
                body,
                target,
                40,
                kind="communication_test",
                maintenance=(
                    self.engine.c.get("target") == "advantech"
                    and not self.engine.c.get("commissioning_enabled")
                ),
            )
            test = {
                "id": self.sequence,
                "recipient": target,
                "destination": store.describe(target),
                "requester": requester,
                "state": "queued",
                "detail": "Waiting to send test message",
                "created_at": self.clock.time(),
                "_record": record,
                "_deadline": None,
            }
            self.tests.append(test)
            return self.public(test)

    # Copy public fields without exposing queue references or internal timers.
    def public(self, test):
        result = {key: value for key, value in test.items() if not key.startswith("_")}
        record = test.get("_record", {})
        status = record.get("status", "UNKNOWN")
        result["send_status"] = status
        result["attempts_failed"] = record.get("_attempt", 0)
        result["send_attempts"] = record.get("send_attempts", 0)
        result["last_attempt_at"] = record.get("last_attempt_at")
        result["retry_in_seconds"] = (
            max(0, record.get("_due", self.clock.monotonic()) - self.clock.monotonic())
            if status == "RETRY_PENDING"
            else None
        )
        result["send_error"] = record.get("error")
        result["reply_received"] = bool(test.get("_early_reply")) or test["state"] == "complete"
        if test["state"] == "queued" and status == "RETRY_PENDING":
            result["detail"] = "Sending failed; another attempt in " + format_interval(
                result["retry_in_seconds"]
            )
        elif test["state"] == "queued" and status == "SENDING":
            result["detail"] = "Sending the test message"
        result["next_step"] = (
            "Confirm the number and check SIM, antennas and service in Device Settings & Diagnostics"
            if test["state"] == "failed" or status == "RETRY_PENDING"
            else "If nothing arrived, check the number and phone blocking/spam settings, then cellular service"
            if test["state"] == "waiting"
            else "Check whether the phone received the message and sent TEST; then review incoming-message diagnostics"
            if test["state"] == "timed_out"
            else ""
        )
        return result

    # Queue informational replies below operational warnings without transport waits.
    def notify(self, number, text):
        if number:
            self.engine.queue_message(
                self.clock.time(),
                text,
                number,
                40,
                kind="communication_result",
                maintenance=(
                    self.engine.c.get("target") == "advantech"
                    and not self.engine.c.get("commissioning_enabled")
                ),
            )

    # Advance only RAM state using sender outcomes and monotonic reply deadlines.
    def poll(self):
        with self.lock:
            now = self.clock.monotonic()
            for test in self.tests:
                if test["state"] == "queued":
                    record = test["_record"]
                    if record["status"] in SUBMISSION_SUCCESS:
                        test["_deadline"] = record.get("_submitted_mono", now) + self.reply_seconds
                        test["state"] = "waiting"
                        test["detail"] = wording.text_test_waiting_up_to_5_minutes_for_a(test)
                        self.notify(test["requester"], test["detail"])
                        if test.get("_early_reply"):
                            self.complete(test, deferred=True)
                    elif record["status"] in UNSUCCESSFUL_SEND:
                        test["state"] = "failed"
                        test["detail"] = wording.text_test_test_ended(test)
                        if test.get("_early_reply"):
                            test["send_reported_failure"] = True
                            self.notify(
                                test["requester"],
                                wording.text_test_but_a_test_reply_was_received(test),
                            )
                            self.complete(test, deferred=True)
                        else:
                            self.notify(test["requester"], test["detail"])
                if test["state"] == "waiting" and now >= test["_deadline"]:
                    test["state"] = "timed_out"
                    test["detail"] = wording.text_test_within_5_minutes(test)
                    self.notify(test["requester"], test["detail"])

    # Accept TEST only from a destination whose message was successfully submitted.
    def reply(self, sender):
        sender = phone_number(sender)
        # Keep sender completion from landing between the poll and early-reply check.
        with self.lock, self.engine.lock:
            self.poll()
            test = next(
                (t for t in self.tests if t["recipient"] == sender and t["state"] == "waiting"),
                None,
            )
            if test is None:
                early = next(
                    (
                        t
                        for t in self.tests
                        if t["recipient"] == sender
                        and t["state"] == "queued"
                        and t["_record"]["status"] in ("SENDING", "RETRY_PENDING")
                    ),
                    None,
                )
                if early:
                    early["_early_reply"] = True
                    return None
                return wording.TEXT_TEST_NOT_WAITING
            return self.complete(test)

    # Complete once, acknowledging a deferred reply through the normal outgoing queue.
    def complete(self, test, deferred=False):
        test["state"] = "complete"
        test["detail"] = wording.text_test_two_way_message_test_complete(test)
        acknowledgment = wording.TEXT_TEST_ACKNOWLEDGMENT
        if test["requester"] and test["requester"] != test["recipient"]:
            self.notify(test["requester"], test["detail"])
        if deferred:
            self.notify(test["recipient"], acknowledgment)
        return acknowledgment

    # Share the same command entry point with the existing SMS dispatcher.
    def command(self, sender, message):
        parts = message.strip().split(maxsplit=1)
        if len(parts) == 1:
            return self.reply(sender)
        try:
            self.start(parts[1], requester=sender)
        except (ValueError, PermissionError, OSError) as exc:
            return str(exc)
        # The sender outcome produces the first requester SMS, not a queued notice.
        return None

    # Return active reply deadlines without exposing test records.
    def deadline_candidates(self):
        with self.lock:
            return [test["_deadline"] for test in self.tests if test.get("_deadline") is not None]

    # Return bounded browser results without doing I/O or waiting for the modem.
    def snapshot(self):
        with self.lock:
            return [self.public(test) for test in reversed(self.tests)]
