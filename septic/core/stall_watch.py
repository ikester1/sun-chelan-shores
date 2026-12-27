"""Fixed-slot real-time progress deadlines, independent of virtual station clocks."""

from functools import wraps
import threading
import time
from time import monotonic as _real_monotonic

HEALTH_TIMEOUT_SECONDS = 300

NAMES = (
    "monitoring loop",
    "input reader",
    "text sending",
    "incoming requests",
    "diagnostics",
    "administration requests",
    "incoming text hook",
    "communication progress",
    "counter checkpoint",
)
MAIN, READER, SEND, RECEIVE, DIAGNOSTICS, ADMIN_REQUESTS, HOOK_REQUESTS, PROGRESS, CHECKPOINT = (
    range(9)
)


# Bind the standard real monotonic source independently of operational clock substitution.
def real_time():
    return _real_monotonic()


class DeadlineWatch:
    # Each slot has one owner; the inspector reads whole immutable values without application locks.
    def __init__(self, recover, clock=real_time, limit=HEALTH_TIMEOUT_SECONDS, grace=180, period=5):
        import sys

        if (
            sys.implementation.name != "cpython"
            or not getattr(sys, "_is_gil_enabled", lambda: True)()
        ):
            raise RuntimeError("Deadline slots require CPython with the GIL enabled")
        self.clock = clock
        self.limit = limit
        self.grace_until = clock() + grace
        self.period = period
        self.slots = [0.0] * len(NAMES)
        self.presence = [False] * len(NAMES)
        self.recover = recover
        self.closed = False
        self.reason = None
        self.inspected_at = clock()
        self.thread = None
        # A fixed-key CPython dict operation arbitrates close and recovery without a lock.
        self._outcome = {}

    # Set a generous deadline before entering work, including lock acquisition.
    def arm(self, slot):
        self.slots[slot] = self.clock() + self.limit

    # Finish handled success or failure; continuously running workers also renew their presence.
    def finish(self, slot):
        self.slots[slot] = self.clock() + self.limit if self.presence[slot] else 0.0

    # Return an expired fixed slot after startup grace, rereading slots on every pass.
    def expired(self):
        now = self.clock()
        if now < self.grace_until:
            return None
        for index in range(CHECKPOINT):
            deadline = self.slots[index]
            if deadline and now > deadline:
                return NAMES[index]
        return None

    # An isolated checkpoint stall degrades persistence, not live observation.
    @property
    def checkpoint_stalled(self):
        now = self.clock()
        deadline = self.slots[CHECKPOINT]
        return bool(not self.closed and now >= self.grace_until and deadline and now > deadline)

    # Inspect without locks, Events, condition variables or interaction with monitored workers.
    def inspect(self):
        if self.closed:
            return
        self.inspected_at = self.clock()
        reason = self.expired()
        if reason:
            claim = (reason + " stalled",)
            if self._outcome.setdefault("claim", claim) is claim:
                self.reason = claim[0]
                self.recover(self.reason)

    # Run on a daemon independent of application locks; the external supervisor covers process stalls.
    def run(self):
        while not self.closed:
            self.inspect()
            time.sleep(self.period)

    # Start at most one inspector per runtime.
    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, name="deadline-inspector", daemon=True)
            self.thread.start()

    # Return whether orderly shutdown won the one-time claim over a stall recovery.
    def close(self):
        won = self._outcome.setdefault("claim", None) is None
        self.closed = True
        return won


# Instrument common work boundaries without depending on any target or simulated clock.
def monitored(slot):
    # Preserve the wrapped operation and its documentation.
    def decorate(function):
        # Arm before work and clear or renew after a handled outcome.
        @wraps(function)
        def call(self, *args, **kwargs):
            watch = getattr(self, "deadlines", None) or getattr(
                getattr(self, "engine", None), "deadlines", None
            )
            if watch is None:
                return function(self, *args, **kwargs)
            watch.arm(slot)
            try:
                return function(self, *args, **kwargs)
            finally:
                watch.finish(slot)

        return call

    return decorate
