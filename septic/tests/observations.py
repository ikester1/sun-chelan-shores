"""Build normal or overridden input records for each station."""

from collections.abc import Callable

from core.panel_inputs import NAMES


# Keep polling at each simulated second so qualification and reminder deadlines still run.
def hold_inputs(step: Callable[..., None], seconds: range, **inputs: bool) -> None:
    for second in seconds:
        step(second, **inputs)


def sample(**changes):
    """Start with a powered idle Lakeside panel and override measured signals directly."""
    inputs = dict.fromkeys(NAMES, False)
    inputs.update(control_power_ok=True, auto_supply=True)
    inputs.update(changes)
    return {"ok": True, "inputs": inputs}


# Build the native sand-filter observation schema without imaginary raw float readings.
def sand(**changes):
    x = dict(
        high_water=False,
        redundant_off_float=True,
        control_power_ok=True,
        stop_supply=False,
        lead_request=False,
        lag_output=False,
        pump1_running=False,
        pump2_running=False,
        s1_request=False,
        s2_request=False,
    )
    x.update(changes)
    x.setdefault(
        "auto_supply", x["control_power_ok"] and (x["redundant_off_float"] or x["high_water"])
    )
    return {"ok": True, "inputs": x}
