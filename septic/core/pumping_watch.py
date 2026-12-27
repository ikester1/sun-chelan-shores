"""Bounded observed-signal checks for sustained abnormal pumping, without hydraulic inference."""

from collections import deque


EXTRA_PUMPING = ("lag_float", "lag_check")


def below_lag(inputs: dict, sand: bool) -> bool:
    """Only powered, untimed demand signals count toward either clearance interval."""
    return (
        inputs.get("control_power_ok") is True
        and inputs.get("auto_supply") is True
        and inputs.get("high_water") is False
        and inputs.get("lag_output" if sand else "s2_request") is False
        and (not sand or inputs.get("redundant_off_float") is True)
    )


def normal_water_level(inputs, sand=False):
    """Full clearance also needs Stop evidence. Lakeside exposes only the held demand."""
    return (
        below_lag(inputs, sand)
        and inputs.get("lead_request") is False
        and (not sand or inputs.get("stop_supply") is False)
    )


class CyclingWatch:
    # Keep only observed start times. The engine lock owns both pumps and their quiet periods.
    def __init__(self):
        self.reset()

    # An interruption breaks both the count and evidence of recovery.
    def reset(self):
        self.starts = [deque(maxlen=50), deque(maxlen=50)]
        self.quiet_since = [None, None]

    # Use the same current edges as the lifetime meters, even during a continuous request.
    def start(self, index, mono):
        self.starts[index].append(mono)

    def quiet_for_review(self, levels: list, mono: float) -> bool:
        """Require one observed ten-minute break on every flagged motor. Keep both rolling counts."""
        for i, level in enumerate(levels):
            if not level:
                continue
            since = self.quiet_since[i]
            if since is None or mono - since < 600:
                return False
            if self.starts[i] and mono - self.starts[i][-1] < 600:
                return False
        return any(levels)

    # One evidence code per pump (0 normal, 1 rapid, 2 daily). A restored warning
    # needs a fresh quiet interval, since no monotonic timestamps survive a reboot.
    def observe(self, mono, previous):
        levels = list(previous or (0, 0))
        for i, times in enumerate(self.starts):
            if times and times[-1] == mono:
                if len(times) == 50 and mono - times[0] <= 86400:
                    levels[i] = 2
                    self.quiet_since[i] = mono
                elif len(times) >= 4 and mono - times[-4] <= 600:
                    levels[i] = max(levels[i], 1)
                    self.quiet_since[i] = mono
            if levels[i]:
                if self.quiet_since[i] is None:
                    self.quiet_since[i] = mono
                elif mono - self.quiet_since[i] >= (3600 if levels[i] == 1 else 86400):
                    levels[i] = 0
        return levels


class PumpingWatch:
    # Retain only continuous demand and a single-pump activity streak in RAM.
    def __init__(self):
        self.reset()

    # Discard unobserved history after acquisition gaps, inspection or a mode change.
    def reset(self):
        self.demand_since = None
        self.lag_since = None
        self.lag_seen = False
        self.reset_streak()
        self.prior = None

    def reset_streak(self) -> None:
        """Restart the alternation watch without losing demand time or counting a false start."""
        self.pump = None
        self.pump_since = None
        self.starts = 0

    # An OFF declaration explains unequal duty, but cannot explain away sustained demand.
    def observe(self, x, mono, config):
        modes = config["panel"]["pump_modes"]
        policy = config.get("pumping_watch", {})
        sand = config.get("panel_profile") == "sand_filter"
        demand = x["lead_request"]
        lag = x["lag_output"] if sand else x["s2_request"]
        off = sum(mode == "off" for mode in modes.values())
        if demand:
            if self.demand_since is None:
                self.demand_since = mono
            self.lag_seen |= lag
        else:
            self.demand_since = None
            self.lag_seen = False
        if lag:
            if self.lag_since is None:
                self.lag_since = mono
        else:
            self.lag_since = None
        running = [i for i, p in enumerate(("pump1", "pump2")) if x[p + "_running"]]
        if len(running) == 2 or off or any(mode != "auto" for mode in modes.values()):
            self.reset_streak()
        elif len(running) == 1:
            number = running[0]
            if self.pump != number:
                self.pump = number
                self.pump_since = mono
                self.starts = 0
            if self.prior is not None and not self.prior[number]:
                self.starts += 1
        self.prior = tuple(x[p + "_running"] for p in ("pump1", "pump2"))
        if (
            off < 2
            and demand
            and self.demand_since is not None
            and mono - self.demand_since >= policy.get("demand_seconds", 86400)
        ):
            return {"kind": 0, "seconds": mono - self.demand_since, "lag": self.lag_seen}
        if (
            not off
            and self.starts >= policy.get("same_pump_starts", 8)
            and self.pump_since is not None
            and mono - self.pump_since >= policy.get("same_pump_seconds", 21600)
        ):
            return {"kind": 2, "seconds": mono - self.pump_since, "pump": self.pump + 1}
        return None


# Reconstruct plumber-useful observations locally from compact evidence, without asserting a diagnosis.
from core.sms_text import recovery_reason as recovery_reason


def missed_start(inputs: dict, choices: list) -> bool:
    """A powered request has fewer responses than any permitted pump selection."""
    actual = [inputs.get(key) for key in ("pump1_running", "pump2_running")]
    return bool(
        choices
        and inputs.get("control_power_ok")
        and inputs.get("auto_supply")
        and (inputs.get("s1_request") or inputs.get("s2_request"))
        and None not in actual
        and actual.count(True) < min(map(sum, choices))
    )


class PumpConcern:
    """RAM-only per-pump evidence; an idle timer phase never establishes recovery."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.required = 0
        self.need_start = 0
        self.need_stop = 0
        self.interrupt()
        self.update_pending = False

    def responding(self) -> int:
        """Report progress only after every suspect path has answered a valid request."""
        return self.required if self.responses & self.required == self.required else 0

    def interrupt(self):
        # Keep the concern, discard evidence that cannot bridge an observation gap.
        self.started = 0
        self.stopped = 0
        self.responses = 0
        self.water = 0
        self.last_active = 0

    def require_available(self, config):
        self.required |= sum(
            1 << i
            for i, p in enumerate(("pump1", "pump2"))
            if config["panel"]["pump_modes"][p] != "off"
        )
        # The original discrepancy is unknown after a restart.
        self.need_start |= self.required

    def raise_concern(self, x, choices, config):
        # Only a new missed-start warning earns an update. Never rearm it on a repeat.
        self.update_pending = (not self.required or self.update_pending) and missed_start(
            x, choices
        )
        missing = sum(
            1 << i
            for i, p in enumerate(("pump1", "pump2"))
            if not x[p + "_running"] and all(pair[i] for pair in choices)
        )
        unexpected = sum(
            1 << i
            for i, p in enumerate(("pump1", "pump2"))
            if x[p + "_running"] and not any(pair[i] for pair in choices)
        )
        suspect = missing | unexpected
        if not suspect:
            suspect = sum(
                1 << i
                for i, p in enumerate(("pump1", "pump2"))
                if config["panel"]["pump_modes"][p] != "off"
            )
        self.required |= suspect
        if "off" in config["panel"]["pump_modes"].values():
            # A prior successful dose cannot resolve a later fault with the other motor OFF.
            self.interrupt()
        # Neither motor can be named when one was requested and both or neither ran.
        if not (missing or unexpected):
            if x["pump1_running"] or x["pump2_running"]:
                unexpected = suspect
            else:
                missing = suspect
        self.need_start |= missing
        self.need_stop |= unexpected
        self.started &= ~suspect
        self.stopped &= ~suspect
        # A renewed bad response invalidates that path's prior recovery evidence.
        self.responses &= ~suspect
        self.water &= ~suspect

    def review_missing(self) -> tuple[int, int]:
        """Require actual starts after missed calls and stops after unexpected operation."""
        return self.need_start & ~self.started, self.need_stop & ~self.stopped

    def observe(self, x, choices, config, prior):
        actual = tuple(x[p + "_running"] for p in ("pump1", "pump2"))
        supplied = x["control_power_ok"] and x["auto_supply"]
        request = x["s1_request"] or x["s2_request"]
        valid = supplied and request and list(actual) in choices
        bits = sum(1 << i for i, on in enumerate(actual) if on)
        if valid:
            self.responses |= bits
            if prior:
                for i in range(2):
                    if actual[i] and not prior["pump%d_running" % (i + 1)]:
                        self.started |= 1 << i
        if supplied and list(actual) in choices:
            self.stopped |= self.need_stop & ~bits
        # A float can release the contactor in the same sample in which water falls.
        # Attribute that edge to the immediately preceding qualified exclusive path;
        # timer edges alone never count, and current on the other pump invalidates attribution.
        if supplied and prior and self.last_active in (1, 2) and bits in (0, self.last_active):
            keys = (
                ("high_water", "lag_output", "lead_request")
                if config.get("panel_profile") == "sand_filter"
                else ("high_water", "s2_request", "lead_request")
            )
            if any(prior.get(k) is True and x.get(k) is False for k in keys):
                self.water |= self.last_active
        self.last_active = bits if valid else 0
        return self._recovered(x, config, bits)

    def _recovered(self, x: dict, config: dict, bits: int) -> bool:
        """An OFF declaration alone cannot establish that the remaining pump is keeping up."""
        modes = config["panel"]["pump_modes"]
        needed = self.required
        if "off" in modes.values():
            needed = sum(1 << i for i, p in enumerate(("pump1", "pump2")) if modes[p] == "auto")
            if bits & ~needed or not normal_water_level(
                x, config.get("panel_profile") == "sand_filter"
            ):
                return False
        return bool(self.required and needed and self.responses & self.water & needed == needed)

    def snapshot(self):
        return {
            "suspect_mask": self.required,
            "response_mask": self.responses,
            "falling_water_mask": self.water,
        }


class StopAnchoredWatch:
    """Bounded volatile maintenance evidence; current alone never proves flow."""

    # One bounded same-finisher streak and two fixed recovery counts; no history.
    def __init__(self):
        self.warned = [False, False]
        self.interrupt()

    # A gap discards incomplete and pre-warning evidence, retaining unresolved warnings.
    def interrupt(self):
        self.prior = None
        self.at = None
        self.armed = False
        self.episode = None
        self.reset_suspicion()
        self.repaired = [0, 0]

    # Any contradictory or incomplete drawdown discards the entire suspicion streak.
    def reset_suspicion(self):
        self.suspect = None
        self.suspect_since = None
        self.drawdowns = 0
        self.long_drawdowns = 0

    # Observe a complete supplied latch episode, accumulating every exclusive primary call.
    def observe(self, x, mono, config, active=()):
        self.warned = [("maintenance_pump%d" % (i + 1)) in active for i in range(2)]
        modes = config["panel"]["pump_modes"]
        sand = config.get("panel_profile") == "sand_filter"
        valid = (
            x["control_power_ok"]
            and x["auto_supply"]
            and (not sand or x["redundant_off_float"])
            and all(v == "auto" for v in modes.values())
        )
        if not valid:
            self.interrupt()
            return self.warned[:]
        normal = normal_water_level(x, sand)
        on = config["panel"]["timer_on_seconds"]
        if self.prior is not None:
            dt = max(0, mono - self.at)
            old = self.prior
            if self.episode is not None:
                ep = self.episode
                for i in range(2):
                    if old["pump%d_running" % (i + 1)]:
                        ep["on"][i] += dt
                sole = [i for i in range(2) if old["pump%d_running" % (i + 1)]]
                primary = sole[0] if len(sole) == 1 and old["s1_request"] else None
                if primary is not None:
                    if ep["call_pump"] != primary:
                        ep["call_seconds"] = 0
                    ep["call_pump"] = primary
                    ep["call_seconds"] += dt
                if (
                    primary is None
                    or not x["s1_request"]
                    or not x["pump%d_running" % (primary + 1)]
                ):
                    if ep["call_pump"] is not None and ep["call_seconds"] >= on:
                        ep["calls"][ep["call_pump"]] += 1
                    ep["call_pump"] = None
                    ep["call_seconds"] = 0
                if old["lead_request"] and not x["lead_request"]:
                    if normal and len(sole) == 1:
                        self.complete(ep, sole[0], mono, on, sand)
                    else:
                        self.reset_suspicion()
                        self.repaired = [0, 0]
                    self.episode = None
            if self.armed and not old["lead_request"] and x["lead_request"]:
                self.episode = {
                    "on": [0.0, 0.0],
                    "calls": [0, 0],
                    "start": mono,
                    "call_pump": None,
                    "call_seconds": 0.0,
                }
                self.armed = False
        if normal:
            self.armed = True
        self.prior = dict(x)
        self.at = mono
        return self.warned[:]

    # Require sustained, consistent attribution and independently long episodes;
    # similar healthy pumps can alternate many times under continuous household demand.
    def complete(self, ep, finisher, mono, on, sand=False):
        recovery_threshold = (2.5 if sand else 8.5) * on
        long_threshold = (4 if sand else 12) * on
        partner_limit = (1 if sand else 2) * on
        total = sum(ep["on"])
        if any(self.warned):
            for pump, warned in enumerate(self.warned):
                if not warned:
                    continue
                credible = (
                    total < recovery_threshold
                    and ep["on"][pump] > 0
                    and ep["on"][1 - pump] <= partner_limit
                )
                self.repaired[pump] = self.repaired[pump] + 1 if credible else 0
                if self.repaired[pump] >= 2:
                    self.warned[pump] = False
                    self.repaired[pump] = 0
            self.reset_suspicion()
            return
        suspect = 1 - finisher
        qualifies = ep["calls"][suspect] > 0 and ep["on"][finisher] > partner_limit
        if not qualifies:
            self.reset_suspicion()
            return
        if self.suspect != suspect:
            self.reset_suspicion()
            self.suspect = suspect
            self.suspect_since = mono
        self.drawdowns = min(8, self.drawdowns + 1)
        if total >= long_threshold:
            self.long_drawdowns = min(3, self.long_drawdowns + 1)
        if (
            self.drawdowns == 8
            and self.long_drawdowns == 3
            and mono - self.suspect_since >= 7 * 86400
        ):
            self.warned[suspect] = True
            self.repaired[suspect] = 0
            self.reset_suspicion()
