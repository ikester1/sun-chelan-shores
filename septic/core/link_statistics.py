"""Thirty daily RAM buckets for peer-frame integrity; not a message archive."""

from datetime import datetime, timedelta
import threading
from zoneinfo import ZoneInfo


class LinkStatistics:
    # Bind statistics to the normal target clock and station calendar.
    def __init__(self, clock, timezone):
        self.clock = clock
        self.zone = ZoneInfo(timezone)
        self.days = {}
        self.day = None
        self.last_corrupt = None
        self.lock = threading.RLock()

    # Expire old calendar days and reset ambiguous counts after a backwards clock change.
    def prune(self):
        today = datetime.fromtimestamp(self.clock.time(), self.zone).date()
        if self.day is not None and today < self.day:
            self.days.clear()
        self.day = today
        cutoff = today - timedelta(days=29)
        self.days = {day: counts for day, counts in self.days.items() if cutoff <= day <= today}
        return today

    # Count a classified peer text without creating files or background work.
    def receive(self, corrupt=False, count=1):
        with self.lock:
            today = self.prune()
            bucket = self.days.setdefault(today, [0, 0])
            bucket[1 if corrupt else 0] += count
            if corrupt:
                self.last_corrupt = self.clock.monotonic()

    # Derive overlapping today/week/month totals from the same bounded buckets.
    def snapshot(self):
        with self.lock:
            today = self.prune()
            result = {}
            for label, length in (("today", 1), ("7 days", 7), ("30 days", 30)):
                counts = [v for day, v in self.days.items() if (today - day).days < length]
                good = sum(v[0] for v in counts)
                corrupt = sum(v[1] for v in counts)
                result[label] = {"good": good, "corrupt": corrupt, "received": good + corrupt}
            return result

    # Send bounded numeric window counts, without descriptive wire overhead.
    def wire_counts(self):
        return [[v["received"], v["corrupt"]] for v in self.snapshot().values()]

    # Use the same quiet presentation for local and cached peer statistics.
    def lines(self, source=None):
        return integrity_lines(self.wire_counts(), source)


# Validate optional remote counts and present sample sizes without zero-division.
from core.sms_text import integrity_lines as integrity_lines
