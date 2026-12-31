"""Required observable controller inputs; never substitute raw Lakeside float states."""

from __future__ import annotations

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


# Both stations use this count for individual inputs and untimed panel conditions.
CONFIRMATION_READINGS = 2


class ConditionFilters(dict):
    """Map each continuous match to its start time or consecutive counts.

    Each group has one reset boundary. Removing a name discards its evidence.
    Membership means the condition is present, even before it qualifies.
    """

    def elapsed(self, name: str, active: bool, mono: float) -> float | None:
        """Time one continuous match. Two Lag thresholds can share the same interval."""
        if not active:
            self.pop(name, None)
            return None
        return mono - self.setdefault(name, mono)

    def observe(
        self,
        name: str,
        condition: bool | set[tuple[str, str]],
        mono: float,
        *,
        seconds: float | None = None,
    ) -> bool:
        """Advance one condition once per confirmed poll under the engine lock.

        Timed rules keep their first observation time. Counted rules keep only
        the current matches, so different float conflicts cannot add together.
        The caller decides what evidence can clear an established alarm.
        """
        if seconds is not None:
            age = self.elapsed(name, bool(condition), mono)
            return age is not None and age >= seconds
        if not condition:
            self.pop(name, None)
            return False

        required = CONFIRMATION_READINGS
        matches = condition if isinstance(condition, set) else (name,)
        previous = self.get(name, {})
        counts = {key: min(required, previous.get(key, 0) + 1) for key in matches}
        self[name] = counts
        return required in counts.values()


class InputConfirmation:
    """Keep one candidate and one confirmed boolean per channel under the engine lock."""

    def __init__(self) -> None:
        """Start without evidence, including after a restart or observation gap."""
        self.raw: dict[str, bool] = {}
        self.confirmed: dict[str, bool] = {}
        self.counts: dict[str, int] = {}

    @property
    def pending(self) -> bool:
        """Keep the next poll on schedule when accelerated simulation could jump ahead."""
        return self.raw != self.confirmed

    def observe(self, inputs: dict[str, bool]) -> None:
        """Count acquisitions, even when two fresh simulator reads share a paused clock."""
        for key in self.raw.keys() - inputs.keys():
            # Losing optional evidence cannot count as a negative reading.
            self.confirmed.pop(key, None)
            del self.counts[key]
        for key, value in inputs.items():
            count = self.counts[key] + 1 if self.raw.get(key) is value else 1
            if count >= CONFIRMATION_READINGS:
                self.confirmed[key] = value
            self.counts[key] = min(count, CONFIRMATION_READINGS)
        self.raw = inputs


def lag_input(sand: bool) -> str:
    """Sand Filter has a separate untimed Lag output. Lakeside exposes it through S2."""
    return "lag_output" if sand else "s2_request"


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
