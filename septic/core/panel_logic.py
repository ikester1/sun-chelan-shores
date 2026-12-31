"""Observe measured controller requests without reconstructing relay or timer history."""

from __future__ import annotations

from core.panel_inputs import lag_input

OPTIONAL_INPUTS = (
    "panel_alarm",
    "redundant_off_float",
    "control_power_ok",
    "auto_supply",
    "stop_supply",
    "lead_request",
    "lag_output",
    "s1_request",
    "s2_request",
)


def _currents(inputs: dict) -> int:
    """Use the existing response mask. Bit 0 is pump 1 and bit 1 is pump 2."""
    return int(inputs["pump1_running"]) | (int(inputs["pump2_running"]) << 1)


class PumpSignals:
    """One completed poll shared by the meters, activity calendar and pump watches."""

    def __init__(self, inputs: dict, previous: dict | None) -> None:
        """A first sighting establishes current without manufacturing either edge."""
        self.inputs = inputs
        self.previous = previous
        self.running = _currents(inputs)
        prior = _currents(previous) if previous is not None else self.running
        self.started = self.running & ~prior
        self.stopped = prior & ~self.running
        self.supplied = inputs["control_power_ok"] and inputs["auto_supply"]
        self.requested = self.supplied and (inputs["s1_request"] or inputs["s2_request"])

    def request_responses(self, panel: dict) -> int:
        """Remember which motors answered this uninterrupted powered S1/S2 request."""
        if not self.requested:
            return 0
        if self.previous is None or any(
            self.inputs[key] != self.previous[key] for key in ("s1_request", "s2_request")
        ):
            return self.running
        return self.running | panel.get("request_responses", 0)


class PanelObserver:
    """Use actual S1/S2 and operator settings; motor current does not prove flow."""

    # Retain configuration only; request state is measured on every sample.
    def __init__(self, config, sand=False):
        self.c = config
        self.sand = sand

    # Enumerate only unmeasured physical motor selection, never possible timer phases.
    def observe(self, x, mono):
        power = x["control_power_ok"]
        gate = power and x["auto_supply"]
        s1, s2 = x["s1_request"], x["s2_request"]
        modes = self.c["pump_modes"]
        off = [i for i, p in enumerate(("pump1", "pump2")) if modes[p] == "off"]
        selections = [1 - off[0]] if len(off) == 1 else (0, 1)
        possibilities = set()
        for lead in selections:
            requests = [False, False]
            requests[lead] = gate and s1
            requests[1 - lead] = gate and s2
            choices = []
            for i, p in enumerate(("pump1", "pump2")):
                mode = modes[p]
                hand_gate = power if self.sand else gate
                choices.append(
                    (False,)
                    if not power or mode == "off"
                    else (hand_gate,)
                    if mode == "hand"
                    else (requests[i],)
                    if mode == "auto"
                    else (False, True)
                )
            possibilities.update((a, b) for a in choices[0] for b in choices[1])
        reasons = {
            p: (
                "Motor current detected. "
                + (
                    "S1 timed request and S2 additional request active."
                    if s1 and s2
                    else "S1 timed request active."
                    if s1
                    else "S2 additional request active."
                    if s2
                    else "No automatic request. Manual selection is possible."
                )
            )
            for p in ("pump1", "pump2")
            if x[p + "_running"]
        }
        phase = (
            "disabled"
            if not power or (not x["lead_request"] and not s1)
            else "measured_on"
            if s1
            else "measured_off"
        )
        return {
            "lead_latched": x["lead_request"],
            "timer_phase": phase,
            "timer_phase_source": "measured",
            "s1_request": s1,
            "s2_request": s2,
            "common_motor_supply_enabled": gate,
            "auto_supply_failed": power
            and (not self.sand or x["redundant_off_float"] or x["high_water"])
            and not x["auto_supply"],
            "lag_request": x[lag_input(self.sand)],
            "lead_output_possible": [s1],
            "estimated_lead_output_possible": [s1],
            "expected_running_counts": sorted({sum(pair) for pair in possibilities}),
            "possible_motor_states": [list(pair) for pair in sorted(possibilities)],
            "run_reasons": reasons,
            "dose_overdue": False,
            "assumptions": [
                "Alternator correctly set for pump switches; settings are operator-reported.",
                "Motor current does not prove rotation or wastewater flow.",
            ],
        }
