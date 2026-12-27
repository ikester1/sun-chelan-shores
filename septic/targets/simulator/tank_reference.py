"""Read the shared field evidence and simulator-only parameters."""

import json
from pathlib import Path

REFERENCE = Path("docs/engineering/tank-reference.json")


def read_reference(root):
    return json.loads((root / REFERENCE).read_text(encoding="utf-8"))


def gallons_per_inch(tank):
    return round(tank["inside_length_inches"] * tank["inside_width_inches"] / 231)


def redundant_off(tank):
    return tank["off_inches"] - tank["redundant_off_below_off_inches"]


def simulator_tank_settings(root):
    record = read_reference(root)
    tank = record["sand_filter"]
    model = record["simulator_only"]
    settings = {}
    common = {
        "gallons_per_inch": gallons_per_inch(tank),
        "depth_inches": tank["inside_depth_inches"],
        "backup_inches": model["backup_inches"],
        "ro_inches": redundant_off(tank),
        "stop_inches": tank["off_inches"],
        "lead_inches": model["lead_inches"],
        "float_differential_inches": model["float_switching"]["drawdown_inches"],
    }
    for station in ("lake", "sand"):
        settings.update({f"{station}_{key}": value for key, value in common.items()})
        settings[f"{station}_lag_inches"] = model[f"{station}_lag_inches"]
    settings["lake_high_inches"] = model["lake_high_inches"]
    settings["sand_high_inches"] = tank["alarm_lag_inches"]
    return settings
