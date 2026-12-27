"""Adjustable time and repeatable physical activity; excluded from native packages."""

from contextlib import nullcontext
import json
import math
import os
from pathlib import Path
import threading
import time
from core.clocks import SystemClock
from core.storage import write_text_report, lock_file
from core.lakeside_r1 import R1Plug

MAX_RATE = 5 * 365 * 24 * 60  # Requested ceiling: five simulated years per real minute.


# Keep paired hosts on one RAM clock without changing either saved installation.
def control_path(config):
    return Path(
        os.environ.get(
            "SEPTIC_SIMULATION_CONTROL",
            str(Path(config["volatile_directory"]) / "simulation-control.json"),
        )
    )


# Missing control state means ordinary real time and manual inputs.
def read_control(config, *, copy_settings=True):
    from targets.simulator.virtual_system import load_settings, _settings_snapshot

    try:
        state = json.loads(control_path(config).read_text())
        if not isinstance(state, dict) or not all(
            type(state.get(k)) in (int, float) and math.isfinite(state[k])
            for k in ("wall", "mono", "anchor", "rate")
        ):
            raise ValueError("Invalid simulation clock")
        if not 0 <= state["rate"] <= MAX_RATE:
            raise ValueError("Invalid simulation speed")
    except FileNotFoundError:
        now = time.monotonic()
        state = {
            "wall": time.time(),
            "mono": now,
            "anchor": now,
            "rate": 1.0,
            "resume_rate": 1.0,
            "seed": 42,
        }
    state.setdefault("occupancy_mode", "inputs")
    state.setdefault("occupied_homes", 0)
    state.setdefault("season", "all")
    state.setdefault("faults", {})
    state["activity"] = state["occupancy_mode"] != "inputs"
    state["system"] = load_settings(config) if copy_settings else _settings_snapshot(config)
    return state


# Start an ordinary run paused with four occupied homes, bounded by the configured home count.
def start_paused(config):
    homes = min(4, int(read_control(config)["system"]["homes"]))
    return update_control(
        config,
        {"occupancy_mode": "fixed", "occupied_homes": homes, "season": "all", "paused": True},
    )


def input_view() -> dict:
    """Expose one coherent source cursor only in the ordinary development workspace."""
    from targets.simulator.adapter import PAIR_CLOCK

    session = getattr(PAIR_CLOCK, "introduction", None)
    source = getattr(session, "input_source", None)
    if PAIR_CLOCK is None or session is None or source is None or session.temporary is not None:
        return {}
    with PAIR_CLOCK.lock:
        return source.view()


# Return matching wall/elapsed times from one anchor; rate changes never jump time.
def times(state):
    elapsed = max(0, time.monotonic() - state["anchor"]) * state["rate"]
    return state["wall"] + elapsed, state["mono"] + elapsed


# Validate station-specific fault settings without applying any of them.
def _validate_faults(value):
    if not isinstance(value, dict) or set(value) - {"lake", "sand"}:
        raise ValueError("Choose a physical station")
    for station, faults in value.items():
        if not isinstance(faults, dict) or set(faults) - {
            "pump1",
            "pump2",
            "pump1_blocked",
            "pump2_blocked",
            "pump1_blockage",
            "pump2_blockage",
            "pump1_mode",
            "pump2_mode",
            "floats",
            "panel_alarm",
            "power",
            "alternator_mode",
            "valve_stuck",
            "r1_plug",
            "cb4_open",
        }:
            raise ValueError("Invalid physical faults")
        if "floats" in faults and (
            not isinstance(faults["floats"], dict)
            or set(faults["floats"]) - {"high", "lag", "lead", "stop", "ro"}
            or any(v is not None and type(v) is not bool for v in faults["floats"].values())
        ):
            raise ValueError("Invalid float faults")
        if any(
            type(faults[k]) is not bool for k in ("pump1_blocked", "pump2_blocked") if k in faults
        ):
            raise ValueError("Invalid outlet blockage")
        if any(
            type(faults[k]) is not int or not 0 <= faults[k] <= 100
            for k in ("pump1_blockage", "pump2_blockage")
            if k in faults
        ):
            raise ValueError("Outlet blockage must be a whole percentage from 0 to 100")
        if any(
            faults[k] not in ("auto", "off", "hand")
            for k in ("pump1_mode", "pump2_mode")
            if k in faults
        ):
            raise ValueError("Invalid panel switch")
        if faults.get("alternator_mode", "ALTERNATE") not in ("A", "ALTERNATE", "B"):
            raise ValueError("Invalid alternator selector")
        if "r1_plug" in faults:
            if station != "lake":
                raise ValueError("R1 plug fault is Lakeside only")
            R1Plug(faults["r1_plug"])
        if "cb4_open" in faults and (station != "lake" or type(faults["cb4_open"]) is not bool):
            raise ValueError("CB4 is a Lakeside breaker")
        if "valve_stuck" in faults and type(faults["valve_stuck"]) is not bool:
            raise ValueError("Invalid valve fault")
        if "power" in faults and type(faults["power"]) is not bool:
            raise ValueError("Invalid station power")
        if faults.get("panel_alarm") is not None and type(faults["panel_alarm"]) is not bool:
            raise ValueError("Invalid panel alarm override")
        if any(
            v not in ("healthy", "no_flow", "no_start", "off", "hand")
            for k, v in faults.items()
            if k
            not in (
                "pump1_blocked",
                "pump2_blocked",
                "pump1_blockage",
                "pump2_blockage",
                "panel_alarm",
                "power",
                "floats",
                "pump1_mode",
                "pump2_mode",
                "alternator_mode",
                "valve_stuck",
                "r1_plug",
                "cb4_open",
            )
        ):
            raise ValueError("Invalid pump fault")


# Update shared RAM settings atomically while preserving the current instant.
def update_control(config, changes):
    allowed = {
        "well_breaker_on",
        "reset_well_breaker",
        "alarm_action",
        "float_hold",
        "physical_float",
        "toggle_home",
        "rate",
        "paused",
        "activity",
        "occupancy_mode",
        "occupied_homes",
        "season",
        "faults",
        "manual_physics",
        "reset_water",
        "inflow_paused",
    }
    if not isinstance(changes, dict) or not changes or set(changes) - allowed:
        raise ValueError("Invalid simulation controls")
    path = control_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    from targets.simulator.adapter import PAIR_CLOCK

    with PAIR_CLOCK.lock if PAIR_CLOCK is not None else nullcontext():
        with lock_file(str(path) + ".lock"):
            state = read_control(config)
            wall, mono = times(state)
            pausing = changes.get("paused") is True and state["rate"] != 0
            if PAIR_CLOCK is not None:
                wall, mono = PAIR_CLOCK.time(), PAIR_CLOCK.monotonic()
            maximum = MAX_RATE if PAIR_CLOCK is not None else 300
            for key, value in changes.items():
                if key == "alarm_action":
                    if value not in ("reset", "silence"):
                        raise ValueError("Choose reset or silence")
                elif key == "reset_well_breaker":
                    if value is not True:
                        raise ValueError("Expected a breaker reset request")
                elif key == "well_breaker_on":
                    if type(value) is not bool or "reset_well_breaker" in changes:
                        raise ValueError("Choose one breaker position")
                elif key == "physical_float":
                    if (
                        not isinstance(value, dict)
                        or set(value) != {"prefix", "name", "value"}
                        or value["prefix"] not in ("lake", "sand")
                        or value["name"] not in ("high", "lag", "lead", "stop", "ro")
                        or type(value["value"]) is not bool
                    ):
                        raise ValueError("Invalid physical float")
                elif key == "float_hold":
                    if (
                        not isinstance(value, dict)
                        or not {"prefix", "name"} <= set(value) <= {"prefix", "name", "current"}
                        or type(value.get("current", False)) is not bool
                        or value["prefix"] not in ("lake", "sand")
                        or value["name"] not in (None, "high", "lag", "lead", "stop", "ro")
                    ):
                        raise ValueError("Invalid float hold")
                elif key == "toggle_home":
                    if type(value) is not int or not 0 <= value < int(state["system"]["homes"]):
                        raise ValueError("Invalid home")
                elif key == "reset_water":
                    if value not in ("idle", "empty"):
                        raise ValueError("Choose idle or empty water")
                elif key in ("manual_physics", "inflow_paused"):
                    if type(value) is not bool:
                        raise ValueError("Invalid physical activity setting")
                elif key == "season":
                    if value not in ("all", "warm", "cold", "shoulder"):
                        raise ValueError("Choose All Seasons, Summer, Winter or Spring/Fall")
                elif key == "faults":
                    _validate_faults(value)
                elif key == "occupancy_mode":
                    if value not in ("inputs", "fixed", "seasonal"):
                        raise ValueError(
                            "Choose Manual Inputs, Fixed Occupancy or Seasonal Occupancy"
                        )
                elif key in ("paused", "activity"):
                    if type(value) is not bool:
                        raise ValueError("Expected a checkbox setting")
                elif type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError("Expected a finite number")
            # Reject the entire request before touching the live physical model.
            if changes.get("activity") is True:
                raise ValueError("Choose an occupancy mode to generate activity")
            if "rate" in changes and not 1 <= changes["rate"] <= maximum:
                raise ValueError("Speed must be between 1 and %s" % maximum)
            if "occupied_homes" in changes and (
                type(changes["occupied_homes"]) is not int
                or not 0 <= changes["occupied_homes"] <= state["system"]["homes"]
            ):
                raise ValueError(
                    "Occupied homes must be a whole number from zero to the number built"
                )
            if "toggle_home" in changes:
                if PAIR_CLOCK is None or PAIR_CLOCK.physical is None:
                    raise ValueError("Water model not ready")
                PAIR_CLOCK.physical.houses.toggle(changes["toggle_home"], wall, state)
                PAIR_CLOCK.physical._updated = None
            if "physical_float" in changes:
                if PAIR_CLOCK is None or PAIR_CLOCK.physical is None:
                    raise ValueError("Water model not ready")
                change = changes["physical_float"]
                PAIR_CLOCK.physical.force_float(change["prefix"], change["name"], change["value"])
                state["manual_physics"] = True
            breaker = changes.get("well_breaker_on", changes.get("reset_well_breaker"))
            if breaker is not None and (PAIR_CLOCK is None or PAIR_CLOCK.physical is None):
                raise ValueError("Water model not ready")
            if "alarm_action" in changes:
                if PAIR_CLOCK is None or PAIR_CLOCK.physical is None:
                    raise ValueError("Water model not ready")
                PAIR_CLOCK.physical.lake.alarm_action(changes["alarm_action"])
                PAIR_CLOCK.physical._updated = None
            if "float_hold" in changes:
                if PAIR_CLOCK is None or PAIR_CLOCK.physical is None:
                    raise ValueError("Water model not ready")
                change = changes["float_hold"]
                PAIR_CLOCK.physical.toggle_float_hold(
                    change["prefix"],
                    change["name"],
                    state,
                    wall,
                    current=change.get("current", False),
                )
                state["manual_physics"] = True
            if (
                changes.get("occupancy_mode") == "fixed"
                and not state.get("fixed_initialized")
                and "occupied_homes" not in changes
            ):
                state["occupied_homes"] = int(state["system"]["homes"])
                state["fixed_initialized"] = True
            state.update(wall=wall, mono=mono, anchor=time.monotonic())
            if "rate" in changes:
                state["resume_rate"] = changes["rate"]
                if state["rate"]:
                    state["rate"] = changes["rate"]
            if "paused" in changes:
                state["rate"] = 0 if changes["paused"] else state.get("resume_rate", 1)
            for key in (
                "occupancy_mode",
                "occupied_homes",
                "season",
                "faults",
                "manual_physics",
                "inflow_paused",
            ):
                if key in changes:
                    state[key] = changes[key]
            if "occupied_homes" in changes and state["occupancy_mode"] == "fixed":
                state["fixed_initialized"] = True
            if changes.get("activity") is False:
                state["occupancy_mode"] = "inputs"
            if "faults" in changes:
                state["manual_physics"] = True
            state["activity"] = state["occupancy_mode"] != "inputs"
            # Flush the evaluated physical snapshot on pause instead of leaving a throttled file.
            reset = "reset_water" in changes
            if (
                (
                    reset
                    or breaker is not None
                    or "float_hold" in changes
                    or "physical_float" in changes
                    or "faults" in changes
                    or pausing
                    and (state.get("activity") or state.get("manual_physics"))
                )
                and PAIR_CLOCK is not None
                and PAIR_CLOCK.physical is not None
            ):
                if reset:
                    PAIR_CLOCK.physical.reset_water(changes["reset_water"])
                # Apply fault state even when operational time is paused; never overwrite read errors.
                PAIR_CLOCK.physical._updated = None
                PAIR_CLOCK.physical.update(wall, state)
                if breaker is not None:
                    PAIR_CLOCK.physical.set_well_breaker(breaker)
                    PAIR_CLOCK.physical.update(wall, state)
                from targets.simulator.adapter import IN_PROCESS
                from targets.simulator.simulate import simulation_action

                for station in list(IN_PROCESS.values()):
                    panel = (
                        PAIR_CLOCK.physical.sand
                        if station.c.get("panel_profile") == "sand_filter"
                        else PAIR_CLOCK.physical.lake
                    )
                    source = station.c["reader"]["input_file"]
                    if simulation_action(source).get("ok"):
                        simulation_action(source, updates=PAIR_CLOCK.physical.signals(panel.prefix))
            state.pop("system", None)
            write_text_report(path, json.dumps(state), 4096)
    return view(config)


# Present important monitor conditions without refreshing frozen detailed station panes.
def critical_conditions(include_previous=False):
    from targets.simulator.adapter import IN_PROCESS
    from core.sms_text import ALARM_TEXT

    result = []
    for station in list(IN_PROCESS.values()):
        engine = getattr(station, "engine", None)
        if engine is None:
            result.append(station.c["system_name"] + ": monitor OFF")
            continue
        with engine.lock:
            state = engine.s
            if state.get("monitor_mode") == "PLUMBER":
                details = ["PLUMBER VISIT"]
            else:
                details = [ALARM_TEXT.get(name, ("Warning",))[0] for name in state["alarms"]]
                if state["quality"] != "good":
                    details.insert(0, "Readings unavailable")
                last = state.get("last_abnormal")
                if (
                    include_previous
                    and last
                    and last.get("cleared_at") is not None
                    and last["name"] not in state["alarms"]
                ):
                    details.append(
                        "Previous warning: " + ALARM_TEXT.get(last["name"], ("Warning",))[0]
                    )
                if (
                    state.get("panel_alarm", {}).get("active")
                    and "panel_alarm" not in state["alarms"]
                    and "high_water" not in state["alarms"]
                ):
                    details.append("Panel alarm ON")
            if details:
                result.append(station.c["system_name"] + ": " + ", ".join(details))
    return result


# Project actual modeled panel signals for display without changing the physical controller.
def panel_lamps(physical, wall):
    result = {}
    for name in ("lake", "sand"):
        panel = getattr(physical, name)
        pause = None
        if panel.powered and panel.latched and panel.origin is not None:
            on = panel.c[name + "_on_seconds"]
            off = panel.c[name + "_off_seconds"]
            age = (wall - panel.origin) % (on + off)
            if age >= on:
                pause = on + off - age
        signals = panel.inputs()
        result[name] = {
            "lead": signals["lead_request"],
            "lag": signals["s2_request"] if name == "lake" else signals["lag_output"],
            "pumps": panel.commands[:],
            "pause_seconds": pause,
        }
    return result


# Supply browser clocks with the same instant/rate as the station engines.
def view(config):
    state = read_control(config)
    wall, mono = times(state)
    from targets.simulator.adapter import PAIR_CLOCK

    if PAIR_CLOCK is not None:
        wall, mono = PAIR_CLOCK.time(), PAIR_CLOCK.monotonic()
    from targets.simulator.physical_system import display_interval

    elapsed = max(0, mono - PAIR_CLOCK.started_mono) if PAIR_CLOCK is not None else 0
    physical = getattr(PAIR_CLOCK, "physical", None) if PAIR_CLOCK is not None else None
    return {
        "introduction": getattr(PAIR_CLOCK, "introduction", None).snapshot()
        if getattr(PAIR_CLOCK, "introduction", None) is not None
        else None,
        **input_view(),
        "critical_conditions": critical_conditions(include_previous=state["rate"] > 3600),
        "physical": {**physical.snapshot(state), "panel_lamps": panel_lamps(physical, wall)}
        if physical is not None
        else None,
        "run_elapsed_text": display_interval(elapsed) if elapsed >= 1 else "",
        **state,
        "now": wall,
        "elapsed": mono,
        "fast_supported": PAIR_CLOCK is not None,
        "run_elapsed_seconds": max(0, mono - PAIR_CLOCK.started_mono)
        if PAIR_CLOCK is not None
        else None,
        "limited_display": PAIR_CLOCK is not None and state["rate"] > 3600,
        "timezone": config.get("display_timezone", "America/Los_Angeles"),
    }


class SimulationClock(SystemClock):
    # Cache only generated daily schedules; clock/settings remain shared between processes.
    def __init__(self, config):
        self.config = config
        self.cursor = None
        self.cursor_wall = None
        self.physical = None
        self.lock = threading.RLock()

    # Read the virtual wall clock, or normal time when controls were never used.
    def time(self):
        return (
            self.cursor_wall
            if self.cursor_wall is not None
            else times(read_control(self.config))[0]
        )

    # Read the matching virtual monotonic clock.
    def monotonic(self):
        return self.cursor if self.cursor is not None else times(read_control(self.config))[1]

    # Keep service I/O responsive while evaluating accelerated logical samples in batches.
    def wait(self, stop, interval):
        stop.wait(0.05 if control_path(self.config).exists() else interval)

    # Advance independent virtual hardware, then substitute only valid acquired readings.
    def activity_sample(self, record, wall, state):
        from targets.simulator.adapter import PAIR_CLOCK

        owner = PAIR_CLOCK if PAIR_CLOCK is not None else self
        from targets.simulator.physical_system import PhysicalSystem
        from zoneinfo import ZoneInfo

        settings = state["system"]
        model = getattr(owner, "physical", None)
        if model is None or model.c != settings:
            from targets.simulator.virtual_system import FIELDS

            occupancy_keys = {k for k, v in FIELDS.items() if v[0] == "Homes"}
            leak_keys = {"lake_leak_position", "lake_leak_inches_day"}
            changed = {k for k in settings if model is None or model.c[k] != settings[k]}
            if model is not None and changed <= occupancy_keys | leak_keys:
                model.c = settings
                model.lake.c = settings
                model.sand.c = settings
                if changed & occupancy_keys:
                    model.houses = type(model.houses)(settings, model.houses.zone, state["seed"])
                else:
                    model.houses.c = settings
                model.pipe.minimum = model.pipe.capacity * settings["lake_leak_position"] / 100
                model.pipe.rate = (
                    0.0
                    if not settings["lake_rise_feet"]
                    else model.pipe.capacity
                    / (settings["lake_rise_feet"] * 12)
                    * settings["lake_leak_inches_day"]
                    / 86400
                )
                model._updated = None
            else:
                previous = model
                model = PhysicalSystem(
                    settings,
                    ZoneInfo(self.config.get("display_timezone", "America/Los_Angeles")),
                    state["seed"],
                    wall,
                    pump_seed=os.environ.get("SEPTIC_SIMULATION_PUMP_SEED"),
                )
                if previous is not None:
                    model.pump_offsets = previous.pump_offsets
                    model.pump_phases = previous.pump_phases
            owner.physical = model
        if not state.get("activity") and not state.get("manual_physics"):
            model.last = wall
            return record
        model.update(
            wall,
            state
            if state.get("activity") and not state.get("inflow_paused")
            else {
                **state,
                "occupancy_mode": "fixed",
                "occupied_homes": 0,
                "_suppress_inflow": True,
            },
        )
        self.physical = model
        from core.panel_inputs import valid_record

        if not valid_record(record, self.config):
            return record
        panel = model.sand if self.config.get("panel_profile") == "sand_filter" else model.lake
        if state.get("rate") == 0 and state.get("manual_physics"):
            if panel is model.lake:
                return {
                    **record,
                    "inputs": {**record["inputs"], "shunt_trip_voltage": model.shunt_trip_voltage},
                }
            return record
        inputs = model.signals(panel.prefix)
        if panel is model.lake and "redundant_off_float" not in record["inputs"]:
            inputs.pop("redundant_off_float", None)
        return {**record, "inputs": inputs}

    # Evaluate every logical poll, with bounded batches and no skipped active transitions.
    def samples(self, record, interval):
        with self.lock:
            state = read_control(self.config)
            wall, mono = times(state)
            if not control_path(self.config).exists():
                yield wall, mono, record
                return
            if self.cursor is None:
                self.cursor = mono - interval
            count = 0
            last = None
            while self.cursor + interval <= mono and count < 600:
                self.cursor += interval
                count += 1
                stamp = wall - (mono - self.cursor)
                self.cursor_wall = stamp
                last = self.activity_sample(record, stamp, state)
                yield stamp, self.cursor, last
            if (
                last is not None
                and (state.get("activity") or state.get("manual_physics"))
                and last.get("ok")
            ):
                # Update the ordinary physical-input file so browser and reader agree.
                from core.panel_inputs import valid_record

                if valid_record(record, self.config):
                    from targets.simulator.simulate import simulation_action

                    simulation_action(
                        self.config["reader"]["input_file"],
                        updates={k: v for k, v in last["inputs"].items()},
                    )
