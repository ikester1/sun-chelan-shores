#!/usr/bin/env python3
"""Private physical scenarios through common observers; opt-in multi-year use only."""

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.configuration import load
from core.monitoring_engine import Engine
from targets.simulator.physical_system import PhysicalSystem
from targets.simulator.virtual_system import defaults


class Clock:
    # Provide deterministic scenario time without changing the operating system clock.
    def __init__(self, epoch):
        self.epoch = epoch
        self.seconds = 0.0

    # Return scenario wall time.
    def time(self):
        return self.epoch + self.seconds

    # Return continuous scenario elapsed time.
    def monotonic(self):
        return self.seconds


class QuietEngine(Engine):
    # Suppress presentation I/O only; common rules, clocks, counters and messages still run.
    def publish(self):
        pass


def _next_poll(engines: list, now: float, deadline: float) -> float:
    """Do not compress the next poll while a panel change awaits confirmation."""
    if any(e is not None and e.confirmation.pending for e in engines):
        return min(deadline, now + 1)
    return deadline


# Measure physical response and optionally evaluate both normal monitor engines.
def scenario(days=7, seed=42, case="seasonal", use_engines=True):
    started = time.monotonic()
    c = defaults()
    epoch = datetime(2027, 7, 2, tzinfo=ZoneInfo("America/Los_Angeles")).timestamp()
    state = {
        "occupancy_mode": "seasonal" if case in ("seasonal", "maintenance") else "fixed",
        "occupied_homes": 0 if case == "idle" else 1 if case.endswith("_light") else 4,
        "seed": seed,
        "season": "all",
        "faults": {},
    }
    if case == "guests":
        c["guest_probability"] = 100
    if case.removesuffix("_light") in ("no_flow", "no_start", "selection_a", "off"):
        fault_case = case.removesuffix("_light")
        state["faults"] = {
            "lake": {
                "pump1": "healthy" if fault_case == "selection_a" else fault_case,
                "alternator_mode": "A"
                if fault_case in ("no_flow", "no_start", "selection_a")
                else "ALTERNATE",
            }
        }
    model = PhysicalSystem(c, ZoneInfo("America/Los_Angeles"), seed, epoch, pump_seed=seed)
    clock = Clock(epoch)
    if case == "weak":
        model.pump_offsets["lake"][0] = -0.35
    maxima = [{"lead_seconds": 0.0, "lag_seconds": 0.0, "run_seconds": 0.0} for _ in range(2)]
    events = []
    stage = -1
    since = [{}, {}]
    raised = [Counter(), Counter()]
    first = [{}, {}]
    last_alarms = [set(), set()]
    engines = []
    with tempfile.TemporaryDirectory(prefix="septic-calibration-") as temp:
        for i, name in enumerate(("config.json", "mountainside-config.json")):
            cfg = load(ROOT / "targets/simulator" / name)
            cfg.update(
                volatile_directory=temp + "/" + str(i),
                subscriptions_file=temp + "/" + str(i) + "/phones",
                counter_snapshot_directory=temp + "/" + str(i) + "/counters",
                station_role="standalone",
                partner={"number": ""},
                recipients=[],
            )
            Path(cfg["volatile_directory"]).mkdir()
            if case.startswith("off") and i == 0:
                cfg["panel"]["pump_modes"]["pump1"] = "off"
            engines.append(QuietEngine(cfg, clock=clock) if use_engines else None)
        while clock.seconds < days * 86400:
            if case == "maintenance":
                next_stage = (
                    0
                    if clock.seconds < 5 * 86400
                    else 1
                    if clock.seconds < 9 * 86400
                    else 2
                    if clock.seconds < 12 * 86400
                    else 3
                    if clock.seconds < 14 * 86400
                    else 4
                )
                if next_stage != stage:
                    stage = next_stage
                    state["faults"] = (
                        {"lake": {"pump1": "no_flow", "alternator_mode": "A"}}
                        if stage == 1
                        else {"lake": {"pump1": "off"}}
                        if stage == 3
                        else {}
                    )
                    if engines[0] is not None:
                        engines[0].c["panel"]["pump_modes"]["pump1"] = (
                            "off" if stage == 3 else "auto"
                        )
                        engines[0].pumping_watch.reset()
                    events.append({"seconds": clock.seconds, "stage": stage})
            now = clock.time()
            model.update(now, state)
            for i, panel in enumerate((model.lake, model.sand)):
                flags = {
                    "lead_seconds": panel.floats["lead"],
                    "lag_seconds": panel.floats["lag"],
                    "run_seconds": any(panel.running),
                }
                for key, active in flags.items():
                    if active:
                        since[i].setdefault(key, clock.seconds)
                        maxima[i][key] = max(maxima[i][key], clock.seconds - since[i][key])
                    else:
                        since[i].pop(key, None)
                if engines[i] is not None:
                    x = panel.inputs()
                    if i == 0:
                        x.pop("redundant_off_float", None)
                    # Known compressed intervals contain no unobserved input transition.
                    if (
                        engines[i].last_mono is not None
                        and clock.seconds - engines[i].last_mono > 1
                    ):
                        engines[i].last_mono = clock.seconds - 1
                    engines[i].step({"ok": True, "inputs": x}, now, clock.seconds)
                    names = set(engines[i].s["alarms"])
                    for name in names - last_alarms[i]:
                        raised[i][name] += 1
                        first[i].setdefault(name, clock.seconds)
                    last_alarms[i] = names
            # Active physical observations remain one second; quiet boundaries are explicit.
            next_wall = min(epoch + days * 86400, model.deadline())
            next_wall = _next_poll(engines, now, next_wall)
            if case == "maintenance":
                next_wall = min(
                    next_wall,
                    *[epoch + d * 86400 for d in (5, 9, 12, 14) if epoch + d * 86400 > now],
                    epoch + days * 86400,
                )
            if next_wall <= now:
                next_wall = now + 0.001
            clock.seconds = next_wall - epoch
        model.update(clock.time(), state)
        total = (
            model.lake.water
            + model.sand.water
            + sum(model.filter_cells)
            + model.pipe.water
            + model.pipe.leaked
            + model.discharged
            + model.lake.overflow
            + model.sand.overflow
        )
        result = {
            "case": case,
            "days": days,
            "seed": seed,
            "maxima": maxima,
            "warnings": [dict(v) for v in raised],
            "first_warning_seconds": first,
            "starts": [model.lake.starts, model.sand.starts],
            "generated_gallons": model.generated,
            "pumped_gallons": model.lake.pumped,
            "delivered_gallons": model.pipe.delivered,
            "leaked_gallons": model.pipe.leaked,
            "discharged_gallons": model.discharged,
            "events": events,
            "final_warnings": [list(v) for v in last_alarms],
            "balance_error_gallons": total - model.initial - model.generated,
            "elapsed_seconds": time.monotonic() - started,
        }
        return result


# Run only explicitly selected durations; multi-year invocations require a separate flag.
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--multi-year", action="store_true")
    p.add_argument("--physical-only", action="store_true")
    p.add_argument("--output", required=True)
    p.add_argument(
        "--cases",
        nargs="+",
        default=[
            "fixed",
            "guests",
            "seasonal",
            "idle",
            "no_flow",
            "no_start",
            "selection_a",
            "off",
        ],
    )
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    if args.days > 365 and not args.multi_year:
        p.error("Explicit --multi-year required")
    if not 1 <= args.days <= 3660:
        p.error("Days must be 1–3660")
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    results = []
    for case in args.cases:
        result = scenario(args.days, args.seed, case, not args.physical_only)
        results.append(result)
        out.write_text(json.dumps(results, indent=2) + "\n")
        print(
            case,
            round(result["elapsed_seconds"], 1),
            result["maxima"],
            result["warnings"],
            flush=True,
        )


if __name__ == "__main__":
    main()
