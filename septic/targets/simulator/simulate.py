#!/usr/bin/env python3
"""Control simulated floats and pump feedback without accessing hardware.

Examples: simulate.py set high on; simulate.py set lead off; simulate.py status.
The original whole-system scenarios (normal, lead, lag, high, sequence, fault)
remain available. Individual changes preserve every other input and do not
simulate automatic pump control. Allow at least two seconds between commands
for the monitor to observe each transition.
"""

import argparse
import json
from pathlib import Path
from core.storage import lock_file, write_text_report
from core.panel_inputs import NAMES, SHUNT_TRIP_VOLTAGE
from core.panel_logic import OPTIONAL_INPUTS

ALIASES = {
    "s1": "s1_request",
    "s2": "s2_request",
    "lead": "lead_request",
    "lag": "s2_request",
    "high": "high_water",
    "redundant": "redundant_off_float",
    "pump1": "pump1_running",
    "pump2": "pump2_running",
    "timer": "s1_request",
    "power": "control_power_ok",
    "sand": "sand_filter_ok",
    "autosupply": "auto_supply",
    "supply": "stop_supply",
    "request": "lead_request",
    "lagout": "lag_output",
    "command1": "pump1_command",
    "command2": "pump2_command",
}
SCENARIOS = ("normal", "lead", "lag", "high", "sequence", "fault", "low")


# Build a complete snapshot; scenario commands intentionally replace all inputs.
def scenario_record(scenario):
    """Build a complete snapshot; scenario commands intentionally replace all inputs."""
    x = dict.fromkeys(NAMES, False)
    x.update(control_power_ok=True, auto_supply=scenario != "low")
    if scenario in ("lead", "lag", "high"):
        x.update(lead_request=True, s1_request=True, pump1_running=True)
    if scenario in ("lag", "high"):
        x.update(s2_request=True, pump2_running=True)
    if scenario == "high":
        x["high_water"] = True
    x["panel_alarm"] = scenario in ("high", "low")
    if scenario == "sequence":
        x.update(high_water=True, s2_request=False)
    return (
        {"ok": False, "error": "simulated communication loss"}
        if scenario == "fault"
        else {"ok": True, "inputs": x}
    )


# Produce powered idle inputs from the simulator's authoritative circuit model.
def default_record(profile="lakeside", settings=None):
    from targets.simulator.physical_system import TankPanel
    from targets.simulator.virtual_system import defaults

    panel = TankPanel(
        defaults() if settings is None else settings, "sand" if profile == "sand_filter" else "lake"
    )
    return {"ok": True, "panel_profile": profile, "monitor_breaker": "ON", "inputs": panel.inputs()}


# Create only missing runtime state; never replace deliberate faults or local edits.
def ensure_input_file(path, profile="lakeside"):
    path = Path(path)
    with lock_file(str(path) + ".lock"):
        if not path.exists():
            write_text_report(path, json.dumps(default_record(profile)), 8192)
    initialize_alarm_input(path)


# Shared CLI/web transaction: lock, validate, edit, atomically replace.
def simulation_action(path, updates=None, scenario=None, breaker=None):
    """Shared CLI/web transaction: lock, validate, edit, atomically replace.

    updates changes only named inputs; None removes an optional override so the
    observer can infer it again. Reading returns the exact current snapshot.
    No caller-supplied path is accepted by the web API; its path comes from the
    running service configuration. The separate lock also serializes CLI edits.
    """
    path = Path(path)
    with lock_file(str(path) + ".lock"):
        if breaker is not None:
            if breaker not in ("OFF", "ON"):
                raise ValueError("Choose OFF or ON")
            record = json.loads(path.read_text())
            record["monitor_breaker"] = breaker
        elif scenario is not None:
            if scenario not in SCENARIOS:
                raise ValueError("Unknown scenario")
            previous = json.loads(path.read_text()) if path.exists() else {}
            record = scenario_record(scenario)
            if previous.get("panel_profile") == "sand_filter" and record.get("ok"):
                x = record["inputs"]
                x.update(
                    redundant_off_float=scenario != "low",
                    stop_supply=x["lead_request"],
                    lag_output=x["s2_request"],
                )
                x.pop("panel_alarm", None)
            record["panel_profile"] = previous.get("panel_profile", "lakeside")
            record["monitor_breaker"] = previous.get("monitor_breaker", "ON")
        else:
            record = json.loads(path.read_text())
            if updates is None:
                return record
            if (
                not isinstance(record, dict)
                or record.get("ok") is not True
                or not isinstance(record.get("inputs"), dict)
                or not all(
                    type(record["inputs"].get(k)) is bool
                    for k in (
                        ("high_water", "pump1_running", "pump2_running")
                        if record.get("panel_profile") == "sand_filter"
                        else NAMES
                    )
                )
            ):
                raise ValueError(
                    "Reset to a preset before editing individual inputs after a fault."
                )
            if not isinstance(updates, dict) or not updates:
                raise ValueError("Supply at least one named input")
            for key, value in updates.items():
                if key not in NAMES + OPTIONAL_INPUTS + (SHUNT_TRIP_VOLTAGE,):
                    raise ValueError("Unknown input: " + key)
                if value is None and key in OPTIONAL_INPUTS and key not in NAMES:
                    record["inputs"].pop(key, None)
                elif type(value) is bool:
                    record["inputs"][key] = value
                else:
                    raise ValueError(
                        "Inputs require boolean values; only optional overrides allow null"
                    )
        write_text_report(path, json.dumps(record), 65536)
        return record


# Add the new simulated alarm to legacy input files without changing existing signals.
def initialize_alarm_input(path):
    try:
        record = simulation_action(path)
        inputs = record.get("inputs", {})
        if (
            record.get("ok")
            and record.get("panel_profile", "lakeside") == "lakeside"
            and "panel_alarm" not in inputs
            and type(inputs.get("redundant_off_float")) is bool
        ):
            simulation_action(
                path,
                updates={
                    "panel_alarm": bool(
                        inputs.get("high_water") or not inputs["redundant_off_float"]
                    )
                },
            )
    except (OSError, ValueError, TypeError):
        pass  # Keep deliberate acquisition failures intact for the ordinary reader diagnostics.


# Serialize read/modify/write so individual commands cannot lose another edit.
def main():
    """Serialize read/modify/write so individual commands cannot lose another edit."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--file",
        default=str(Path(__file__).resolve().with_name("inputs.json")),
        help="Simulation file; defaults beside this script",
    )
    commands = p.add_subparsers(dest="command", required=True)
    for name in SCENARIOS:
        commands.add_parser(name, help="Replace all inputs with the %s scenario" % name)
    rotary = commands.add_parser("breaker", help="Set monitor power")
    rotary.add_argument("position", choices=("OFF", "ON"))
    commands.add_parser("status", help="Display the current simulation snapshot")
    setter = commands.add_parser("set", help="Change only one input")
    setter.add_argument("input", choices=tuple(ALIASES) + NAMES + OPTIONAL_INPUTS)
    setter.add_argument("state", choices=("on", "off"))
    a = p.parse_args()
    path = Path(a.file)
    try:
        if a.command == "status":
            record = simulation_action(path)
        elif a.command == "breaker":
            record = simulation_action(path, breaker=a.position)
        elif a.command == "set":
            record = simulation_action(
                path, updates={ALIASES.get(a.input, a.input): a.state == "on"}
            )
        else:
            record = simulation_action(path, scenario=a.command)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
