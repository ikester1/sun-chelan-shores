#!/usr/bin/env python3
"""Opt-in multi-day real-engine power/recovery and bounded-resource acceptance."""

import argparse
import gc
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import tracemalloc
import weakref
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.configuration import load
from targets.simulator.interactive_pair import Pair, initialize_sources
from targets.simulator.simulation_clock import read_control, update_control


# Count only this private fixture; separate RAM reports from durable saved data.
def footprint(base):
    files = [p for p in base.rglob("*") if p.is_file()]
    return {
        "ram_bytes": sum(p.stat().st_size for p in files if "ram" in p.parts),
        "saved_bytes": sum(p.stat().st_size for p in files if "ram" not in p.parts),
        "files": len(files),
    }


# Exercise actual monitor runtime replacement alongside independently advancing physics.
def run(days):
    began = time.monotonic()
    retired = []
    samples = []
    events = []
    with tempfile.TemporaryDirectory(dir="/dev/shm") as td:
        base = Path(td)
        paths = []
        for i, name in enumerate(("config.json", "mountainside-config.json")):
            c = load(ROOT / "targets/simulator" / name)
            sub = base / str(i)
            sub.mkdir()
            c.update(
                volatile_directory=str(sub / "ram"),
                subscriptions_file=str(sub / "phones"),
                counter_snapshot_directory=str(sub / "meters"),
                recipients=[],
            )
            c["reader"]["input_file"] = str(sub / "inputs.json")
            path = sub / "config.json"
            path.write_text(json.dumps(c))
            paths.append(path)
        with patch.dict(
            os.environ,
            {
                "SEPTIC_SIMULATION_CONTROL": str(base / "clock.json"),
                "SEPTIC_VIRTUAL_SYSTEM": str(base / "system.json"),
                "SEPTIC_SIMULATION_PUMP_SEED": "42",
            },
        ):
            initialize_sources(paths)
            pair = Pair(paths)
            try:
                config = pair.stations[0].c
                update_control(config, {"occupancy_mode": "fixed", "occupied_homes": 4})
                begin = pair.clock.mono
                end = begin + days * 86400
                next_event = begin + 1800
                index = 0
                next_sample = begin + 86400
                tracemalloc.start()
                while pair.clock.mono < end:
                    state = read_control(config)
                    observations = {}
                    target = min(end, next_event, next_sample)
                    instant = pair.next_instant(target, {**state, "rate": 1000000}, observations)
                    delta = instant - pair.clock.mono
                    pair.clock.mono = instant
                    pair.clock.wall += delta
                    for station in pair.stations:
                        station.sample(state, observations.get(station))
                    pair.drain()
                    if instant >= next_event:
                        index += 1
                        station = pair.stations[index % 2]
                        old = station.engine
                        if old is not None:
                            retired.append(weakref.ref(old))
                        action = index % 8
                        if action == 0:
                            for s in pair.stations:
                                s.lifecycle("station_power", False)
                        elif action == 1:
                            for s in reversed(pair.stations):
                                s.lifecycle("station_power", True)
                        elif action == 2:
                            station.lifecycle("monitor_power", False)
                        elif action == 3:
                            for s in pair.stations:
                                s.lifecycle("monitor_power", True)
                        elif action in (4, 6):
                            station.lifecycle("reset_hold")
                        else:
                            for s in pair.stations:
                                s.lifecycle("reset_release")
                        del old
                        events.append({"seconds": instant - begin, "action": action})
                        next_event += 1800 if index < 16 else 21600
                    if instant >= next_sample:
                        gc.collect()
                        current, peak = tracemalloc.get_traced_memory()
                        samples.append(
                            {
                                "day": round((instant - begin) / 86400, 2),
                                "traced_bytes": current,
                                "peak_bytes": peak,
                                **footprint(base),
                            }
                        )
                        next_sample += 86400
                for station in pair.stations:
                    station.lifecycle("station_power", True)
                    station.lifecycle("monitor_power", True)
                    station.lifecycle("reset_release")
                pair.clock.mono += 61
                pair.clock.wall += 61
                for station in pair.stations:
                    station.sample(read_control(config))
                pair.drain()
                gc.collect()
                current_engines = [s.engine for s in pair.stations]
                leaked = sum(ref() is not None and ref() not in current_engines for ref in retired)
                assert leaked == 0, leaked
                assert all(s.engine is not None for s in pair.stations)
                assert all(len(s.engine.s["alarms"]) < 30 for s in pair.stations)
                model = pair.clock.physical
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
                balance = total - model.initial - model.generated
                assert abs(balance) < 0.01, balance
                assert samples[-1]["ram_bytes"] < 20 * 1024 * 1024
                assert samples[-1]["saved_bytes"] < 1024 * 1024
                # Permit allocator/cache warmup; reject continued megabyte-scale retained growth.
                if len(samples) >= 3:
                    assert (
                        samples[-1]["traced_bytes"] - samples[1]["traced_bytes"] < 2 * 1024 * 1024
                    )
                return {
                    "passed": True,
                    "days": days,
                    "power_events": len(events),
                    "retired_runtimes_retained": leaked,
                    "balance_error_gallons": balance,
                    "physical_starts": [model.lake.starts, model.sand.starts],
                    "resource_samples": samples,
                    "elapsed_real_seconds": round(time.monotonic() - began, 2),
                }
            finally:
                tracemalloc.stop()
                pair.close()


# Keep expensive resource/power acceptance outside routine builds and forbid implicit multi-year runs.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if not 1 <= args.days <= 30:
        parser.error("Choose 1–30 days; this is a multi-day test")
    report = run(args.days)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
