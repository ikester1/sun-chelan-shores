"""Observe the installed Sand Filter through IN0–IN10, without inferring timer phase."""

from core.panel_logic import PanelObserver

INPUTS = (
    "high_water",
    "redundant_off_float",
    "control_power_ok",
    "stop_supply",
    "lead_request",
    "lag_output",
    "pump1_running",
    "pump2_running",
    "auto_supply",
    "s1_request",
    "s2_request",
)


class SandFilterObserver(PanelObserver):
    # Reuse measured-request interpretation with the Sand Filter MAN supply path.
    def __init__(self, config):
        super().__init__(config, sand=True)
