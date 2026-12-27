"""Matched IN8 and below-Lag recovery traces; private files and real message queues."""

import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.configuration import load
from core.monitoring_engine import Engine
from core.homeowner_status import homeowner_message


class Clock:
    # Give each fixture independent wall and elapsed time.
    def __init__(self):
        self.t = 0

    # Return plausible UTC seconds.
    def time(self):
        return 1794600000 + self.t

    # Return test elapsed seconds.
    def monotonic(self):
        return self.t


# Construct source observations even for the older engine that ignores the new field.
def sample(role, **changes):
    if role == "sand_filter":
        x = dict(
            high_water=False,
            redundant_off_float=True,
            control_power_ok=True,
            auto_supply=True,
            stop_supply=False,
            lead_request=False,
            lag_output=False,
            pump1_running=False,
            pump2_running=False,
        )
    else:
        x = dict(
            high_water=False,
            stop_float=False,
            lead_float=False,
            lag_float=False,
            pump1_running=False,
            pump2_running=False,
        )
    x.update(changes)
    return {"ok": True, "inputs": x}


# Run one observed incident without sharing durable state or sending actual SMS.
def run(kind, role="sand_filter"):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        c = load(
            ROOT
            / "targets/simulator"
            / ("mountainside-config.json" if role == "sand_filter" else "config.json")
        )
        c.update(
            partner={"number": ""},
            recipients=[],
            volatile_directory=folder + "/ram",
            subscriptions_file=folder + "/phones",
            counter_snapshot_directory=folder + "/totals",
            retention={"events": 200, "test_messages": 1000},
        )
        clock = Clock()
        e = Engine(copy.deepcopy(c), clock=clock)
        phones = ["+1206555010" + str(i) for i in range(1, 5)]
        for i, n in enumerate(phones):
            e.subscriptions.command(n, "SUBSCRIBE Owner" + str(i))
        log = []
        recoveries = []
        healthy_while_supply_missing = False

        # Record successful logical submissions to one of four identical households.
        def flush():
            def send(n, text, stamp):
                if n == phones[0]:
                    log.append({"t": clock.t, "text": text})
                return "TEST_ONLY"

            while e.messages.send_one(send, e.lock):
                pass

        flush()
        log.clear()
        end = (
            925
            if kind in ("lead_still_active", "lag_still_active")
            else 4350
            if kind == "prior_pumping_warning"
            else 710
        )
        for t in range(end + 1):
            clock.t = t
            x = {}
            high = 10 <= t < 20
            if kind in ("lead_still_active", "lag_still_active", "high_water_supply_loss"):
                lead = t >= 10 and (t < 620 if kind != "high_water_supply_loss" else True)
                lag = high or (kind == "lag_still_active" and 20 <= t < 620)
                x.update(high_water=high, pump1_running=lead, pump2_running=lag)
                x.update(
                    dict(stop_supply=lead, lead_request=lead, lag_output=lag)
                    if role == "sand_filter"
                    else dict(stop_float=lead, lead_float=lead, lag_float=lag)
                )
            failed = (
                (kind == "slow_supply_flapping" and 10 <= t < 130 and (t - 10) % 10 < 6)
                or (kind == "transient" and 10 <= t < 14)
                or (kind == "supply_loss" and 10 <= t < 100)
                or (kind == "high_water_supply_loss" and 20 <= t < 400)
            )
            if kind == "prior_pumping_warning":
                x.update(stop_supply=t < 4000, lead_request=t < 4000)
                failed = 3920 <= t < 4000
            if kind == "intentional_low_water":
                x.update(redundant_off_float=not (10 <= t < 100), auto_supply=not (10 <= t < 100))
            if failed:
                x.update(
                    auto_supply=False,
                    stop_supply=False,
                    lead_request=False,
                    lag_output=False,
                    pump1_running=False,
                    pump2_running=False,
                )
            if kind.startswith("panel_"):
                high = 10 <= t < 20 and kind != "panel_alone"
                x.update(
                    high_water=high,
                    stop_float=high,
                    lead_float=high,
                    lag_float=high,
                    pump1_running=high,
                    pump2_running=high,
                )
                x["panel_alarm"] = (
                    10 <= t < 21
                    if kind == "panel_tail"
                    else 200 <= t < 210
                    if kind == "panel_during_recovery"
                    else 5 <= t < 500
                    if kind == "panel_before_high_water"
                    else 10 <= t < 100
                    if kind == "panel_alone"
                    else 10 <= t < 500
                )
            was_high = "high_water" in e.s["alarms"]
            e.step(sample(role, **x))
            flush()
            if was_high and "high_water" not in e.s["alarms"]:
                recoveries.append(t)
            if failed:
                healthy_while_supply_missing |= homeowner_message(e.snapshot()).startswith(
                    ("Septic readings look normal.", "Everything looks normal.")
                )
        return {
            "per_person": len(log),
            "messages": log,
            "high_water_recovery_times": recoveries,
            "healthy_while_supply_missing": healthy_while_supply_missing,
            "scope": "Logical simulated submissions/person; four phones; weekly OFF. Private files, actual engine/rules/queue, no carrier segments or receipt claims.",
        }


# Keep each actual before/after result, without forcing old code to meet new expectations.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {
        kind: run(kind)
        for kind in (
            "healthy",
            "transient",
            "supply_loss",
            "slow_supply_flapping",
            "intentional_low_water",
            "high_water_supply_loss",
            "prior_pumping_warning",
        )
    }
    for role in ("lakeside", "sand_filter"):
        for kind in ("lead_still_active", "lag_still_active"):
            result[role + "_" + kind] = run(kind, role)
    for kind in (
        "panel_tail",
        "panel_during_recovery",
        "panel_persistent",
        "panel_before_high_water",
        "panel_alone",
    ):
        result[kind] = run(kind, "lakeside")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for name, row in result.items():
        print(name, row["per_person"], "recoveries=" + str(row["high_water_recovery_times"]))


if __name__ == "__main__":
    main()
