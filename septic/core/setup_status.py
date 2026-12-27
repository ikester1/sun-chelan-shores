"""Shared setup progress and assigned acquisition channels."""

from core.target_selection import capable

# Keep physical top-to-bottom float order in every setup and inspection display.
INPUT_CHANNELS = (
    ("high_water", "High Water controller output", 0),
    ("s2_request", "S2 / untimed Lag request", 1),
    ("lead_request", "Lead demand (latched)", 2),
    ("s1_request", "S1 timed request", 3),
    ("pump1_running", "Pump 1 motor current", 4),
    ("pump2_running", "Pump 2 motor current", 5),
    ("control_power_ok", "Control L1 after 5 A fuse", 6),
    ("panel_alarm", "Common panel alarm", 7),
    ("auto_supply", "Pump-control permission", 8),
)


# Select observed signals without pretending masked outputs are raw floats.
def input_channels(config):
    if config.get("panel_profile") == "sand_filter":
        from core.sand_filter_logic import INPUTS

        labels = (
            "High Water Float",
            "Redundant Off wet / OK",
            "Control power",
            "Stop supply",
            "Lead request (latched)",
            "Lag output",
            "Pump 1 motor current",
            "Pump 2 motor current",
            "Automatic-control supply before Stop",
            "S1 timed request",
            "S2 timed additional request",
        )
        return tuple((key, labels[i], i) for i, key in enumerate(INPUTS))
    from core.panel_inputs import NATIVE_SHUNT_TRIP_OFFSET, SHUNT_TRIP_VOLTAGE

    if config.get("target") == "advantech" and NATIVE_SHUNT_TRIP_OFFSET is not None:
        return (
            *INPUT_CHANNELS,
            (
                SHUNT_TRIP_VOLTAGE,
                "Switched fresh water shunt-trip voltage",
                NATIVE_SHUNT_TRIP_OFFSET,
            ),
        )
    return INPUT_CHANNELS


# Keep identity, relationship and automatic prerequisite faults independent.
def progress(config, relationship="unavailable", preflight=None):
    ready = (
        config.get("station_role") in ("lakeside", "sand_filter")
        and bool(config.get("station_number"))
        and not config.get("setup_pending")
        and relationship != "reinitialize"
    )
    blockers = [
        {"label": item["requirement"], "resolution": item["resolution"]}
        for item in (preflight or {}).get("checks", [])
        if item["required"] and not item["passed"]
    ]
    return {
        "complete": ready,
        "relationship": relationship,
        "simulator": capable(config, "simulated_equipment"),
        "blockers": blockers,
    }
