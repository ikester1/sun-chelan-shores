"""Station-local calendar totals for automatic, current-supported requests.

The engine lock owns the live observations. Only the date, coverage and three
small rows (regular count, extra count, extra milliseconds) go to storage.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

REQUESTS = ("s1_request", "s2_request")


# Reject impossible calendar records even when the enclosing checksum is valid.
def validate_activity(value):
    if value is None:
        return
    if (
        not isinstance(value, list)
        or len(value) != 6
        or type(value[0]) is not str
        or date.fromisoformat(value[0]).isoformat() != value[0]
        or type(value[1]) is not int
        or not 0 <= value[1] < 253402300800
        or type(value[2]) is not bool
    ):
        raise ValueError("Invalid pumping calendar")
    prior = [0, 0, 0]
    for row in value[3:]:
        if (
            not isinstance(row, list)
            or len(row) != 3
            or any(
                type(n) is not int or not low <= n <= high
                for n, low, high in zip(row, prior, (10**9, 10**9, 32_000_000_000))
            )
        ):
            raise ValueError("Invalid pumping counts")
        prior = row


# Match automatic calls to measured current without guessing alternator position.
def responses(x, modes):
    regular, extra = x["s1_request"], x["s2_request"]
    if not (regular or extra) or not (x["control_power_ok"] and x["auto_supply"]):
        return False, False
    count = 0
    for pump in ("pump1", "pump2"):
        mode = modes[pump]
        if mode not in ("auto", "off") or (mode == "off" and x[pump + "_running"]):
            return False, False
        count += x[pump + "_running"]
    if "off" in modes.values():
        # In the approved single-pump arrangement only S1 selects the AUTO pump.
        return regular and count == 1, False
    if count != regular + extra:
        return False, False
    return regular, extra


class PumpingActivity:
    # Never restore live requests, last-seen times or in-progress timers.
    def __init__(self, zone, saved=None):
        self.zone = ZoneInfo(zone)
        self.day = date.fromisoformat(saved[0]) if saved else None
        self.since = saved[1] if saved else None
        self.partial = saved[2] if saved else False
        self.rows = [row[:] for row in saved[3:]] if saved else [[0, 0, 0] for _ in range(3)]
        self.interrupt()

    # Forget attribution across missing inputs, pauses and software restarts.
    def interrupt(self):
        self.pending = [False, False]
        self.active = (False, False)
        self.last = [None, None]
        self.running_since = [None, None]
        self.start_seen = [False, False]

    # Provide an independent, compact snapshot to the existing storage worker.
    def record(self):
        if self.day is None:
            return None
        return [self.day.isoformat(), self.since, self.partial, *[row[:] for row in self.rows]]

    # Clear only elapsed periods, once even on the repeated hour at DST end.
    def advance(self, today, now):
        if self.day is None:
            self.since = int(now)
        elif today != self.day:
            if today.year != self.day.year:
                self.rows[2] = [0, 0, 0]
                self.partial = False
            if (today.year, today.month) != (self.day.year, self.day.month):
                self.rows[1] = [0, 0, 0]
            self.rows[0] = [0, 0, 0]
        self.day = today

    # Add only intervals supported by consecutive matching samples.
    def elapsed(self, milliseconds):
        for row in self.rows:
            row[2] += milliseconds

    # Count each witnessed request once, allowing delayed or interrupted feedback.
    def observe(self, previous, x, modes, now, mono, dt):
        local = datetime.fromtimestamp(now, self.zone)
        today = local.date()
        if self.day and today < self.day:
            # A clock correction cannot safely recreate an expired period.
            self.partial = True
            self.interrupt()
            return
        if previous is None:
            self.interrupt()
        active = list(responses(x, modes))
        for index, key in enumerate(REQUESTS):
            if not x[key]:
                self.pending[index] = False
            elif previous is not None and not previous[key]:
                self.pending[index] = True
            if self.pending[index] and active[index]:
                # Do not credit an already-running motor to a new request.
                if not any(x[k] and not previous[k] for k in ("pump1_running", "pump2_running")):
                    active[index] = False
        # Duration needs continuous matching current. Starting with current
        # already present can establish duration but never a new occurrence.
        elapsed = (
            round(mono * 1000) - round((mono - dt) * 1000) if self.active[1] and active[1] else 0
        )
        if elapsed and today != self.day:
            midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
            current = min(elapsed, max(0, round((now - midnight) * 1000)))
            self.elapsed(elapsed - current)
            elapsed = current
        self.advance(today, now)
        if elapsed:
            self.elapsed(elapsed)
        for index, running in enumerate(active):
            if running:
                if not self.active[index]:
                    self.running_since[index] = mono
                    self.start_seen[index] = self.pending[index]
                if self.pending[index]:
                    for row in self.rows:
                        row[index] += 1
                    self.pending[index] = False
                elif previous is None:
                    self.partial = True
                self.last[index] = mono
        self.active = tuple(active)

    # A read cannot roll the actual counters forward or resurrect stale activity.
    def summary(self, now, mono, good):
        today = datetime.fromtimestamp(now, self.zone).date()
        if self.day != today:
            return None
        start = datetime.fromtimestamp(self.since, self.zone)
        return {
            "rows": [row[:] for row in self.rows],
            "since": self.since if start.year == today.year else None,
            "partial": self.partial,
            "active": self.active if good else (False, False),
            "elapsed": [
                max(0, self.last[i] - self.running_since[i]) if running else None
                for i, running in enumerate(self.active)
            ],
            "start_seen": self.start_seen[:],
            "ages": [
                mono - value if good and value is not None and mono >= value else None
                for value in self.last
            ],
        }
