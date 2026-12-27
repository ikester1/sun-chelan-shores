"""Generate reproducible IR3/IR4 pilot traces and a symptom-first comparison."""

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import build_service_set, check_kicad
from tools.electrical.connectivity import read
from tools.electrical.evidence import fingerprints
from tools.electrical.lakeside import Fault, FaultMode, Inputs, LakePanel, Mode
from tools.electrical.operating import operating_states
from core.lakeside_r1 import R1Plug

ROOT = check_kicad.ROOT
RESULT = ROOT / "docs/engineering/service-drawings/lakeside-relay-analysis.json"
PICKOFFS = {
    "IN0": "high_water",
    "IN1": "s2_request",
    "IN2": "lead_request",
    "IN3": "s1_request",
    "IN4": "pump1_running",
    "IN5": "pump2_running",
    "IN6": "control_power_ok",
    "IN7": "panel_alarm",
    "IN8": "auto_supply",
}
OBSERVATIONS = {
    "IN2": "Lead demand indication",
    "IN1": "Untimed Lag request",
    "IN3": "Timed Lead request",
    "IN4": "Pump 1 motor current",
    "IN5": "Pump 2 motor current",
    "IN8": "Common pumping permission",
    "IN0": "High Water signal",
    "IN6": "Fused control supply",
    "high_lamp": "High Level lamp",
    "low_lamp": "Redundant Off / Low Level lamp",
    "common_alarm": "Common alarm signal",
    "horn": "Local horn",
}


def sequences(on, period):
    start = Inputs(0, True, False, False)
    stop = replace(start, second=10, stop_wet=True)
    demand = replace(stop, second=20, lead_wet=True)
    falling = replace(demand, second=30, lead_wet=False)
    rest = replace(falling, second=demand.second + on)
    next_dose = replace(falling, second=demand.second + period)
    lag = replace(demand, second=40, lag_wet=True)
    high = replace(lag, second=50, high_wet=True)
    dry = replace(start, second=80, redundant_off_wet=False)
    return {
        "timed_dose": [
            ("standby", start),
            ("stop_rises", stop),
            ("lead_rises", demand),
            ("lead_falls", falling),
            ("dose_expires", rest),
            ("next_dose", next_dose),
            ("stop_falls", replace(start, second=next_dose.second + 10)),
        ],
        "rising_and_falling": [
            ("standby", start),
            ("stop_rises", stop),
            ("lead_rises", demand),
            ("lag_rises", lag),
            ("high_water", high),
            ("silence", replace(high, second=55, silence=True)),
            ("high_water_falls", replace(lag, second=60)),
            ("lead_falls", replace(lag, second=65, lead_wet=False)),
            ("lag_falls", replace(falling, second=70)),
            ("stop_falls", replace(start, second=75)),
            ("redundant_off", dry),
            ("permission_restored", replace(start, second=90)),
            ("reset", replace(start, second=100, reset=True)),
        ],
        "manual": [
            ("standby", start),
            ("manual_selected", replace(start, second=10, modes=(Mode.MAN, Mode.OFF))),
            ("redundant_off", replace(dry, second=20, modes=(Mode.MAN, Mode.OFF))),
            ("permission_restored", replace(start, second=30, modes=(Mode.MAN, Mode.OFF))),
        ],
        "lag_during_rest": [
            ("standby", start),
            ("lead_rises", demand),
            ("dose_expires", rest),
            ("lag_rises_during_rest", replace(rest, second=rest.second + 10, lag_wet=True)),
            ("lag_falls", replace(rest, second=rest.second + 20)),
        ],
        "power_interruption": [
            ("standby", start),
            ("lead_rises", demand),
            ("power_lost", replace(demand, second=30, control_power=False)),
            ("power_restored", replace(demand, second=45)),
        ],
    }


class ReplayClock:
    second = 0

    def time(self):
        return 1794600000 + self.second

    def monotonic(self):
        return self.second


def replay(samples, timing, *, profile="lakeside", pickoffs=PICKOFFS):
    """Run production observation logic with temporary storage and no sender."""
    from core.configuration import load
    from core.monitoring_engine import Engine
    from core.panel_inputs import names_for

    name = "mountainside-config.json" if profile == "sand_filter" else "config.json"
    config = load(ROOT / "targets/simulator" / name)
    config["panel"].update(timer_on_seconds=timing[0], timer_off_seconds=timing[1] - timing[0])
    if set(pickoffs.values()) != set(names_for(config)):
        raise ValueError(f"{profile} pickoffs no longer match the monitor input schema")
    from core.setup_status import input_channels

    if pickoffs != {f"IN{offset}": key for key, _, offset in input_channels(config)}:
        raise ValueError(f"{profile} schematic pickoffs do not match the release input channels")
    clock = ReplayClock()
    transitions = []
    previous_alarms = ()
    previous_messages = 0
    with TemporaryDirectory(dir="/dev/shm") as directory:
        config.update(
            volatile_directory=directory,
            counter_snapshot_directory=directory + "/counters",
            subscriptions_file=directory + "/subscribers",
            station_role="standalone",
            partner={"number": ""},
            recipients=["TEST_RECIPIENT"],
        )
        engine = Engine(config, clock=clock)
        if engine.transport.SMS_MODE != "TEST_ONLY":
            raise ValueError("Electrical replay requires the offline monitor transport")
        with patch.object(engine, "publish"):
            for second, data in samples:
                clock.second = second
                signals = {signal: data[name] for name, signal in pickoffs.items()}
                engine.step({"ok": True, "inputs": signals}, clock.time(), second)
                alarms = tuple(sorted(engine.s["alarms"]))
                if alarms != previous_alarms or engine.message_id != previous_messages:
                    messages = [
                        {"kind": item["kind"], "text": item["message"]}
                        for item in engine.outbox
                        if item["id"] > previous_messages
                    ]
                    transitions.append({"second": second, "alarms": alarms, "queued": messages})
                    previous_alarms, previous_messages = alarms, engine.message_id
    return transitions


def trace(drawing, timing, selected, events, fault, paths, monitor):
    panel = LakePanel(drawing, *timing, selected=selected)
    event_at = {event.second: (label, event) for label, event in events}
    if len(event_at) != len(events):
        raise ValueError("Scenario contained duplicate timestamps")
    rows = []
    samples = []
    # Evaluate timer edges at one-second resolution and sample the observer
    # at most every four seconds, within its polling-gap limit.
    for second in range(max(event_at) + 1):
        if second in event_at:
            label, event = event_at[second]
        state = panel.step(replace(event, second=second), fault)
        if monitor and (second in event_at or second % 4 == 0):
            samples.append((second, state.inputs))
        if second in event_at:
            result = asdict(state)
            wires = sorted(
                key for key, net in drawing.wire_nets.items() if net in state.energized_nets
            )
            path_key = hashlib.sha256(",".join(wires).encode()).hexdigest()[:16]
            if paths.setdefault(path_key, wires) != wires:
                raise ValueError("Energized-wire set identifier collision")
            result["energized_wire_set"] = path_key
            del result["energized_nets"]
            rows.append({"event": label, **result})
    return {"states": rows, "monitor_transitions": replay(samples, timing) if monitor else []}


def comparisons(healthy, failed):
    changes = []
    for normal, fault in zip(healthy["states"], failed["states"], strict=True):
        observed = {**normal["inputs"], **normal["local_alarms"]}
        altered = {**fault["inputs"], **fault["local_alarms"]}
        observed.pop("IN7")  # Same signal as the local common alarm bus.
        for cue, baseline in sorted(observed.items()):
            if altered[cue] != baseline:
                changes.append(
                    {
                        "event": normal["event"],
                        "second": normal["second"],
                        "observation": cue,
                        "healthy": baseline,
                        "failed": altered[cue],
                    }
                )
    return changes


def generate(monitor=True):
    check_kicad.check()
    drawing = read(ROOT / build_service_set.LAKESIDE)
    timing = build_service_set.operation_records()["lakeside"]
    seconds = (int(timing["on"] * 60), int(timing["total"] * 60))
    if seconds != (timing["on"] * 60, timing["total"] * 60):
        raise ValueError("Lakeside timer settings require fractional-second support")
    faults = [Fault(ref, mode) for ref in ("IR3", "IR4") for mode in FaultMode]
    faults.extend(Fault("R1", state) for state in R1Plug if state != R1Plug.INSTALLED)
    cases = {}
    index = {}
    paths = {}
    for name, events in sequences(*seconds).items():
        for selected in (0, 1):
            key = f"{name}.lead{selected + 1}"
            healthy = trace(drawing, seconds, selected, events, None, paths, monitor)
            cases[key] = {
                "initial_lead_pump": selected + 1,
                "events": {label: asdict(event) for label, event in events},
                "healthy": healthy,
                "faults": {},
            }
            for fault in faults:
                identity = f"{fault.reference}.{fault.mode.value}"
                failed = trace(drawing, seconds, selected, events, fault, paths, monitor)
                differences = comparisons(healthy, failed)
                cases[key]["faults"][identity] = {
                    "first_difference": differences[0] if differences else None,
                    "differences": differences,
                    **failed,
                }
                for difference in differences:
                    expected = "on" if difference["failed"] else "off"
                    cue = f"{difference['observation']}.{expected}"
                    references = index.setdefault(cue, {})
                    references.setdefault(identity, {})[key] = sorted(
                        set(references.get(identity, {}).get(key, []) + [difference["event"]])
                    )
    return {
        "schema": 1,
        "source_fingerprints": fingerprints(),
        "scope": "Lakeside control analysis for R1, IR3 and IR4",
        "station": "Lakeside",
        "timer_on_seconds": seconds[0],
        "timer_period_seconds": seconds[1],
        "monitor_replayed": monitor,
        "monitor_assumptions": "Test-only standalone monitor, AUTO recorded, documented proposed pickoffs, "
        "continuous sampling at most every four seconds, no sender or delivery.",
        "observations": OBSERVATIONS,
        "scenarios": cases,
        "reverse_index": index,
        "energized_wire_sets": paths,
        "operation": operating_states(drawing, seconds),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=RESULT)
    parser.add_argument(
        "--check", action="store_true", help="Compare with the reviewed trace in Git"
    )
    args = parser.parse_args()
    model = json.dumps(generate(), indent=1, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding="utf-8") != model:
            parser.error(
                "Lakeside relay analysis is stale. Regenerate and review the resulting changes."
            )
    else:
        args.output.write_text(model, encoding="utf-8")
    print(f"Lakeside relay analysis {'verified' if args.check else 'written'}: {args.output}")


if __name__ == "__main__":
    main()
