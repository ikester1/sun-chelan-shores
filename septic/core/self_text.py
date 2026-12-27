"""One bounded SMS loopback probe through the ordinary transport and receive hook."""

import re
import secrets
from core import sms_text as wording
from core.subscriptions import phone_number
from core.sms_queues import SUBMISSION_SUCCESS, UNSUCCESSFUL_SEND


class SelfText:
    # Keep one volatile probe and its latest result; never add a worker or disk writes.
    def __init__(self, engine):
        self.e = engine
        self.pending = None
        self.result = wording.SELF_TEXT_TEXT_MESSAGING_HAS_NOT_BEEN_TESTED
        self.next_allowed = 0

    # Queue a hook-safe single-word token, with a finite deadline including queue delay.
    def start(self, maintenance=False):
        with self.e.lock:
            self.poll()
            if self.pending is not None:
                return wording.SELF_TEXT_A_TEXT_MESSAGE_TEST_IS_IN_PROGRESS
            now = self.e.clock.monotonic()
            if now < self.next_allowed:
                return wording.SELF_TEXT_PLEASE_WAIT_BEFORE_TESTING_AGAIN
            number = self.e.c.get("station_number")
            if not number:
                return wording.SELF_TEXT_THIS_MONITOR_S_CELLPHONE_NUMBER_IS_NOT
            token = "SCHECK" + secrets.token_hex(12).upper()
            record = self.e.queue_message(
                self.e.clock.time(),
                token,
                phone_number(number),
                15,
                kind="self_test",
                maintenance=maintenance,
            )
            self.pending = {"token": token, "deadline": now + 300, "record": record}
            self.next_allowed = now + 30
            self.result = wording.SELF_TEXT_TESTING_TEXT_MESSAGING
            self.poll()
            return self.result

    # Consume our own recognizable probes, including late duplicates, without replying.
    def receive(self, sender, message):
        own = self.e.c.get("station_number")
        if (
            not own
            or sender != phone_number(own)
            or not re.fullmatch(r"SCHECK[0-9A-F]{24}", message)
        ):
            return False
        with self.e.lock:
            self.poll()
            if self.pending is not None and secrets.compare_digest(message, self.pending["token"]):
                self.result = wording.SELF_TEXT_TEXT_MESSAGE_SENT_AND_RECEIVED
                self.pending["result"] = self.result
                if not self.pending["record"].get("_maintenance"):
                    self.e.monitor_problem("self_text_no_reply", None)
                self.pending = None
        return True

    # Finish once on send failure or timeout; modem submission alone never proves receipt.
    def poll(self):
        with self.e.lock:
            if self.pending is None:
                return
            record = self.pending["record"]
            if record["status"] in UNSUCCESSFUL_SEND:
                self.result = wording.SELF_TEXT_COULD_NOT_SEND_THE_TEST_TEXT_MESSAGE
                self.pending["result"] = self.result
                self.pending = None
            elif self.e.clock.monotonic() >= self.pending["deadline"]:
                self.result = wording.SELF_TEXT_NO_REPLY_RECEIVED_TEXT_MESSAGING_COULD_NOT
                self.pending["result"] = self.result
                if record["status"] in SUBMISSION_SUCCESS and not record.get("_maintenance"):
                    self.e.monitor_problem("self_text_no_reply", ())
                self.pending = None

    # Report the active loopback deadline without exposing its private token.
    def deadline_candidates(self):
        with self.e.lock:
            return [self.pending["deadline"]] if self.pending else []

    # Expose only human-readable results and progress, never the private correlation token.
    def snapshot(self):
        with self.e.lock:
            self.poll()
            return {"checking": self.pending is not None, "result": self.result}
