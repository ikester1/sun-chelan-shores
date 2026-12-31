"""Incoming/outgoing SMS queues and the workers that process them.

The service owns one outgoing worker and one incoming worker. No transport call
runs while the engine lock is held. Queues live in RAM and do not survive reboot;
submission success is not a delivery receipt. Production retry/delivery policy
still needs hardware evidence. Deterministic tests drive the same send_one()
operation explicitly, without starting threads or sleeping.
"""

from concurrent.futures import Future
from queue import Queue, Empty, Full
from core.stall_watch import monitored, SEND, RECEIVE
import threading
from core.clocks import SystemClock


SUBMISSION_SUCCESS = ("TEST_ONLY", "SUBMITTED")
UNSUCCESSFUL_SEND = ("FAILED", "QUEUE_FULL", "EXPIRED", "CANCELLED")


class DeferSubmission(Exception):
    """A final guard needs another ordinary poll before it can commit or cancel."""


class Submission:
    """First local success, shared with the incident until an in-flight send resolves."""

    sending = False
    successful = False


class Outgoing:
    # Create the bounded outgoing priority queue and sender lock.
    def __init__(
        self, capacity=1000, critical_reserve=100, retry_seconds=(), max_age=7200, clock=None
    ):
        if not 0 < critical_reserve < capacity:
            raise ValueError("SMS reserve must be positive and smaller than capacity")
        self.clock = clock or SystemClock()
        self.capacity, self.reserve = capacity, critical_reserve
        self.retry_seconds, self.max_age = tuple(retry_seconds), max_age
        self.pending = []
        self.condition = threading.Condition()
        # Protect the entire transport call, even against accidental extra workers.
        self.sender_lock = threading.Lock()
        self.sequence = 0
        self.rejected = 0
        self.failure_count = 0
        self.attempt_count = self.success_count = self.terminal_unsent = 0
        self.last_attempt_at = self.last_part_submitted_at = self.last_unsent_at = None
        self.preparation_failures = 0
        self.active = 0
        self.active_record = None
        self.maintenance_send = None
        self.submission_observer = None

    # Reserve room for high water (priority 0); prefer it over routine traffic.
    def submit(self, record, priority):
        """Reserve room for high water (priority 0); prefer it over routine traffic.

        At capacity a higher-priority message can displace the oldest lowest-
        priority pending entry. The active send is never interrupted. Rejection
        is explicit in diagnostics, never silently treated as successful delivery.
        """
        with self.condition:
            limit = self.capacity if priority <= 0 else self.capacity - self.reserve
            if len(self.pending) + self.active >= limit:
                if not self.pending:
                    self.rejected += 1
                    record["status"] = "QUEUE_FULL"
                    return
                worst = max(self.pending, key=lambda item: (item[0], -item[1]))
                # An acknowledgment must never evict the notice it just accepted.
                if priority < 0 or priority >= worst[0]:
                    self.rejected += 1
                    record["status"] = "QUEUE_FULL"
                    return
                if worst[2].get("_batch"):
                    self.cancel(worst[2].get("kind"), batch=worst[2]["_batch"], notify=False)
                else:
                    self.pending.remove(worst)
                worst[2]["status"] = "QUEUE_FULL"
                self.rejected += 1
            self.sequence += 1
            record.setdefault("_queued_mono", self.clock.monotonic())
            record.setdefault("_attempt", 0)
            record["status"] = "QUEUED"
            self.pending.append((priority, self.sequence, record))
            self.condition.notify()

    def _transmit(self, record: dict, send):
        """Call the selected transport without holding the state or queue lock."""
        try:
            submit = (
                self.maintenance_send
                if record.get("_maintenance") and self.maintenance_send
                else send
            )
            status = submit(record["recipient"], record["message"], record["time"])
            if status in SUBMISSION_SUCCESS:
                return status, None
        except TimeoutError:
            return "FAILED", "timeout"
        except Exception:
            return "FAILED", "failed"
        return "FAILED", "failed"

    def _guarded_text(self, guard, text: str):
        """Reuse the preparation result convention under the source lock, before queue access."""
        try:
            return text if guard() else None
        except DeferSubmission:
            return False
        except Exception:
            with self.condition:
                self.preparation_failures += 1
            return None

    # Submit at most one recipient, outside engine/queue locks.
    @monitored(SEND)
    def send_one(self, send, state_lock):
        """Submit at most one recipient, outside engine/queue locks.

        Exceptions fail only this recipient; the worker can continue to others.
        The hardware adapter must bound its subprocess with a timeout. Python
        cannot safely cancel a thread stuck inside a broken adapter.
        """
        with self.sender_lock:
            with self.condition:
                if not self.pending:
                    return False
                ready = [
                    item
                    for item in self.pending
                    if item[2].get("_due", 0) <= self.clock.monotonic()
                ]
                if not ready:
                    return False
                item = min(ready, key=lambda item: item[:2])
                self.pending.remove(item)
                self.active = 1
                record = item[2]
                self.active_record = record
                prepare = record.get("_prepare")
                is_current = record.get("_is_current")
                commit_guard = record.get("_commit_guard")
                group = record.get("_batch") or {}
                eligible = group.get("eligible")
                outcome = group.get("outcome")
            # Validators may acquire an engine lock. Never call one under the condition.
            try:
                text = prepare() if prepare else record["message"]
                superseded = text is None or (text is not False and is_current and not is_current())
            except Exception:
                with self.condition:
                    self.preparation_failures += 1
                text, superseded = None, True
            with state_lock:
                # Guarded claims must still be true at commitment. This guard reads
                # source state only and runs before taking the queue condition.
                if commit_guard is not None and not superseded and text is not False:
                    text = self._guarded_text(commit_guard, text)
                    superseded = text is None
                excluded = eligible is not None and not eligible(record["recipient"])
                with self.condition:
                    if record.get("_cancelled") or superseded or excluded:
                        status = "CANCELLED"
                    elif self.clock.monotonic() - record["_queued_mono"] > self.max_age:
                        status = "EXPIRED"
                    elif text is False:
                        record["_due"] = self.clock.monotonic() + 1
                        self.pending.append(item)
                        self.active = 0
                        self.active_record = None
                        return True
                    else:
                        # Commit before releasing the source state lock.
                        status = "SENDING"
                        if outcome is not None:
                            outcome.sending = True
                        record["message"] = text
                        record["status"] = status
                        record["send_attempts"] = record.get("send_attempts", 0) + 1
                        record["last_attempt_at"] = self.last_attempt_at = self.clock.time()
                        self.attempt_count = min(self.attempt_count + 1, 2**63 - 1)
            failure = None
            if status == "SENDING":
                status, failure = self._transmit(record, send)
            with state_lock, self.condition:
                # A later cancellation cannot recall a committed carrier attempt.
                if outcome is not None and outcome.sending:
                    outcome.sending = False
                    outcome.successful |= status in SUBMISSION_SUCCESS
                if status == "FAILED":
                    self.failure_count = min(self.failure_count + 1, 2**63 - 1)
                    if not record.get("_cancelled"):
                        owner = record.get("_batch") or record
                        if failure == "timeout" or not owner.get("_submission_failure"):
                            owner["_submission_failure"] = failure
                        if self.submission_observer and record.get("kind") == "partner":
                            self.submission_observer(record, failure, False)
                if status in SUBMISSION_SUCCESS:
                    record["last_part_submitted_at"] = self.last_part_submitted_at = (
                        self.clock.time()
                    )
                    self.success_count = min(self.success_count + 1, 2**63 - 1)
                    if self.submission_observer and not record.get("_cancelled"):
                        self.submission_observer(record, None, False)
                if record.get("_cancelled"):
                    status = "CANCELLED"
                self.active = 0
                self.active_record = None
                if (
                    status == "FAILED"
                    and not record.get("_batch")
                    and record.get("kind") != "partner"
                    and record["_attempt"] < len(self.retry_seconds)
                ):
                    record["_due"] = self.clock.monotonic() + self.retry_seconds[record["_attempt"]]
                    record["_attempt"] += 1
                    record["status"] = "RETRY_PENDING"
                    self.pending.append(item)
                    self.condition.notify()
                    return True
                group = record.get("_batch")
                if group is not None:
                    record["status"] = status
                    callback = self.finish_batch(record, excluded)
                else:
                    if status in ("FAILED", "EXPIRED"):
                        self.note_unsent(1)
                    failed_category = record.pop("_submission_failure", None)
                    if (
                        self.submission_observer
                        and status == "FAILED"
                        and record.get("kind") != "partner"
                        and failed_category
                    ):
                        self.submission_observer(record, failed_category, True)
                    for key in ("_is_current", "_prepare", "_commit_guard"):
                        record.pop(key, None)
                    callback = record.pop("_on_submitted", None)
                    if status in SUBMISSION_SUCCESS:
                        record["_submitted_mono"] = self.clock.monotonic()
                    if status not in SUBMISSION_SUCCESS:
                        callback = None
                    # Progress can inspect the terminal outcome on another thread.
                    # Publish it only after its submission instant is available.
                    record["status"] = status
            if callback:
                callback()
            return True

    # Complete one member under the condition and return any terminal callback.
    def finish_batch(self, record, excluded=False):
        group = record["_batch"]
        group["remaining"] -= 1
        if record["status"] in SUBMISSION_SUCCESS:
            group["success"] = True
            group["submitted_text"] = record["message"]
        # A committed opt-out removes only this member from the retry set.
        if excluded:
            group["records"].remove(record)
            for key in ("_batch", "_is_current", "_prepare", "_commit_guard"):
                record.pop(key, None)
            if not group["records"]:
                group["cancelled"] = True
        else:
            group["cancelled"] |= record["status"] in ("CANCELLED", "EXPIRED", "QUEUE_FULL")
        if group["remaining"]:
            return None
        if (
            not group["success"]
            and not group["cancelled"]
            and group["attempt"] < len(self.retry_seconds)
        ):
            due = self.clock.monotonic() + self.retry_seconds[group["attempt"]]
            group["attempt"] += 1
            for member in group["records"]:
                member["_due"] = due
                self.submit(member, group["priority"])
                if member["status"] == "QUEUED":
                    member["status"] = "RETRY_PENDING"
                    group["remaining"] += 1
            if group["remaining"]:
                return None
        self.note_unsent(
            sum(member["status"] in ("FAILED", "EXPIRED") for member in group["records"])
        )
        callback = group.get(
            "on_submitted"
            if group["success"]
            else "on_discard"
            if group["cancelled"]
            else "on_failed"
        )
        failure = group.pop("_submission_failure", None)
        if self.submission_observer and not group["success"] and not group["cancelled"] and failure:
            self.submission_observer(record, failure, True)
        self.clear_batch(group)
        return callback

    # Count final recipient outcomes only, never retries or intentional cancellation.
    def note_unsent(self, count):
        if count:
            self.terminal_unsent = min(self.terminal_unsent + count, 2**63 - 1)
            self.last_unsent_at = self.clock.time()

    # Report retry deadlines without exposing mutable queue records.
    def deadline_candidates(self, idle_until):
        with self.condition:
            return [item[2].get("_due", idle_until) for item in self.pending]

    # Copy bounded diagnostics without accessing message bodies or waiting for transport.
    def diagnostics(self, mono):
        with self.condition:
            return {
                "scope": "monitor_queue",
                "pending": len(self.pending),
                "rejected": self.rejected,
                "oldest_age_seconds": max(
                    (max(0, mono - item[2].get("_queued_mono", mono)) for item in self.pending),
                    default=0,
                ),
                "failure_count": self.failure_count,
                "attempt_count": self.attempt_count,
                "success_count": self.success_count,
                "terminal_unsent": self.terminal_unsent,
                "last_attempt_at": self.last_attempt_at,
                "last_part_submitted_at": self.last_part_submitted_at,
                "last_unsent_at": self.last_unsent_at,
            }

    # Release batch references under the queue condition.
    @staticmethod
    def clear_batch(group):
        for member in group["records"]:
            for key in ("_batch", "_is_current", "_prepare", "_commit_guard"):
                member.pop(key, None)
        group["records"].clear()

    # Cancel pending test traffic without touching real warnings or the active command.
    def cancel(
        self,
        kind,
        transfer=None,
        pump_only=False,
        notice_key=None,
        batch=None,
        notify=True,
    ):
        discarded = []
        with self.condition:
            keep = []
            for item in self.pending:
                if (
                    item[2].get("kind") == kind
                    and (transfer is None or item[2].get("_partner_transfer") == transfer)
                    and (not pump_only or item[2].get("_pump_notice"))
                    and (notice_key is None or item[2].get("_notice_key") == notice_key)
                    and (batch is None or item[2].get("_batch") is batch)
                ):
                    item[2]["_cancelled"] = True
                    item[2]["status"] = "CANCELLED"
                    group = item[2].get("_batch")
                    if group and all(group is not other for other in discarded):
                        discarded.append(group)
                else:
                    keep.append(item)
            self.pending = keep
            if (
                not pump_only
                and self.active_record
                and self.active_record.get("kind") == kind
                and (transfer is None or self.active_record.get("_partner_transfer") == transfer)
                and (notice_key is None or self.active_record.get("_notice_key") == notice_key)
                and (batch is None or self.active_record.get("_batch") is batch)
            ):
                self.active_record["_cancelled"] = True

            for group in discarded:
                self.clear_batch(group)

        if notify:
            for group in discarded:
                if group.get("on_discard"):
                    group["on_discard"]()

    # Retire operational frames of a previous relationship, preserving management messages.
    def retire_relationship(self, generation):
        with self.condition:
            for _, _, record in self.pending:
                if record.get("_relationship_generation") == generation:
                    record["_cancelled"] = True
                    record["status"] = "CANCELLED"
            self.pending = [item for item in self.pending if not item[2].get("_cancelled")]
            if (
                self.active_record
                and self.active_record.get("_relationship_generation") == generation
            ):
                self.active_record["_cancelled"] = True

    def retire(self):
        """Discard ordinary queued traffic before erasing the installation."""
        with self.condition:
            for _, _, record in self.pending:
                if not record.get("_maintenance"):
                    record["_cancelled"] = True
                    record["status"] = "CANCELLED"
                    group = record.get("_batch")
                    if group:
                        self.clear_batch(group)
            self.pending = [item for item in self.pending if item[2].get("_maintenance")]
            if self.active_record and not self.active_record.get("_maintenance"):
                self.active_record["_cancelled"] = True

    # Process queued work until shutdown is requested.
    def run(self, send, state_lock, stop):
        while not stop.is_set():
            if not self.send_one(send, state_lock):
                with self.condition:
                    self.condition.wait(timeout=0.2)


class Incoming:
    """Short transport handoff; command processing happens on a shared worker.

    submit() returns immediately with a Future. A router hook should hand off
    through a local endpoint and exit; the browser may wait briefly for command
    acceptance. Neither transport executes subscription policy itself.
    """

    # Create the bounded incoming command queue.
    def __init__(self, process, capacity=100, *, installation=None):
        self.process = process
        self.installation = installation
        self.pending = Queue(maxsize=capacity)
        self.admission_lock = threading.Lock()
        self.accepting = True
        self.drained = False
        self.failure_lock = threading.Lock()
        self.failures = 0
        self.rejected = 0

    # Report aggregate processing failures without retaining messages or exception text.
    def failure_status(self):
        with self.failure_lock:
            return {
                "count": self.failures,
                "last_category": "handler_exception" if self.failures else None,
            }

    # Validate and enqueue one incoming message.
    def submit(self, sender, message):
        if (
            not isinstance(sender, str)
            or not isinstance(message, str)
            or len(message.encode("utf-8")) > 1600
        ):
            raise ValueError("Invalid incoming SMS")
        # Capture before admission so shutdown never waits on engine state under this lock.
        origin = self.installation() if self.installation else None
        future = Future()
        with self.admission_lock:
            if not self.accepting:
                raise ValueError("Monitor is stopping")
            try:
                self.pending.put_nowait((sender, message, future, origin))
            except Full:
                with self.failure_lock:
                    self.rejected += 1
                raise ValueError("Incoming SMS queue is full") from None
        return future

    # Fence every producer before testing whether the accepted work is drained.
    def close_admission(self):
        with self.admission_lock:
            self.accepting = False

    # Process one queued incoming message and return its result.
    @monitored(RECEIVE)
    def process_one(self, timeout=0):
        try:
            sender, message, future, origin = self.pending.get(timeout=timeout)
        except Empty:
            return False
        if not future.set_running_or_notify_cancel():
            return True
        try:
            result = (
                self.process(sender, message)
                if origin is None
                else self.process(sender, message, origin)
            )
        except Exception as exc:
            with self.failure_lock:
                self.failures = min(self.failures + 1, 2**63 - 1)
            future.set_exception(exc)
        else:
            future.set_result(result)
        return True

    # During shutdown finish admitted commands within the service's join budget.
    def run(self, stop):
        while not stop.is_set():
            self.process_one(timeout=0.2)
        self.close_admission()
        while self.process_one():
            pass
        self.drained = True
