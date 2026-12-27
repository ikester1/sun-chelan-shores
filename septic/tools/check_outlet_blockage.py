#!/usr/bin/env python3
"""Opt-in, bounded partial-blockage matrix using the actual simulator and maintenance observer."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
import itertools
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.configuration import load
from core.pumping_watch import StopAnchoredWatch
from targets.simulator.physical_system import PhysicalSystem, PUMP_OFFSET_FRACTION
from targets.simulator.virtual_system import defaults, flow_with_factors

DAY = 86400
PREFIXES = ("lake", "sand")
BLOCKAGES = (0, 10, 30, 50, 70, 90, 100)
OFFSETS = {
    "matched": (0.0, 0.0),
    "pump1_stronger": (PUMP_OFFSET_FRACTION, -PUMP_OFFSET_FRACTION),
    "pump2_stronger": (-PUMP_OFFSET_FRACTION, PUMP_OFFSET_FRACTION),
}
PHASES = ("baseline", "blockage", "restored")


# Controls are shared between both pump identities/stations; every nonzero cell is independent.
def cases(capacity_mismatch=False):
    offsets_cases = ("pump1_stronger", "pump2_stronger") if capacity_mismatch else OFFSETS
    for occupancy, offsets in itertools.product(("seasonal", "fixed"), offsets_cases):
        yield occupancy, offsets, None, None, 0
        for prefix, pump, percent in itertools.product(PREFIXES, (1, 2), BLOCKAGES[1:]):
            yield occupancy, offsets, prefix, pump, percent


# Keep phase aggregates rather than an unbounded second-by-second trace.
def metrics():
    return {
        "lag_seconds": 0.0,
        "max_lag_seconds": 0.0,
        "lag_stage1_crossings": 0,
        "lag_stage2_crossings": 0,
        "lead_seconds": 0.0,
        "max_lead_seconds": 0.0,
        "extra_pump_request_seconds": 0.0,
        "high_water_seconds": 0.0,
        "high_water_starts": 0,
        "max_tank_inches": 0.0,
    }


class Observation:
    """Feed production maintenance rules on every measured-signal transition."""

    # Observations are controller pickoffs; tank height is only a separate physical metric.
    def __init__(self, panel, config, start):
        self.panel = panel
        self.config = config
        self.start = start
        self.watch = StopAnchoredWatch()
        self.prior = None
        self.last = start
        self.lag_since = self.lead_since = None
        self.phase = "baseline"
        self.metrics = {phase: metrics() for phase in PHASES}
        self.events = []
        self.sand = panel.prefix == "sand"
        self.lag_key = "lag_output" if self.sand else "s2_request"

    # Integrate observed conditions up to a signal or phase edge, even across idle jumps.
    def account(self, wall):
        if self.prior is None:
            self.last = wall
            return
        dt = wall - self.last
        row = self.metrics[self.phase]
        for key, metric in (
            (self.lag_key, "lag_seconds"),
            ("lead_request", "lead_seconds"),
            ("s2_request", "extra_pump_request_seconds"),
            ("high_water", "high_water_seconds"),
        ):
            if self.prior[key]:
                row[metric] += dt
        for name, since in (("lag", self.lag_since), ("lead", self.lead_since)):
            if since is not None:
                row["max_" + name + "_seconds"] = max(row["max_" + name + "_seconds"], wall - since)
        if self.lag_since is not None:
            for name, threshold in zip(
                ("lag_stage1_crossings", "lag_stage2_crossings"),
                (1800, 2700) if self.sand else (600, 1200),
            ):
                if self.last < self.lag_since + threshold <= wall:
                    row[name] += 1
        self.last = wall

    # Count each transition once and use the same observer and active-warning feedback as production.
    def observe(self, wall):
        row = self.metrics[self.phase]
        row["max_tank_inches"] = max(
            row["max_tank_inches"],
            self.panel.water / self.panel.c[self.panel.prefix + "_gallons_per_inch"],
        )
        x = self.panel.inputs()
        if self.prior == x:
            return
        self.account(wall)
        if x["high_water"] and not (self.prior or {}).get("high_water"):
            row["high_water_starts"] += 1
        supplied = x["control_power_ok"] and x["auto_supply"] and x.get("redundant_off_float", True)
        lag = supplied and x[self.lag_key]
        self.lag_since = (wall if self.lag_since is None else self.lag_since) if lag else None
        self.lead_since = (
            (wall if self.lead_since is None else self.lead_since) if x["lead_request"] else None
        )
        before = self.watch.warned[:]
        active = ["maintenance_pump%d" % (i + 1) for i, on in enumerate(before) if on]
        after = self.watch.observe(x, wall, self.config, active)
        for i, (old, new) in enumerate(zip(before, after)):
            if old != new:
                self.events.append({"day": (wall - self.start) / DAY, "pump": i + 1, "active": new})
        self.prior = x

    # Close the old measurement window without resetting continuous observer evidence.
    def begin(self, phase, wall):
        self.account(wall)
        self.phase = phase
        self.observe(wall)


# Combine the normal-flow sensitivity factor and the selected loss independently.
def phase_faults(failed, pump, percent, offsets, capacity_mismatch, phase):
    faults = {}
    for prefix in PREFIXES:
        if capacity_mismatch:
            weaker = OFFSETS[offsets].index(-PUMP_OFFSET_FRACTION) + 1
            faults[prefix] = {"pump%d_blockage" % weaker: 20}
        if prefix == failed and phase == "blockage" and percent:
            row = faults.setdefault(prefix, {})
            key = "pump%d_blockage" % pump
            base = row.get(key, 0)
            # The available capacity is (1 - base/100) times (1 - selected/100).
            row[key] = base + percent - base * percent // 100
    return faults


# One private 84-day run: seven healthy, seven weeks impaired, four weeks restored.
def trial(case, phase_days=(7, 49, 28), seed=42, capacity_mismatch=False):
    occupancy, offsets, failed, pump, percent = case
    zone = ZoneInfo("America/Los_Angeles")
    start = datetime(2026, 6, 1, tzinfo=zone).timestamp()
    settings = defaults()
    model = PhysicalSystem(settings, zone, seed, start, pump_seed=seed)
    # Only offsets are pinned; the usual independent ±2% head fluctuations remain.
    for prefix in PREFIXES:
        model.pump_offsets[prefix] = list(OFFSETS[offsets])
    observations = {}
    for prefix, filename in zip(PREFIXES, ("config.json", "mountainside-config.json")):
        panel = getattr(model, prefix)
        config = load(ROOT / "targets/simulator" / filename)
        config["panel"]["timer_on_seconds"] = settings[prefix + "_on_seconds"]
        observer = Observation(panel, config, start)
        observations[prefix] = observer
        original = panel.evaluate

        # Capture the independent physical controller's observed transitions, not its motor truth.
        def evaluate(wall, original=original, observer=observer):
            original(wall)
            observer.observe(wall)

        panel.evaluate = evaluate
        observer.observe(start)

    nominal_flows = None
    if percent:
        head = 1 + OFFSETS[offsets][pump - 1]
        baseline = 0.8 if capacity_mismatch and OFFSETS[offsets][pump - 1] < 0 else 1.0
        nominal_flows = [
            flow_with_factors(settings, failed, [head], [capacity])
            for capacity in (baseline, baseline * (1 - percent / 100))
        ]
    state = {
        "occupancy_mode": occupancy,
        "occupied_homes": 4,
        "season": "all",
        "seed": seed,
        "activity": True,
        "system": settings,
        "faults": {},
    }
    phase_data = {}
    restored = False
    for phase, days in zip(PHASES, phase_days):
        for observer in observations.values():
            observer.begin(phase, model.last)
        state["faults"] = phase_faults(failed, pump, percent, offsets, capacity_mismatch, phase)
        end = model.last + days * DAY
        generated, discharged = model.generated, model.discharged
        prior_pumped = {p: getattr(model, p).pumped for p in PREFIXES}
        prior_overflow = {p: getattr(model, p).overflow for p in PREFIXES}
        prior_filter_overflow = model.filter_overflow["gallons"]
        trip_before = model.well_breaker_tripped
        model.update(model.last, state)
        while model.last < end:
            # Restoration includes a legitimate manual well reset only after trip voltage ends.
            if (
                phase == "restored"
                and not restored
                and not model.well_breaker_on
                and not model.shunt_trip_voltage
            ):
                model.set_well_breaker(True)
                restored = True
            model.update(min(end, model.last + DAY), state)
        for observer in observations.values():
            observer.account(model.last)
        phase_data[phase] = {
            "generated_gallons": model.generated - generated,
            "discharged_gallons": model.discharged - discharged,
            "pumped_gallons": {p: getattr(model, p).pumped - prior_pumped[p] for p in PREFIXES},
            "overflow_gallons": {
                p: getattr(model, p).overflow - prior_overflow[p] for p in PREFIXES
            },
            "filter_overflow_gallons": model.filter_overflow["gallons"] - prior_filter_overflow,
            "well_tripped_before": trip_before,
            "well_tripped_end": model.well_breaker_tripped,
            "well_on_end": model.well_breaker_on,
        }
    accounted = (
        model.lake.water
        + model.sand.water
        + sum(model.filter_cells)
        + model.pipe.water
        + model.pipe.leaked
        + model.discharged
        + model.lake.overflow
        + model.sand.overflow
        + model.filter_overflow["gallons"]
    )
    error = accounted - model.initial - model.generated
    if abs(error) > 0.0001:
        raise AssertionError(f"Water balance error {error} for {case}")
    return {
        "case": case,
        "phase_days": phase_days,
        "seed": seed,
        "baseline_capacity_mismatch": capacity_mismatch,
        "nominal_single_pump_gpm": nominal_flows,
        "water_balance_error_gallons": error,
        "phases": phase_data,
        "well_manual_reset_after_repair": restored,
        "stations": {
            p: {
                "metrics": observer.metrics,
                "maintenance_events": observer.events,
                "maintenance_active_end": observer.watch.warned,
            }
            for p, observer in observations.items()
        },
    }


# Run bounded individual trials with deterministic inputs; write incremental disposable results.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--capacity-mismatch",
        action="store_true",
        help="Additional 20%% healthy flow-capacity disparity at the two head-offset extremes",
    )
    args = parser.parse_args()
    jobs = list(cases(args.capacity_mismatch))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    results = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        pending = {
            pool.submit(trial, case, seed=args.seed, capacity_mismatch=args.capacity_mismatch): case
            for case in jobs
        }
        for future in as_completed(pending):
            result = future.result()
            results.append(result)
            temporary = args.output.with_suffix(".tmp")
            temporary.write_text(json.dumps(results, indent=2) + "\n")
            temporary.replace(args.output)
            print(f"{len(results)}/{len(jobs)} {result['case']}", flush=True)
    print(
        "Completed",
        len(results),
        "independent 84-day trials. Review outcomes; this is not physical acceptance.",
        flush=True,
    )


if __name__ == "__main__":
    main()
