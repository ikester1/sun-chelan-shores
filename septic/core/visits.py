"""One shared plumber appointment. Persist before advertising, even on a duplicate check-in."""

from calendar import month_abbr, month_name
from datetime import date, datetime, time, timedelta
from pathlib import Path
import threading
from zoneinfo import ZoneInfo

from core.durable_records import erase, present, read_pair, write_pair
from core import sms_text as words

ZONE = ZoneInfo("America/Los_Angeles")
SYNTAX = "I couldn't determine the visit date. For example, PLUMBER Nov 3 schedules a visit for November 3."
EMPTY = "No plumber visit is scheduled."


# Resolve a human month and day, including the next leap day.
def appointment(value, now):
    parts = value.lower().split()
    if parts == ["tomorrow"]:
        return (now.date() + timedelta(days=1)).isoformat()
    if parts == ["today"]:
        parts = [month_abbr[now.month].lower(), str(now.day)]
    if len(parts) != 2 or not parts[1].isascii() or not parts[1].isdigit() or len(parts[1]) > 2:
        raise ValueError(SYNTAX)
    month = next(
        (m for m in range(1, 13) if parts[0] in (month_name[m].lower(), month_abbr[m].lower())),
        None,
    )
    if not month:
        raise ValueError(SYNTAX)
    for year in range(now.year, now.year + 9):
        try:
            day = date(year, month, int(parts[1]))
        except ValueError:
            continue
        if day >= now.date():
            if day == now.date() and now.hour >= 20:
                raise ValueError("Today's visit hours have ended.")
            return day.isoformat()
    raise ValueError(SYNTAX)


# Validate the bounded date and logical revision before considering a peer update.
def validate_visit(value):
    if (
        not isinstance(value, list)
        or len(value) != 2
        or type(value[0]) is not int
        or not 0 <= value[0] < 2**62
        or not isinstance(value[1], str)
        or value[1]
        and (
            not value[0]
            or not "1970-01-01" <= value[1] <= "9998-12-31"
            or date.fromisoformat(value[1]).isoformat() != value[1]
        )
    ):
        raise ValueError("Invalid plumber schedule")


# Keep retries from replaying announcements across a restart.
def validate_saved(record):
    validate_visit(record["visit"])
    if type(record["stage"]) is not int or record["stage"] not in range(3):
        raise ValueError("Invalid visit announcement")


# A cancellation wins an exact tie between isolated editors.
def order(visit):
    return visit[0], not visit[1], visit[1]


# Compute each boundary separately so a daylight-saving change never shifts the hours.
def boundaries(day):
    if not day:
        return ()
    visit = date.fromisoformat(day)
    return tuple(
        datetime.combine(visit - timedelta(days=offset), time(hour), ZONE).timestamp()
        for offset, hour in ((1, 18), (0, 5), (0, 9), (0, 20))
    )


class Visits:
    # The writer serializes disk transactions. The engine lock protects published values and peer input.
    def __init__(self, engine):
        self.e = engine
        self.writer = threading.Lock()
        self.path = Path(str(engine.subscriptions.path) + ".plumber.json")
        self.failed = False
        self.reset()
        if present(self.path):
            try:
                saved = read_pair(self.path, validate_saved)[1]
                self.install(saved["visit"], saved["stage"])
            except (OSError, ValueError, KeyError, TypeError, OverflowError):
                self.failed = True

    # Forget the previous installation, including any pending confirmations.
    def reset(self):
        self.install([0, ""], 0)
        self.peer = self.pending = self.reply = None
        self.dirty = False
        self.retry = 0
        self.failed = False

    # Erase both copies when service is retired.
    def retire(self):
        with self.writer:
            erase(self.path)
            with self.e.lock:
                self.reset()

    # Exchange one immutable version and its precomputed local deadlines.
    def install(self, visit, stage):
        self.visit, self.stage, self.times = visit, stage, boundaries(visit[1])

    # Publish a replacement only after the durable write succeeds.
    def save(self, visit, stage):
        write_pair(self.path, {"visit": visit, "stage": stage}, validate_saved)
        with self.e.lock:
            self.install(visit, stage)
            self.failed = False

    # Polling and simulated time compression use exactly the same bounds.
    def active(self, wall):
        times = self.times
        return bool(times and times[1] <= wall < times[3])

    # Wake on the next scheduled change, including a delayed confirmation.
    def deadlines(self, wall, mono):
        return [mono + t - wall for t in self.times if t > wall] + (
            [self.reply[1]] if self.reply and self.reply[1] > mono else []
        )

    # Only the Lift Station announces for a pair. Either station can operate alone.
    def primary(self):
        link = self.e.station_link
        return not link.number or link.role == "lakeside"

    # Confirm only a matching, durably accepted record on the current relationship.
    def confirmed(self):
        link = self.e.station_link
        return not link.number or (link.active and self.peer == self.visit)

    # Read the appointment for protected service and direct inquiries.
    def view(self):
        with self.e.lock:
            wall = self.e.clock.time()
            active = self.active(wall)
            day = self.visit[1] if self.times and wall < self.times[-1] else ""
            message = words.visit_summary(day, active) if day else EMPTY
            if self.failed:
                message = "The plumber schedule could not be saved or recovered. Please check both monitors."
            elif self.e.station_link.number and (day or self.visit[0] and not self.confirmed()):
                message += "\n" + self.confirmation()
            return {
                "date": day,
                "active": active,
                "message": message,
                "confirmed": self.confirmed(),
            }

    # Identify the station still needed for a system-wide claim.
    def confirmation(self):
        if self.confirmed():
            return "Confirmed by both monitors."
        return (
            "Awaiting confirmation from "
            + self.e.station_link.name
            + ". The monitors will keep trying."
        )

    # Process administrator edits under the installation command lock, never from the input poller.
    def command(self, argument, sender=None):
        if not argument:
            return self.view()["message"]
        with self.writer:
            now = self.e.clock.time()
            old, was_active = self.visit[1], self.active(now)
            if argument.upper() == "CANCEL":
                if not old or now >= self.times[-1]:
                    return EMPTY
                day = ""
            else:
                try:
                    day = appointment(argument, datetime.fromtimestamp(now, ZONE))
                except ValueError as exc:
                    return str(exc)
                if day == old:
                    return self.view()["message"]
            with self.e.lock:
                revision = max(int(now * 1000), self.visit[0] + 1, (self.pending or [0])[0] + 1)
            visit = [revision, day]
            try:
                self.change(visit, now)
            except (ValueError, OSError):
                return "Unable to save the plumber schedule. The change has not been confirmed."
            with self.e.lock:
                message = words.visit_change(old, day, was_active, self.active(now))
                if self.e.station_link.number:
                    if sender:
                        self.reply = (sender, self.e.clock.monotonic() + 10, message, visit)
                        return None
                    message += "\n" + self.confirmation()
                return message

    # Stage an authenticated operational exchange. Never wait for flash while holding the engine lock.
    def receive(self, visit):
        self.peer = visit
        if order(visit) > order(self.pending or self.visit):
            self.pending = visit
        if order(visit) < order(self.visit):
            self.dirty = True

    # Cancel obsolete announcements and inform previously notified households of changes.
    def change(self, visit, now):
        old, times, stage = self.visit[1], self.times, self.stage
        announced = stage and times and now < times[-1] and self.primary()
        replacement = boundaries(visit[1])
        stage = 0
        if announced and replacement and now >= replacement[0]:
            stage = 2 if now >= replacement[2] else 1
        self.save(visit, stage)
        with self.e.lock:
            self.dirty = bool(self.e.station_link.number)
            self.reply = None
            self.e.messages.cancel("plumber")
            if announced and old != visit[1]:
                self.announce(
                    words.visit_update(
                        old,
                        visit[1],
                        times[1] <= now,
                        self.active(now),
                        self.confirmed(),
                        self.e.c["system_name"],
                        self.e.station_link.name,
                    ),
                    visit,
                    replacement[-1] if replacement else times[-1],
                )

    # Use the ordinary subscriber queue without the duplicate alarm relay route.
    def announce(self, message, visit, deadline=None):
        self.e.broadcast(
            message,
            kind="plumber",
            heading=words.SHARED_SYSTEM_HEADING,
            is_current=lambda: (
                self.visit == visit and (not deadline or self.e.clock.time() < deadline)
            ),
        )

    # Save delivery stage before queueing so a restart cannot repeat either scheduled notice.
    def due(self, now):
        if not self.times:
            return
        before, start, morning, end = self.times
        if now >= end:
            self.save([self.visit[0] + 1, ""], 0)
            self.dirty = bool(self.e.station_link.number)
            return
        if not self.primary() or now < before:
            return
        stage = 2 if now >= morning else 1
        if stage <= self.stage:
            return
        self.save(self.visit, stage)
        with self.e.lock:
            self.announce(
                words.visit_announcement(
                    self.visit[1], now >= start, self.confirmed(), self.e.c["system_name"]
                ),
                self.visit,
                morning if stage == 1 else end,
            )

    # Reconcile and notify on the existing communications worker.
    def poll(self):
        if not (self.pending or self.times or self.reply or self.dirty):
            return
        with self.writer:
            e, link = self.e, self.e.station_link
            mono, now = e.clock.monotonic(), e.clock.time()
            if e.monitor_setup.out_of_service or mono < self.retry:
                return
            try:
                with e.lock:
                    pending = self.pending
                if pending and order(pending) > order(self.visit):
                    self.change(pending, now)
                with e.lock:
                    if self.pending == pending:
                        self.pending = None
                self.due(now)
            except (OSError, ValueError):
                self.retry, self.failed = mono + 60, True
                return
            with e.lock:
                if self.dirty and link.active:
                    if link.start("status", link.exchange()):
                        self.dirty = False
                if self.reply:
                    recipient, deadline, message, version = self.reply
                    if self.confirmed():
                        self.reply = None
                    elif deadline and mono >= deadline:
                        self.reply = (recipient, 0, message, version)
                    else:
                        return
                    if e.subscriptions.cached_records().get(recipient, {}).get("administrator"):
                        e.sms(
                            now,
                            words.visit_confirmation(
                                message, self.confirmed(), bool(deadline), link.name
                            ),
                            recipient=recipient,
                            heading=words.SHARED_SYSTEM_HEADING,
                            is_current=lambda: (
                                self.visit == version
                                and bool(
                                    e.subscriptions.cached_records()
                                    .get(recipient, {})
                                    .get("administrator")
                                )
                            ),
                        )
