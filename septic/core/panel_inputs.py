"""Required observable controller inputs; never substitute raw Lakeside float states."""

NAMES = (
    "high_water",
    "s2_request",
    "lead_request",
    "s1_request",
    "pump1_running",
    "pump2_running",
    "control_power_ok",
    "panel_alarm",
    "auto_supply",
)
SHUNT_TRIP_VOLTAGE = "shunt_trip_voltage"

# The native release will assign a channel after the isolated interface and wiring are qualified.
NATIVE_SHUNT_TRIP_OFFSET = None


# Select the complete field-observable schema for each installed controller.
def names_for(config=None):
    if (config or {}).get("panel_profile") == "sand_filter":
        from core.sand_filter_logic import INPUTS

        return INPUTS
    return NAMES


# Missing measured requests or supply evidence is an invalid sample, never a safe default.
def valid_record(record, config=None):
    if not isinstance(record, dict):
        return False
    inputs = record.get("inputs")
    return (
        record.get("ok") is True
        and isinstance(inputs, dict)
        and all(type(inputs.get(key)) is bool for key in names_for(config))
        and not (set(inputs) & {"lead_float", "stop_float", "lag_float", "timer_output"})
    )


FLOATS = (
    ("high_water", "High Water"),
    ("lag_float", "Lag"),
    ("lead_float", "Lead"),
    ("stop_float", "Stop"),
    ("redundant_off_float", "Redundant Off"),
)


# Interpret only controller pickoffs; None means the individual switch is unobservable.
def float_positions(inputs, sand=False):
    result = dict.fromkeys(key for key, _ in FLOATS)
    if not inputs or inputs.get("control_power_ok") is not True:
        return result
    result["high_water"] = inputs.get("high_water")
    result["redundant_off_float"] = (
        inputs.get("redundant_off_float") if sand else inputs.get("auto_supply")
    )
    if sand:
        if inputs.get("auto_supply") is True:
            result["stop_float"] = inputs.get("stop_supply")
        if inputs.get("stop_supply") is True and inputs.get("auto_supply") is True:
            result["lag_float"] = inputs.get("lag_output")
    elif inputs.get("auto_supply") is True:
        # The Stop return is not separately measured. An energized Lag output
        # proves sensing continuity; an active Lead latch also supports it.
        if inputs.get("s2_request") is True or inputs.get("lead_request") is True:
            result["lag_float"] = inputs.get("s2_request")
    return result


# Check available pairs independently; partial agreement never clears an earlier masked conflict.
def sequence_conflicts(inputs, sand=False):
    if not inputs["control_power_ok"]:
        return None
    positions = float_positions(inputs, sand)
    high = positions["high_water"]
    ro = positions["redundant_off_float"]
    lag = positions["lag_float"]
    # The Lakeside S2 demand itself is observable even when the individual
    # Lag switch is masked. Compare observed demand, not an invented position.
    if not sand and inputs.get("auto_supply") is True:
        lag = inputs.get("s2_request")
    pairs = [
        ("High Water", high, "Redundant Off", ro),
        ("High Water", high, "Lag demand", lag),
        (
            "Lag demand",
            lag,
            "Lead latch",
            inputs["lead_request"] if inputs["auto_supply"] else None,
        ),
    ]
    if sand:
        pairs.append(("High Water", high, "Stop supply", positions["stop_float"]))
    conflicts = [{"higher": h, "lower": l} for h, hv, l, lv in pairs if hv is True and lv is False]
    if conflicts:
        return conflicts
    return [] if all(hv is not None and lv is not None for _, hv, _, lv in pairs) else None
