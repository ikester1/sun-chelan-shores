"""Generate runtime nominal controller settings from the saved KiCad annotations."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.build_service_set import operation_records
from tools.electrical.sandfilter_report import timing


# Render integer timing maps in the same layout as the checked-in Python module.
def outputs():
    lake = operation_records()["lakeside"]
    lake_on, lake_total = (lake[key] * 60 for key in ("on", "total"))
    if any(value != int(value) for value in (lake_on, lake_total)):
        raise ValueError("Lakeside timer settings require fractional-second support")
    sand_on, sand_total, delay, shot = timing()
    profiles = {
        "lakeside": {
            "timer_on_seconds": int(lake_on),
            "timer_off_seconds": int(lake_total - lake_on),
        },
        "sand_filter": {"timer_on_seconds": sand_on, "timer_off_seconds": sand_total - sand_on},
    }
    generated = ROOT / "core/controller_timing.py"
    entries = "".join(f'    "{name}": {json.dumps(values)},\n' for name, values in profiles.items())
    yield (
        generated,
        (
            '"""Generated from KiCad by tools/generate_controller_timing.py; do not edit."""\n'
            + "\nPANEL_TIMING = {\n"
            + entries
            + "}\n"
            + f"SAND_LAG_DELAY_SECONDS = {delay}\nSAND_LAG_SHOT_SECONDS = {shot}\n"
        ),
    )


# Verify or regenerate the module using the saved schematic values.
def generate(check=False):
    for path, content in outputs():
        if check:
            if not path.exists() or path.read_text() != content:
                raise ValueError(f"Nominal timing is stale: {path.relative_to(ROOT)}")
        else:
            path.write_text(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    generate(parser.parse_args().check)
