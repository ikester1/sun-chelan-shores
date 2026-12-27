#!/usr/bin/env python3
"""Private, bounded hydraulic trials of the production maintenance observer; no real I/O."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.configuration import load
from core.pumping_watch import StopAnchoredWatch
from targets.simulator.physical_system import PhysicalSystem
from targets.simulator.virtual_system import defaults

DAY = 86400


# Feed the production observer only the modeled controller pickoffs at physical event instants.
def scenario(
    label,
    failed=None,
    unequal=False,
    loss=0,
    pump=1,
    seed=71,
    month=6,
    day=1,
    fault_day=7,
    repair_day=56,
    days=70,
    occupancy="seasonal",
    pump_seed=None,
    guest_probability=50,
    drawdowns=None,
):
    start = datetime(2026, month, day, tzinfo=ZoneInfo("America/Los_Angeles")).timestamp()
    c = defaults()
    c["guest_probability"] = guest_probability
    model = PhysicalSystem(
        c,
        ZoneInfo("America/Los_Angeles"),
        seed,
        start,
        pump_seed=seed if pump_seed is None else pump_seed,
    )
    base = load(Path(__file__).resolve().parents[1] / "targets/simulator/config.json")
    watches = {}
    events = []
    for prefix in ("lake", "sand"):
        panel = getattr(model, prefix)
        watch = StopAnchoredWatch()
        watches[prefix] = watch
        config = {
            **base,
            "panel_profile": "sand_filter" if prefix == "sand" else "lakeside",
            "panel": {**base["panel"], "timer_on_seconds": c[prefix + "_on_seconds"]},
        }
        original = panel.evaluate
        if drawdowns is not None:
            records = drawdowns.setdefault(prefix, [])
            complete = watch.complete

            # Keep only the inputs to the stop-anchored decision, not runtime state/logs.
            def capture(ep, finisher, mono, on, sand=False, records=records, complete=complete):
                records.append(
                    [ep["on"][:], ep["calls"][:], finisher + 1, (mono - start) / DAY, on]
                )
                complete(ep, finisher, mono, on, sand)

            watch.complete = capture
        prior = [None]

        # Capture per-panel variables explicitly; the model never uses observer decisions.
        def evaluate(
            wall,
            original=original,
            panel=panel,
            watch=watch,
            config=config,
            prefix=prefix,
            prior=prior,
        ):
            original(wall)
            inputs = panel.inputs()
            if inputs == prior[0]:
                return
            prior[0] = inputs
            before = watch.warned[:]
            active = ["maintenance_pump%d" % (i + 1) for i, on in enumerate(before) if on]
            after = watch.observe(inputs, wall, config, active)
            for i, (old, new) in enumerate(zip(before, after)):
                if old != new:
                    events.append(
                        {
                            "station": prefix,
                            "pump": i + 1,
                            "day": round((wall - start) / DAY, 3),
                            "warning": new,
                        }
                    )

        panel.evaluate = evaluate
        watch.observe(panel.inputs(), start, config)
    original_flow = model.varied_flow

    # Model unequal useful delivery without changing sensed motor current.
    def flow(prefix, panel, wall):
        value = original_flow(prefix, panel, wall)
        active = [i for i, on in enumerate(panel.running) if on]
        if not active:
            return value
        efficiency = 0.8 if unequal else 1
        if prefix == failed and fault_day <= (wall - start) / DAY < repair_day and loss:
            efficiency = loss
        return value * sum(efficiency if i == pump - 1 else 1 for i in active) / len(active)

    model.varied_flow = flow
    state = {
        "occupancy_mode": occupancy,
        "season": "all",
        "occupied_homes": 4,
        "seed": seed,
        "activity": True,
        "system": c,
        "faults": {},
    }
    restored_well = False
    for day in range(days):
        state["faults"] = (
            {failed: {"pump%d" % pump: "no_flow"}}
            if failed and not loss and fault_day <= day < repair_day
            else {}
        )
        # A completed simulated repair includes returning the modeled freshwater
        # supply to service once the trip voltage is gone. Never reset during a fault.
        if (
            failed
            and day >= repair_day
            and not restored_well
            and not model.well_breaker_on
            and not model.shunt_trip_voltage
        ):
            model.set_well_breaker(True)
            restored_well = True
        model.update(start + (day + 1) * DAY, state)
    result = {
        "scenario": label,
        "days": days,
        "seed": seed,
        "unequal_effective_flow": unequal,
        "occupancy": occupancy,
        "pump_seed": seed if pump_seed is None else pump_seed,
        "guest_probability": guest_probability,
        "failed_station": failed,
        "failed_pump": pump,
        "residual_discharge": loss if failed else None,
        "fault_days": [fault_day, repair_day] if failed else None,
        "events": events,
        "simulated_well_restored_after_repair": restored_well,
        "overflow_gallons": round(model.lake.overflow + model.sand.overflow, 2),
    }
    if any(
        e["warning"]
        and (e["station"] != failed or e["pump"] != pump or not fault_day <= e["day"] < repair_day)
        for e in events
    ):
        raise AssertionError("False or misattributed advisory: " + json.dumps(result))
    if failed and not any(
        e["warning"] and e["station"] == failed and e["pump"] == pump for e in events
    ):
        raise AssertionError(
            "No maintenance advisory in controlled failed-pump trial: " + json.dumps(result)
        )
    if any(not e["warning"] and e["day"] < repair_day for e in events):
        raise AssertionError("Premature recovery: " + json.dumps(result))
    if failed and not any(
        not e["warning"] and e["station"] == failed and e["pump"] == pump for e in events
    ):
        raise AssertionError("No useful contribution recovery after repair: " + json.dumps(result))
    return result


# Keep trial selection bounded and write transient output only to an explicit destination.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--fixed-occupancy",
        action="store_true",
        help="Reproduce the four fault-free 56-day fixed-occupancy fixtures",
    )
    args = parser.parse_args()
    if args.fixed_occupancy:
        records = []
        for seed, guests in ((42, 50), (1, 50), (71, 50), (42, 100)):
            drawdowns = {}
            result = scenario(
                "fixed-four-homes",
                seed=42,
                pump_seed=seed,
                guest_probability=guests,
                month=12,
                day=2,
                days=56,
                occupancy="fixed",
                drawdowns=drawdowns,
            )
            records.append({"pump_seed": seed, "guest_probability": guests, "drawdowns": drawdowns})
            print(json.dumps(result), flush=True)
        args.output.write_text(json.dumps(records, separators=(",", ":")) + "\n")
        return
    cases = [
        ("healthy-summer", {"days": 35}),
        ("healthy-unequal-summer", {"unequal": True, "days": 35}),
        ("healthy-spring", {"month": 4, "day": 5, "seed": 149, "unequal": True, "days": 35}),
        ("healthy-fall", {"month": 9, "day": 13, "seed": 163, "days": 35}),
        ("lakeside-failed", {"failed": "lake"}),
        ("sand-filter-failed", {"failed": "sand"}),
        ("lakeside-leak", {"failed": "lake", "pump": 2, "loss": 0.1}),
        ("sand-filter-leak", {"failed": "sand", "pump": 2, "loss": 0.05}),
    ]
    results = []
    for label, options in cases:
        result = scenario(label, **options)
        results.append(result)
        print(json.dumps(result), flush=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print("PASS: eight bounded 35–70-day hydraulic observer trials; not hardware acceptance")


if __name__ == "__main__":
    main()
