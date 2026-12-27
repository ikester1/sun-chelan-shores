#!/usr/bin/env python3
"""Print production cellphone messages using fictional, isolated observations."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.guide_examples import sms_examples, status_example_states
from core.sms_text import (
    ALARM_TEXT,
    FRESH_WATER_SHUTOFF,
    WELL_ENDED,
    WELL_ACTIVE,
    WELL_UNKNOWN,
    alarm_message,
    sms_text,
    warning_context,
)


def examples():
    result = dict(sms_examples())
    normal, high, _ = status_example_states()
    normal["site_name"] = high["site_name"] = "Sun Chelan Shores"
    result["WELL RESTART AFTER RECOVERY"] = sms_text(WELL_ENDED, normal)
    result["WELL SIGNAL STILL ACTIVE"] = sms_text(WELL_ACTIVE, normal)
    result["WELL SIGNAL UNKNOWN"] = sms_text(WELL_UNKNOWN, normal)
    result["FRESH WATER SHUTOFF"] = sms_text(FRESH_WATER_SHUTOFF, normal)
    high["inputs"]["shunt_trip_voltage"] = True
    high["well_signal"] = "active"
    reminder = alarm_message("high_water", "reminder", state=high)
    result["FRESH WATER HIGH WATER REMINDER"] = sms_text(
        warning_context(reminder, high, ["high_water"], "remind"), high
    )
    for name in ALARM_TEXT:
        for phase in ("raise", "clear"):
            state = {**normal, "alarms": {name: {}}} if phase == "raise" else normal
            body = alarm_message(name, phase, state=state)
            result[f"WARNING {name} {phase}"] = sms_text(
                warning_context(body, state, [name], phase), state
            )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contains", default="", help="Filter example headings (case-insensitive)")
    args = parser.parse_args()
    print("# Cellphone Message Preview\n\nFictional observations; no real messages sent.\n")
    for name, body in examples().items():
        if args.contains.lower() in name.lower():
            print(f"## {name}\n\n```text\n{body.rstrip()}\n```\n")


if __name__ == "__main__":
    main()
