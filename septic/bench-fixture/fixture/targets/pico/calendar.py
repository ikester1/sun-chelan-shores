"""Keep local calendar corrections separate from monotonic experiment time."""

import json
import struct
import time

from fixture.core.session import intervals
from fixture.targets.pico.adapter import data_file

MONDAY = 1767592800  # 2026-01-05 06:00 on the local household schedule.
EPOCH = 946684800 if time.gmtime(0)[0] == 2000 else 0
DAYS = "Mon Tue Wed Thu Fri Sat Sun".split()
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def rules_for(name):
    """Use only names from the package index, never a network-supplied file path."""
    with open("zones.txt") as index:
        for line in index:
            zone, offset = line.split()
            if name == zone:
                with open("rules.txt") as rules:
                    rules.seek(int(offset))
                    return json.loads(rules.readline())
    raise ValueError("Unknown time zone")


def align(run, local):
    """Discard missed household activity without touching tank, holds or dose timers."""
    day, skip = divmod((local - MONDAY) % (112 * 86400), 86400)
    with open(data_file(run.station.name, "days.bin"), "rb") as index:
        index.seek(8 * day)
        pos, offset = struct.unpack("<II", index.read(8))
    run.stream.seek(pos)
    stream = intervals(run.stream)
    skip += offset
    duration, rate = next(stream)
    while skip >= duration:
        skip -= duration
        duration, rate = next(stream)
    session = run.session
    session.intervals, session.rate = stream, rate
    session.boundary = session.station.second + duration - skip


class Calendar:
    """Resolve local deadlines once. Never reschedule accepted work on a clock change."""

    def __init__(self):
        """Use the same provisional Monday morning as the development bundle."""
        self.zone = ""
        self.rules = [[0, 0, "provisional"]]
        self.origin = MONDAY
        self.synced = False
        self.last = None

    def correct(self, now, utc, name):
        """Check coverage before committing an internet or workstation time sample."""
        if type(utc) is not int or not 1735689600 <= utc < 2145916800:
            raise ValueError("Time outside packaged calendar")
        if name != self.zone or not self.synced:
            self.rules = rules_for(name)
        self.zone = name
        self.origin = utc - now
        self.synced = True
        self.last = now

    def rule(self, utc):
        """Find the most recent transition, including both sides of a repeated hour."""
        for i in range(len(self.rules) - 1, -1, -1):
            if self.rules[i][0] <= utc:
                return self.rules[i]
        return self.rules[0]

    def at(self, now, value):
        """Skip spring gaps and take the next occurrence during an autumn fold."""
        if not self.synced:
            raise ValueError("Wait for the simulation clock or choose After.")
        utc = self.origin + now
        midnight = (utc + self.rule(utc)[1]) // 86400 * 86400
        offsets = set(r[1] for r in self.rules)
        for day in range(3):
            options = []
            for offset in offsets:
                candidate = midnight + day * 86400 + value - offset
                if candidate > utc and self.rule(candidate)[1] == offset:
                    options.append(candidate)
            if options:
                return min(options) - self.origin
        raise ValueError("Choose a later simulation time.")

    def display(self, now):
        """Return a local weekday and clock on either MicroPython epoch."""
        utc = self.origin + now
        _, offset, abbr = self.rule(utc)
        y, m, d, h, minute, s, w = time.gmtime(utc + offset - EPOCH)[:7]
        date = "%s, %s %d, %d" % (DAYS[w], MONTHS[m - 1], d, y)
        clock = "%d:%02d:%02d %s %s" % (h % 12 or 12, minute, s, "PM" if h >= 12 else "AM", abbr)
        return date, clock
