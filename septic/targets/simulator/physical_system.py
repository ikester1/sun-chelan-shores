"""Independent virtual tanks and relay controls; never imports monitor observers."""

import math
import random
from collections import deque
from functools import lru_cache
from targets.simulator.lakeside_r1 import R1Plug
from targets.simulator.virtual_system import Households, flow_gpm, flow_with_factors


# Physical contacts have short names. Monitor signals use the input schema.
SIGNAL_FROM_FLOAT = {
    "high": "high_water",
    "lag": "lag_float",
    "lead": "lead_float",
    "stop": "stop_float",
    "ro": "redundant_off_float",
}
FLOAT_FROM_SIGNAL = {signal: contact for contact, signal in SIGNAL_FROM_FLOAT.items()}

PUMP_OFFSET_FRACTION = 0.05
PUMP_JITTER_FRACTION = 0.02
PUMP_JITTER_PERIOD_MINUTES = 20


# Compact simulator text wraps the common formatter without changing installed messages.
def display_interval(seconds, abbreviated=True, precise=False):
    from core.intervals import format_interval

    text = format_interval(seconds, abbreviated=abbreviated, precise=precise)
    for source, target in (
        ("less than ", "<"),
        ("seconds", "sec"),
        ("second", "sec"),
        ("minutes", "min"),
        ("minute", "min"),
        ("hours", "hr"),
        ("hour", "hr"),
        ("weeks", "wk"),
        ("week", "wk"),
    ):
        text = text.replace(source, target)
    return text


class TankPanel:
    # Start below Stop with known physical relay state and no pump request.
    def __init__(self, settings, prefix):
        self.c = settings
        self.prefix = prefix
        self.rising_heights = {
            key: settings[f"{prefix}_{key}_inches"] for key in ("ro", "stop", "lead", "lag", "high")
        }
        drawdown = settings[f"{prefix}_float_differential_inches"]
        self.falling_heights = {
            key: height - drawdown for key, height in self.rising_heights.items()
        }
        self.water = self.falling_heights["stop"] * settings[prefix + "_gallons_per_inch"]
        self.floats = dict.fromkeys(self.rising_heights, False)
        self.latched = False
        self.origin = None
        self.selected = 0
        self.prior_s1 = False
        self.s1_request = False
        self.s2_request = False
        self.alarm_meter = {"count": 0, "seconds": 0.0, "active": False}
        self.alarm_at = None
        self.powered = True
        self.alternator_mode = "ALTERNATE"
        self.auto_requests = [False, False]
        self.float_ons = {key: 0 for key in self.floats}
        self.float_faults = {}
        self.contacts = dict(self.floats)
        self.modes = [None, None]
        self.alarm_override = None
        self.r1_plug = R1Plug.INSTALLED
        self.high_latched = False
        self.low_latched = False
        self.silenced = False
        self.running = [False, False]
        self.commands = [False, False]
        self.faults = ["healthy", "healthy"]
        self.blockages = [0, 0]
        self.lag_origin = None
        self.runtime = [0.0, 0.0]
        self.meter_at = None
        self.overflow = 0.0
        self.pumped = 0.0
        self.starts = [0, 0]
        self.zone = 0
        self.valve_stuck = False
        self.was_running = False
        self.evaluate(0)

    @property
    def r1_feed(self):
        return self.powered and self.r1_plug.closes((6, 8))

    # Meter energized contactors, then apply narrow-angle floats and physical panel logic.
    def evaluate(self, wall):
        if self.meter_at is not None:
            for i, on in enumerate(self.commands):
                if on:
                    self.runtime[i] += max(0, wall - self.meter_at)
        self.meter_at = wall
        level = self.water / self.c[self.prefix + "_gallons_per_inch"]
        for key, active in self.floats.items():
            self.floats[key] = (
                level > self.falling_heights[key] if active else level >= self.rising_heights[key]
            )
        f = dict(self.floats)
        for key, (forced, prior) in list(getattr(self, "overrides", {}).items()):
            name = FLOAT_FROM_SIGNAL.get(key)
            if name is None:
                continue
            if f[name] != prior:
                del self.overrides[key]
            else:
                f[name] = forced
        f.update({k: v for k, v in self.float_faults.items() if v is not None})
        for key, on in f.items():
            if on and not self.contacts[key]:
                self.float_ons[key] += 1
        self.contacts = f
        if not self.powered or (self.prefix == "lake" and not self.r1_feed):
            self.running = [False, False]
            self.commands = [False, False]
            self.auto_requests = [False, False]
            self.selected = 0
            self.latched = False
            self.origin = None
            self.prior_s1 = False
            self.lag_origin = None
            self.s1_request = False
            self.s2_request = False
            self.was_running = False
            self.measure_alarm(wall)
            return
        gate = f["ro"] if self.prefix == "lake" else f["ro"] or f["high"]
        if not gate or not f["stop"]:
            self.latched = False
            self.origin = None
        elif f["lead"] and not self.latched:
            self.latched = True
            self.origin = wall
        on = self.c[self.prefix + "_on_seconds"]
        off = self.c[self.prefix + "_off_seconds"]
        age = 0 if self.origin is None else (wall - self.origin) % (on + off)
        s1 = gate and self.latched and age < on
        if self.prefix == "lake":
            s2 = gate and f["stop"] and f["lag"]
        else:
            enabled = gate and f["stop"] and f["lag"] and not s1
            if not enabled:
                self.lag_origin = None
            elif self.lag_origin is None:
                self.lag_origin = wall
            lag_age = 0 if self.lag_origin is None else wall - self.lag_origin
            s2 = (
                enabled
                and self.c["sand_lag_delay_seconds"]
                <= lag_age
                < self.c["sand_lag_delay_seconds"] + self.c["sand_lag_shot_seconds"]
            )
        self.s1_request = bool(s1)
        self.s2_request = bool(s2)
        # The physical alternator changes selection at the falling S1 edge.
        if self.prior_s1 and not s1 and self.alternator_mode == "ALTERNATE":
            self.selected = 1 - self.selected
        if self.alternator_mode in ("A", "B"):
            self.selected = 0 if self.alternator_mode == "A" else 1
        self.prior_s1 = s1
        running = [False, False]
        running[self.selected] = bool(s1)
        running[1 - self.selected] = bool(s2)
        self.auto_requests = running[:]
        modes = [
            self.modes[i] or (self.faults[i] if self.faults[i] in ("hand", "off") else "auto")
            for i in range(2)
        ]
        running = [
            False
            if modes[i] == "off"
            else (gate if self.prefix == "lake" else True)
            if modes[i] == "hand"
            else value
            for i, value in enumerate(running)
        ]
        for i, value in enumerate(running):
            if value and not self.commands[i]:
                self.starts[i] += 1
        self.commands = running[:]
        running = [
            value and self.faults[i] not in ("no_start", "off") for i, value in enumerate(running)
        ]
        self.running = running
        if any(running) and not self.was_running:
            self.zone = max(1, self.zone) if self.valve_stuck else (self.zone % 4) + 1
        self.was_running = any(running)
        self.measure_alarm(wall)

    # Operate the separate Lakeside enclosure, never the monitor or pump controller.
    def alarm_action(self, action):
        if self.prefix != "lake":
            raise ValueError("No Sand Filter alarm enclosure")
        if action == "reset":
            self.high_latched = self.r1_feed and self.contacts["high"]
            self.low_latched = self.r1_feed and not self.contacts["ro"]
        elif action == "silence":
            self.silenced = bool(self.powered and self.inputs()["panel_alarm"])
        else:
            raise ValueError("Choose reset or silence")

    # Expose actual enclosure indications separately from the raw common alarm pickoff.
    def alarm_box(self):
        common = self.powered and self.inputs().get("panel_alarm", False)
        return {
            "high": self.high_latched,
            "low": self.low_latched,
            "horn": bool(common and not self.silenced),
            "silenced": self.silenced,
        }

    # Meter actual panel alarm edges/duration independently of monitor availability.
    def measure_alarm(self, wall):
        if self.prefix == "lake":
            self.high_latched = self.powered and (
                self.r1_feed and self.contacts["high"] or self.high_latched
            )
            self.low_latched = self.powered and (
                self.r1_feed and not self.contacts["ro"] or self.low_latched
            )
            if not self.powered or not self.inputs()["panel_alarm"]:
                self.silenced = False
        meter = self.alarm_meter
        if self.alarm_at is not None and meter["active"]:
            meter["seconds"] += max(0, wall - self.alarm_at)
        active = self.inputs().get("panel_alarm", self.powered and self.contacts["high"])
        if active and not meter["active"]:
            meter["count"] += 1
        meter["active"] = active
        self.alarm_at = wall

    # Describe physical relay requests and timer phase independently of motor feedback.
    def sequence(self, wall):
        remaining = None
        if not self.powered:
            phase = "Power OFF"
        elif self.prefix == "lake" and not self.r1_feed:
            phase = "R1 feed OFF"
        elif (
            self.prefix == "sand"
            and self.lag_origin is not None
            and wall - self.lag_origin < self.c["sand_lag_delay_seconds"]
        ):
            phase = "Lag Delay"
            remaining = self.c["sand_lag_delay_seconds"] - (wall - self.lag_origin)
        elif self.latched and self.origin is not None:
            on = self.c[self.prefix + "_on_seconds"]
            off = self.c[self.prefix + "_off_seconds"]
            age = (wall - self.origin) % (on + off)
            phase = "Dosing" if age < on else "Dose Pause"
            remaining = (on if age < on else on + off) - age
        else:
            phase = "Idle"
        if self.powered and all(self.auto_requests):
            phase = "Both"
        elif (
            self.powered
            and self.prefix == "sand"
            and self.lag_origin is not None
            and self.auto_requests[1 - self.selected]
        ):
            phase = "Lag Run"
            remaining = (
                self.c["sand_lag_delay_seconds"]
                + self.c["sand_lag_shot_seconds"]
                - (wall - self.lag_origin)
            )
        elif self.powered and self.auto_requests[1 - self.selected]:
            phase = "Lag"
        return {
            "remaining_text": "" if remaining is None else display_interval(max(0, remaining)),
            "phase": phase,
            "remaining": None if remaining is None else max(0, round(remaining)),
            "requests": self.commands[:],
            "automatic_requests": self.auto_requests[:],
            "alternator_selected": self.selected,
            "powered": self.powered,
            "alternator_mode": self.alternator_mode,
        }

    # Retain excess explicitly instead of silently destroying volume above tank capacity.
    def contain(self):
        capacity = self.c[self.prefix + "_depth_inches"] * self.c[self.prefix + "_gallons_per_inch"]
        excess = max(0, self.water - capacity)
        self.overflow += excess
        self.water -= excess

    # Current switches see energized motors even with blocked flow. Panel meters still follow commands.
    def inputs(self):
        from core.panel_inputs import names_for

        sand = self.prefix == "sand"
        if not self.powered:
            return dict.fromkeys(
                names_for({"panel_profile": "sand_filter" if sand else "lakeside"}), False
            )
        if not sand and not self.r1_feed:
            readings = dict.fromkeys(names_for(), False)
            readings["control_power_ok"] = True
            return readings
        f = self.contacts
        common = dict(
            high_water=f["high"],
            control_power_ok=True,
            lead_request=self.latched,
            s1_request=self.s1_request,
            s2_request=self.s2_request,
            pump1_running=self.running[0],
            pump2_running=self.running[1],
        )
        if not sand:
            return {
                **common,
                "auto_supply": f["ro"],
                "panel_alarm": (f["high"] or not f["ro"])
                if self.alarm_override is None
                else self.alarm_override,
            }
        supply = (f["ro"] or f["high"]) and f["stop"]
        return {
            **common,
            "redundant_off_float": f["ro"],
            "auto_supply": f["ro"] or f["high"],
            "stop_supply": supply,
            "lag_output": supply and f["lag"],
        }


class TransportPipe:
    # Begin with a full checked line; only the upper half can drain through the assumed leak.
    def __init__(self, settings):
        self.capacity = (
            math.pi
            * (settings["lake_pipe_id_inches"] / 12) ** 2
            / 4
            * settings["lake_pipe_feet"]
            * 7.48052
        )
        self.minimum = self.capacity * settings.get("lake_leak_position", 50) / 100
        self.water = self.capacity
        self.leaked = 0.0
        self.delivered = 0.0
        self.rate = (
            0.0
            if not settings["lake_rise_feet"]
            else self.capacity
            / (settings["lake_rise_feet"] * 12)
            * settings.get("lake_leak_inches_day", 120)
            / 86400
        )

    # Continuously leak above the midpoint and replenish missing pipe contents before delivery.
    def transfer(self, supplied, delta):
        # While pumping, leakage may also consume newly supplied water.
        loss = min(max(0, self.water + supplied - self.minimum), self.rate * delta)
        self.leaked += loss
        total = self.water + supplied - loss
        delivered = max(0, total - self.capacity)
        self.water = min(self.capacity, max(0, total))
        self.delivered += delivered
        return delivered

    # Report remaining upper-line fill as a continuous water elevation above the inlet.
    def level_fraction(self):
        return self.water / self.capacity


FRESH_WATER_RESERVE_GALLONS = 130.0


class PhysicalSystem:
    # Keep the two stations on one conserved-water model independent of cellular communication.
    def __init__(self, settings, zone, seed, wall, pump_seed=None):
        self.c = settings
        self.last = wall
        rng = random.Random(pump_seed)
        self.pump_offsets = {
            p: [rng.uniform(-PUMP_OFFSET_FRACTION, PUMP_OFFSET_FRACTION) for _ in range(2)]
            for p in ("lake", "sand")
        }
        self.pump_phases = {
            p: [rng.uniform(0, 2 * math.pi) for _ in range(2)] for p in ("lake", "sand")
        }
        self.pump_flow = lru_cache(maxsize=24)(self._pump_flow)
        self.houses = Households(settings, zone, seed)
        self.lake = TankPanel(settings, "lake")
        self.sand = TankPanel(settings, "sand")
        self.cb4_open = False
        self.shunt_trip_voltage = False
        self.well_breaker_on = True
        self.well_breaker_tripped = False
        self.fresh_water_gallons = FRESH_WATER_RESERVE_GALLONS
        self.filter_pending = deque()
        self.filter_held = [0.0] * 4
        self.filter_overflow = {"count": 0, "seconds": 0.0, "gallons": 0.0, "active": False}
        self.filter_cells = [0.0] * 4
        self.generated = 0.0
        self.discharged = 0.0
        self.pipe = TransportPipe(settings)
        self.held_levels = {}
        self.signal_overrides = {"lake": {}, "sand": {}}
        self.lake.overrides = self.signal_overrides["lake"]
        self.sand.overrides = self.signal_overrides["sand"]
        self.initial = self.lake.water + self.sand.water + self.pipe.water
        self.rates = {
            prefix: [flow_gpm(settings, prefix, n) / 60 for n in range(3)]
            for prefix in ("lake", "sand")
        }
        self.inflow = 0.0
        self.next_pulse = wall + 1
        self.reset_water("idle")

    # Model the proposed interlock without giving the monitor breaker-position feedback.
    def observe_well_trip(self):
        self.shunt_trip_voltage = (
            self.lake.r1_feed and self.lake.contacts["high"] and not self.cb4_open
        )
        if self.shunt_trip_voltage and self.well_breaker_on:
            self.well_breaker_on = False
            self.well_breaker_tripped = True

    # The well breaker only holds ON when the trip voltage has cleared.
    def set_well_breaker(self, on):
        self.well_breaker_on = on and not self.shunt_trip_voltage
        if self.well_breaker_on:
            self.well_breaker_tripped = False
            self.fresh_water_gallons = FRESH_WATER_RESERVE_GALLONS
        elif on:
            self.well_breaker_tripped = True
        self._updated = None

    # Preserve the household schedule while the supply is dry.
    def household_supply(self, wall, state):
        rate, boundary = self.houses.rate(wall, state)
        return (rate if self.well_breaker_on or self.fresh_water_gallons > 0 else 0.0), boundary

    # Cache minute endpoint hydraulic solutions, independent of UI speed or polling.
    def _pump_flow(self, prefix, active, minute, capacities):
        factors = [
            1
            + self.pump_offsets[prefix][i]
            + PUMP_JITTER_FRACTION
            * math.sin(
                (minute % PUMP_JITTER_PERIOD_MINUTES) * 2 * math.pi / PUMP_JITTER_PERIOD_MINUTES
                + self.pump_phases[prefix][i]
            )
            for i in active
        ]
        return flow_with_factors(self.c, prefix, factors, capacities) / 60

    # Interpolate smooth slow fluctuations between endpoints, retaining true parallel hydraulics.
    def varied_flow(self, prefix, panel, wall):
        active = tuple(
            i
            for i, on in enumerate(panel.running)
            if on and panel.faults[i] in ("healthy", "hand") and panel.blockages[i] < 100
        )
        if not active:
            return 0.0
        capacities = tuple(1 - panel.blockages[i] / 100 for i in active)
        minutes = wall / 60
        minute = math.floor(minutes)
        fraction = minutes - minute
        return (
            self.pump_flow(prefix, active, minute, capacities) * (1 - fraction)
            + self.pump_flow(prefix, active, minute + 1, capacities) * fraction
        )

    # Reset virtual water only, leaving monitor meters and subscription state untouched.
    def reset_water(self, kind):
        self._updated = None
        self.delivering = False
        if kind not in ("idle", "empty"):
            raise ValueError("Choose idle or empty water")
        for panel in (self.lake, self.sand):
            panel.water = (
                0
                if kind == "empty"
                else panel.falling_heights["stop"] * self.c[panel.prefix + "_gallons_per_inch"]
            )
            panel.pumped = panel.overflow = 0.0
            panel.starts = [0, 0]
            panel.runtime = [0.0, 0.0]
            panel.latched = False
            panel.origin = None
            panel.lag_origin = None
            panel.evaluate(self.last)
        self.observe_well_trip()
        self.filter_pending.clear()
        self.filter_held = [0.0] * 4
        self.filter_overflow = {"count": 0, "seconds": 0.0, "gallons": 0.0, "active": False}
        self.filter_cells = [0.0] * 4
        self.pipe.water = 0 if kind == "empty" else self.pipe.minimum
        self.initial = self.lake.water + self.sand.water + self.pipe.water
        self.generated = self.discharged = self.pipe.leaked = self.pipe.delivered = 0.0

    # Place water at the changed physical float, then regenerate coherent float states.
    def set_level(self, prefix, changes):
        self._updated = None
        panel = self.lake if prefix == "lake" else self.sand
        keys = {
            **FLOAT_FROM_SIGNAL,
            "stop_supply": "stop",
            "lead_request": "lead",
            "lag_output": "lag",
        }
        for key, value in changes.items():
            if key not in keys:
                continue
            height = (
                panel.rising_heights[keys[key]] + 0.1
                if value
                else panel.falling_heights[keys[key]] - 0.1
            )
            panel.water = max(0, height) * self.c[prefix + "_gallons_per_inch"]
        panel.evaluate(self.last)
        self.observe_well_trip()

    # Integrate active water/relay changes at one second, jumping only water-stationary intervals.
    def update(self, wall, state):
        # Repeated acquisition/quiet checks at one instant do not advance the shared plant again.
        controls = (
            state.get("_suppress_inflow"),
            state.get("inflow_paused"),
            state.get("occupancy_mode"),
            state.get("occupied_homes"),
            state.get("season"),
            state.get("seed"),
            repr(state.get("faults", {})),
        )
        water = (self.lake.water, self.sand.water, tuple(self.filter_cells), self.pipe.water)
        key = (wall, controls, water)
        if self._updated == key:
            return
        if wall < self.last:
            raise ValueError("Physical system clock moved backwards")
        self.cb4_open = state.get("faults", {}).get("lake", {}).get("cb4_open", False)
        for prefix, panel in (("lake", self.lake), ("sand", self.sand)):
            fault = state.get("faults", {}).get(prefix, {})
            panel.powered = fault.get("power", True)
            if prefix == "lake":
                panel.r1_plug = R1Plug(fault.get("r1_plug", R1Plug.INSTALLED))
            panel.faults = [fault.get("pump1", "healthy"), fault.get("pump2", "healthy")]
            # Earlier boolean fixtures remain equivalent to 100% (or 0%) blockage.
            panel.blockages = [
                fault.get(p + "_blockage", 100 if fault.get(p + "_blocked") else 0)
                for p in ("pump1", "pump2")
            ]
            panel.modes = [fault.get("pump1_mode"), fault.get("pump2_mode")]
            next_floats = dict(fault.get("floats", {}))
            for name, value in next_floats.items():
                if panel.float_faults.get(name) != value:
                    self.signal_overrides[prefix].pop(SIGNAL_FROM_FLOAT[name], None)
            panel.float_faults = next_floats
            panel.valve_stuck = fault.get("valve_stuck", False)
            panel.alternator_mode = fault.get("alternator_mode", "ALTERNATE")
            panel.alarm_override = fault.get("panel_alarm")
        self.lake.evaluate(self.last)
        self.sand.evaluate(self.last)
        self.observe_well_trip()
        while self.last < wall:
            rate, boundary = self.household_supply(self.last, state)
            active = any(self.lake.running) or any(self.sand.running)
            delta = min(
                wall - self.last,
                1 if active else max(0.001, self._deadline(rate, boundary) - self.last),
            )
            if delta <= 0:
                raise ValueError("Invalid household event boundary")
            self.lake.evaluate(self.last)
            self.sand.evaluate(self.last)
            for panel in (self.lake, self.sand):
                held = self.held_levels.get(panel.prefix)
                if held is not None:
                    adjusted = (
                        held
                        * self.c[panel.prefix + "_depth_inches"]
                        * self.c[panel.prefix + "_gallons_per_inch"]
                    )
                    self.initial += adjusted - panel.water
                    panel.water = adjusted
            incoming = rate * delta
            if not self.well_breaker_on:
                incoming = min(incoming, self.fresh_water_gallons)
                self.fresh_water_gallons -= incoming
            self.generated += incoming
            self.lake.water += incoming
            sent = min(self.lake.water, self.varied_flow("lake", self.lake, self.last) * delta)
            self.lake.water -= sent
            self.lake.pumped += sent
            delivered = self.pipe.transfer(sent, delta)
            self.delivering = delivered > 0
            while self.filter_pending and self.filter_pending[0][0] <= self.last:
                _, released = self.filter_pending.popleft()
                self.filter_held = [max(0, a - b) for a, b in zip(self.filter_held, released)]
            cell = max(0, self.lake.zone - 1)
            capacity = self.c["filter_cell_capacity"]
            accepted = min(delivered, max(0, capacity - self.filter_cells[cell]))
            excess = delivered - accepted
            meter = self.filter_overflow
            active = excess > 1e-9
            if active and not meter["active"]:
                meter["count"] += 1
            meter["active"] = active
            if active:
                meter["seconds"] += delta
                meter["gallons"] += excess
            self.filter_cells[cell] += accepted
            if accepted and self.c["filter_transit_minutes"] > 0:
                due = (
                    math.ceil((self.last + delta + self.c["filter_transit_minutes"] * 60) / 60) * 60
                )
                if not self.filter_pending or self.filter_pending[-1][0] != due:
                    self.filter_pending.append((due, [0.0] * 4))
                self.filter_pending[-1][1][cell] += accepted
                self.filter_held[cell] += accepted
            # Keep delayed and drainable water separate without an unbounded per-dose log.
            fraction = -math.expm1(-delta / (self.c["filter_delay_minutes"] * 60 / math.log(10)))
            portions = [
                max(0, total - held) * fraction
                for total, held in zip(self.filter_cells, self.filter_held)
            ]
            drained = sum(portions)
            self.filter_cells = [v - out for v, out in zip(self.filter_cells, portions)]
            self.sand.water += drained
            out = min(self.sand.water, self.varied_flow("sand", self.sand, self.last) * delta)
            self.sand.water -= out
            self.sand.pumped += out
            self.discharged += out
            self.lake.contain()
            self.sand.contain()
            self.last += delta
            self.lake.evaluate(self.last)
            self.sand.evaluate(self.last)
            self.observe_well_trip()
        self.inflow, self.next_pulse = self.household_supply(wall, state)
        self._updated = (
            wall,
            controls,
            (self.lake.water, self.sand.water, tuple(self.filter_cells), self.pipe.water),
        )

    # Predict the next water/float/timer boundary only while both physical pumps are stopped.
    def _deadline(self, rate, boundary):
        now = self.last
        if any(self.lake.running) or any(self.sand.running):
            return now + 1
        candidates = [boundary, now + 3600]
        if rate and not self.well_breaker_on:
            candidates.append(now + self.fresh_water_gallons / rate)
        if self.filter_pending:
            candidates.append(max(now + 1, self.filter_pending[0][0]))
        for panel in (self.lake, self.sand):
            if panel.origin is not None:
                on = self.c[panel.prefix + "_on_seconds"]
                period = on + self.c[panel.prefix + "_off_seconds"]
                age = (now - panel.origin) % period
                candidates.append(now + (on - age if age < on else period - age))
            if panel.lag_origin is not None:
                for offset in (
                    self.c["sand_lag_delay_seconds"],
                    self.c["sand_lag_delay_seconds"] + self.c["sand_lag_shot_seconds"],
                ):
                    moment = panel.lag_origin + offset
                    if moment > now:
                        candidates.append(moment)
            for key, active in panel.floats.items():
                if active:
                    continue  # Water can only rise while both pumps are stopped.
                required = (
                    panel.rising_heights[key] * self.c[panel.prefix + "_gallons_per_inch"]
                    - panel.water
                )
                if required <= 0:
                    continue
                if panel is self.lake and rate > 0:
                    candidates.append(now + required / rate)
                remaining = sum(self.filter_cells) - sum(self.filter_held)
                if panel is self.sand and remaining > required:
                    candidates.append(
                        now
                        - self.c["filter_delay_minutes"]
                        * 60
                        / math.log(10)
                        * math.log1p(-required / remaining)
                    )
        # A tiny margin crosses equality despite binary floating-point rounding.
        return max(now + 0.001, min(candidates) + 0.000001)

    # Stop scheduler jumps at household, float and timer changes, including gradual drainage.
    def deadline(self):
        return self._deadline(self.inflow, self.next_pulse)

    # Substitute only the explicitly forced signals, releasing at the next modeled transition.
    def signals(self, prefix):
        panel = self.lake if prefix == "lake" else self.sand
        natural = panel.inputs()
        if panel is self.lake:
            natural["shunt_trip_voltage"] = self.shunt_trip_voltage
        if not panel.powered:
            return natural
        for key, (forced, prior) in list(self.signal_overrides[prefix].items()):
            if key in (
                "high_water",
                "redundant_off_float",
                "stop_float",
                "lead_float",
                "lag_float",
            ):
                continue
            if key not in natural:
                continue
            if natural.get(key) != prior:
                del self.signal_overrides[prefix][key]
            else:
                natural[key] = forced
        return natural

    # Toggle a physical float contact until water next changes its natural contact state.
    def force_float(self, prefix, name, value):
        if (
            prefix not in ("lake", "sand")
            or name not in ("high", "lag", "lead", "stop", "ro")
            or type(value) is not bool
        ):
            raise ValueError("Invalid physical float")
        panel = self.lake if prefix == "lake" else self.sand
        self.signal_overrides[prefix][SIGNAL_FROM_FLOAT[name]] = (value, panel.floats[name])
        self._updated = None
        panel.evaluate(self.last)
        self.observe_well_trip()

    # Hold the requested position, or release a float back to the tank level.
    def toggle_float_hold(self, prefix, name, state, wall, *, current=False):
        panel = self.lake if prefix == "lake" else self.sand
        self.update(wall, state)
        holds = state["faults"].setdefault(prefix, {}).setdefault("floats", {})
        if name is None:
            holds.clear()
            for key in SIGNAL_FROM_FLOAT.values():
                self.signal_overrides[prefix].pop(key, None)
        elif holds.get(name) is not None:
            holds.pop(name)
            self.signal_overrides[prefix].pop(SIGNAL_FROM_FLOAT[name], None)
        else:
            holds[name] = panel.contacts[name] if current else not panel.contacts[name]

    # Change a signal without altering water, panel control or any neighboring float.
    def force_signal(self, prefix, key, value):
        panel = self.lake if prefix == "lake" else self.sand
        natural = panel.inputs()
        if key not in natural or type(value) is not bool:
            raise ValueError("Invalid float override")
        if key in FLOAT_FROM_SIGNAL:
            self.force_float(prefix, FLOAT_FROM_SIGNAL[key], value)
        else:
            self.signal_overrides[prefix][key] = (value, natural[key])

    # Return compact physical measurements for simulator configuration/inspection only.
    def snapshot(self, state):
        return {
            "fresh_water_interlock": {
                "cb4_open": self.cb4_open,
                "trip_voltage": self.shunt_trip_voltage,
                "breaker_on": self.well_breaker_on,
                "breaker_tripped": self.well_breaker_tripped,
                "reserve_gallons": self.fresh_water_gallons,
                "water_dry": not self.well_breaker_on and self.fresh_water_gallons == 0,
            },
            "alarm_box": self.lake.alarm_box(),
            "filter_capacity": self.c["filter_cell_capacity"],
            "filter_overflow": {
                **self.filter_overflow,
                "duration": display_interval(self.filter_overflow["seconds"]),
            },
            "valve_stuck": self.lake.valve_stuck,
            "float_ons": {
                prefix: dict(panel.float_ons)
                for prefix, panel in (("lake", self.lake), ("sand", self.sand))
            },
            "pump_totals": {
                prefix: [
                    {
                        "cycles": panel.starts[i],
                        "runtime_seconds": panel.runtime[i],
                        "runtime": display_interval(panel.runtime[i]),
                    }
                    for i in range(2)
                ]
                for prefix, panel in (("lake", self.lake), ("sand", self.sand))
            },
            "motors": {
                prefix: panel.running[:]
                for prefix, panel in (("lake", self.lake), ("sand", self.sand))
            },
            "panel_alarms": {
                "lake": self.lake.inputs().get("panel_alarm", False),
                "sand": self.sand.inputs()["high_water"],
            },
            "float_states": {
                prefix: dict(panel.contacts)
                for prefix, panel in (("lake", self.lake), ("sand", self.sand))
            },
            "sequence": {
                "lake": self.lake.sequence(self.last),
                "sand": self.sand.sequence(self.last),
            },
            "occupied_ids": self.houses.occupied_ids(self.last, state),
            "occupied_homes": self.houses.occupied(self.last, state),
            "generated_gallons": round(self.generated, 1),
            "discharged_gallons": round(self.discharged, 1),
            "filter_gallons": round(sum(self.filter_cells), 1),
            "lake_gallons": self.lake.water,
            "sand_gallons": self.sand.water,
            "lake_level_inches": round(self.lake.water / self.c["lake_gallons_per_inch"], 2),
            "sand_level_inches": round(self.sand.water / self.c["sand_gallons_per_inch"], 2),
            "lake_single_pump_gpm": round(self.rates["lake"][1] * 60, 1),
            "sand_single_pump_gpm": round(self.rates["sand"][1] * 60, 1),
            "lake_backup": self.lake.water
            >= self.c["lake_backup_inches"] * self.c["lake_gallons_per_inch"],
            "sand_backup": self.sand.water
            >= self.c["sand_backup_inches"] * self.c["sand_gallons_per_inch"],
            "overflow_gallons": round(self.lake.overflow + self.sand.overflow, 1),
            "float_heights": {
                panel.prefix: panel.rising_heights.copy() for panel in (self.lake, self.sand)
            },
            "float_falling_heights": {
                panel.prefix: panel.falling_heights.copy() for panel in (self.lake, self.sand)
            },
            "lake_power": self.lake.powered,
            "sand_power": self.sand.powered,
            "lake_cycles": sum(self.lake.starts),
            "sand_cycles": sum(self.sand.starts),
            "lake_pumped_gallons": self.lake.pumped,
            "receiving_cell": self.lake.zone if getattr(self, "delivering", False) else 0,
            "leak_position": self.c.get("lake_leak_position", 50),
            "pipe_capacity_gallons": self.pipe.capacity,
            "pipe_gallons": self.pipe.water,
            "pipe_fill": self.pipe.level_fraction(),
            "leaked_gallons": self.pipe.leaked,
            "delivered_gallons": self.pipe.delivered,
            "filter_cells": list(self.filter_cells),
            "active_cell": self.lake.zone,
            "lake_depth_inches": self.c["lake_depth_inches"],
            "sand_depth_inches": self.c["sand_depth_inches"],
            "lake_flowing": self.varied_flow("lake", self.lake, self.last) > 0,
            "sand_flowing": self.varied_flow("sand", self.sand, self.last) > 0,
        }
