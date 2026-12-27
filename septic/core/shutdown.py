"""Signal-safe stop requests and the nested shutdown time budget.

A Python signal handler runs on the main thread between bytecodes, possibly
while that thread holds the internal lock of the Event it is waiting on.
Calling Event.set() from the handler can then wait forever for a lock its own
thread holds. SignalStop handlers therefore only assign a flag; ordinary code
forwards the request to the Event the next time anything checks or waits.

The budgets nest so each waiter outlasts the one it waits for:
monitor worker shutdown < supervisor child wait < service stop wait.
"""

import signal
import threading
from time import monotonic as _monotonic

# core.monitor_service: worker joins and listener closes after a stop request.
MONITOR_SHUTDOWN_SECONDS = 10
# Margin for the final counter checkpoint and status publication.
MONITOR_FINAL_WRITE_SECONDS = 4
# Let an in-flight native acquisition finish its RTU request.
MONITOR_READER_STOP_SECONDS = 5
# core.service_control: supervisor wait after SIGTERM before SIGKILL.
CHILD_STOP_SECONDS = (
    MONITOR_READER_STOP_SECONDS + MONITOR_SHUTDOWN_SECONDS + MONITOR_FINAL_WRITE_SECONDS + 1
)
# Supervisor loop period and the bounded reap of leftover monitor commands.
SUPERVISOR_POLL_SECONDS = 1
REAP_SECONDS = 2
# A firmware watchdog command includes its two-second timeout and one-second spacing.
WATCHDOG_CONTROL_SECONDS = 3
# core.service_control.stop_service: wait for the supervisor to finish.
STOP_SERVICE_SECONDS = (
    SUPERVISOR_POLL_SECONDS + CHILD_STOP_SECONDS + REAP_SECONDS + 3 * WATCHDOG_CONTROL_SECONDS + 3
)

# A failed command cleanup bars new launches until the owning supervisor has reaped its children.
command_cleanup_failed = threading.Event()


class CommandCleanupError(RuntimeError):
    """The command group could not be stopped or its leader reaped within the cleanup budget."""


class SignalStop:
    """Event-compatible stop request that SIGINT and SIGTERM may set safely."""

    def __init__(self, slice_seconds=0.2):
        self._event = threading.Event()
        self._request_lock = threading.Lock()
        self._requested_at = None
        self._signalled = False
        self._slice = slice_seconds

    # Register handlers; call from the main thread before starting workers.
    def install(self, signals=(signal.SIGINT, signal.SIGTERM)):
        for sig in signals:
            signal.signal(sig, self._handle)
        return self

    # Assign only: no locks, I/O or calls that could wait on the interrupted thread.
    def _handle(self, signum, frame):
        self._signalled = True

    @property
    def signalled(self):
        return self._signalled

    # Give shutdown phases one real-time origin.
    @property
    def requested_at(self):
        return self._requested_at

    # Forward a handler request from ordinary code on any thread.
    def is_set(self):
        if self._signalled and not self._event.is_set():
            self.set()
        return self._event.is_set()

    # Record the first stop observed in ordinary code, never from a signal handler.
    def set(self):
        with self._request_lock:
            if self._requested_at is None:
                self._requested_at = _monotonic()
                self._event.set()

    # Wait in short slices so a handler request is noticed without a wake-up call.
    def wait(self, timeout=None):
        end = None if timeout is None else _monotonic() + timeout
        while not self.is_set():
            remaining = self._slice if end is None else min(self._slice, end - _monotonic())
            if remaining <= 0:
                break
            self._event.wait(remaining)
        return self.is_set()
