"""Settle station observations before the existing sender or relay sees a message.

The engine lock owns these RAM deadlines. An entry identifies a decision, never
a finished text or a recipient. Alarm detection, LOG and STATUS do not wait.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from core.alert_episodes import pump_warning
from core.sms_queues import Submission
from core.sms_text import HIGH_FELL, PUMPING_PROBLEM_ALARMS

if TYPE_CHECKING:
    from core.monitoring_engine import Engine

WARNING_SECONDS = 30
RECOVERY_SECONDS = 60
NORMAL_LEVEL_SECONDS = 300
WATER = frozenset(("high_water", "lag_float", "lag_check"))
MONITOR = "input_communication_failure"


class Recovery(NamedTuple):
    """One change of advice and the original warning, if still in flight."""

    due: float
    names: list[str]
    attempt: Submission | None


class HouseholdNotifications:
    """At most one pending change per local alarm, regardless of subscriber count."""

    def __init__(self, engine: Engine) -> None:
        """Only the input loop advances these monotonic deadlines."""
        self.engine = engine
        self.warnings: dict[str, float] = {}
        self.submissions: dict[str, Submission] = {}
        self.recoveries: dict[str, Recovery] = {}
        self.falling: float | None = None
        self.release: tuple[float, dict, int] | None = None

    @property
    def water_pending(self) -> bool:
        """Combine pump updates only while a qualified High Water recovery is settling."""
        return "high_water" in self.recoveries and self.water_qualified()

    def water_qualified(self, *, settled: bool = False) -> bool:
        """Read the input loop's uninterrupted normal interval without advancing it."""
        start = self.engine.water_levels.get("normal")
        required = NORMAL_LEVEL_SECONDS + (RECOVERY_SECONDS if settled else 0)
        return start is not None and self.engine.current_mono - start >= required

    def covers(self, name: str) -> bool:
        """Use the same pump cover at detection, settling and reminder time."""
        return self.engine.permission_covers_panel(name) or (
            pump_warning(name) and ("high_water" in self.engine.s["alarms"] or self.water_pending)
        )

    def reset(self) -> None:
        """Do not replay pending announcements after suspension or retirement."""
        e = self.engine
        self.warnings.clear()
        self.submissions.clear()
        for pending in self.recoveries.values():
            e.episodes.close(pending.names)
        self.recoveries.clear()
        self.release = None
        self.falling = None

    def raised(self, name: str, now: float) -> None:
        """A repeated observation cannot extend the first warning's deadline."""
        e = self.engine
        pending = self.recoveries.pop(name, None)
        if (
            pending
            and name not in WATER
            and (pending.attempt is None or pending.attempt.successful)
        ):
            # The original warning is still outstanding. Keep its receipt when
            # the same fault returns before we could announce a recovery.
            e.episodes.resume(name, e.s["alarms"])
            return
        if name == "high_water":
            self.falling = None
        if name in WATER or name == MONITOR:
            e.notice([name], "raise", now)
        elif not e.texts_off:
            self.warnings.setdefault(name, e.current_mono + WARNING_SECONDS)

    def track_submission(self, info: dict) -> None:
        """Bind only this initial warning to its delivery, independently of later episodes."""
        if info["phase"] == "raise":
            outcome = Submission()
            info["outcome"] = outcome
            self.submissions.update(dict.fromkeys(info["names"], outcome))

    def reported(self, name: str, alarm: dict) -> bool:
        """An acknowledged relay or any local submission qualifies a follow-up."""
        attempt = self.submissions.get(name)
        return bool(attempt and attempt.successful) or self.engine.episodes.reported(name, alarm)

    def ended(self, name: str, alarm: dict) -> Submission:
        """A warning that expired before submission needs no household recovery."""
        self.warnings.pop(name, None)
        if name == "high_water":
            self.falling = None
        attempt = self.submissions.pop(name, None) or Submission()
        if self.engine.episodes.reported(name, alarm):
            attempt.successful = True
        return attempt

    def clear(self, names: list[str], now: float, attempt: Submission | None = None) -> None:
        """Keep a single recovery for the related stages of a water warning."""
        e = self.engine
        if e.texts_off or names == [MONITOR]:
            e.notice(names, "clear", now)
        else:
            self.recoveries[names[0]] = Recovery(e.current_mono + RECOVERY_SECONDS, names, attempt)

    def water_fell(self, mono: float) -> None:
        """Allow stricter full recovery to overtake the qualified intermediate change."""
        self.falling = mono + RECOVERY_SECONDS

    def pump_release(self, mono: float) -> None:
        """An automatic single-pump release must still describe the same settings."""
        e = self.engine
        self.release = (
            mono + RECOVERY_SECONDS,
            e.c["panel"]["pump_modes"].copy(),
            sum(e.alarm_generation.values()),
        )

    def poll(self, now: float, mono: float) -> bool:
        """Return whether a falling update already covers this poll's water reminder."""
        if self.warnings:
            self._warnings(now, mono)
        announced = self.falling is not None and mono >= self.falling and self._falling(now)
        if self.recoveries:
            self._recoveries(now, mono)
        if (
            self.release
            and mono >= self.release[0]
            and not self.engine.clearance_pending(full=True)
        ):
            _, modes, generation = self.release
            self.release = None
            e = self.engine
            if (
                generation == sum(e.alarm_generation.values())
                and modes == e.c["panel"]["pump_modes"]
            ):
                e._announce_pump_release(now)
        return announced

    def _warnings(self, now: float, mono: float) -> None:
        """Group simultaneous pump diagnoses. Keep unrelated actions independently deliverable."""
        e = self.engine
        alarms = e.s["alarms"]
        pumps = []
        for name, due in list(self.warnings.items()):
            if name not in alarms or self.covers(name):
                self.warnings.pop(name)
            elif mono >= due:
                if name in PUMPING_PROBLEM_ALARMS:
                    pumps.append(name)
                elif e.notice([name], "raise", now):
                    self.warnings.pop(name)
        if pumps and e.notice(pumps, "raise", now):
            for name in pumps:
                self.warnings.pop(name)

    def _falling(self, now: float) -> bool:
        """Check both stations again before offering a less restrictive instruction."""
        e = self.engine
        if not (e.s["high_water_condition"] or {}).get("relief"):
            self.falling = None
            return False
        if e.clearance_pending(full=False):
            return False
        if e.station_link.active and e.station_link.refresh_notice_peer() is False:
            return False
        if not e.homeowner.falling_allowed(e.snapshot()):
            self.falling = None
            return False
        alarm = e.s["alarms"]["high_water"]
        alarm["evidence"] = [0, 1]
        if not e.notice(["high_water"], "high_fell", now, HIGH_FELL):
            alarm["evidence"] = None
            return False
        self.falling = None
        return True

    def _ready(self, name: str, due: float, mono: float) -> bool:
        """Keep a one-poll hold brief. Confirmed loss requires fresh clearance and settling."""
        e = self.engine
        if mono < due or not e.current_sample_valid or e.clearance_pending(full=True):
            return False
        return name not in WATER or self.water_qualified(settled=True)

    def _recoveries(self, now: float, mono: float) -> None:
        """Drop superseded changes and avoid a bare sensor reassurance during High Water."""
        e = self.engine
        alarms = e.s["alarms"]
        water = WATER.intersection(self.recoveries)
        for name, (due, names, attempt) in list(self.recoveries.items()):
            if attempt and not attempt.successful:
                if not attempt.sending:
                    self.recoveries.pop(name)
                    e.episodes.close(names)
                continue
            covered = ("high_water" in alarms or self.water_pending) and (
                pump_warning(name) or name == "float_sequence"
            )
            if (
                covered
                or any(n in alarms for n in names)
                or (
                    name in PUMPING_PROBLEM_ALARMS
                    and (water or PUMPING_PROBLEM_ALARMS.intersection(alarms))
                )
            ):
                e.episodes.close(names)
            elif not self._ready(name, due, mono):
                continue
            elif name == "high_water":
                if not e._announce_water_recovery(now, mono):
                    continue
            elif not e.notice(names, "clear", now):
                continue
            self.recoveries.pop(name)
