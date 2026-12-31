"""Generate Sand Filter controller traces, failures and an observation index."""

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import re

from tools import build_service_set, check_kicad
from tools.electrical.connectivity import read
from tools.electrical.evidence import fingerprints
from tools.electrical.lakeside_report import replay
from tools.electrical.operating import operating_states
from tools.electrical.sandfilter import Inputs, Mode, SandFault, SandPanel

ROOT = check_kicad.ROOT
RESULT = ROOT / "docs/engineering/service-drawings/sandfilter-analysis.json"
NAMES = (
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
PICKOFFS = {f"IN{index}": name for index, name in enumerate(NAMES)}
FAULTS = (
    SandFault("F1:1-2", "open"),
    SandFault("F5:1-2", "open"),
    SandFault("F4:1-2", "open"),
    SandFault("F4:1-2", "closed"),
    SandFault("F3:1-2", "open"),
    SandFault("F2:1-2", "open"),
    SandFault("R1", "no-actuation"),
    SandFault("R2", "no-actuation"),
    SandFault("R3", "no-actuation"),
    SandFault("Time_Delay_Relay", "no-actuation"),
    SandFault("Time_Delay_Relay:8-5", "closed"),
    SandFault("TR1", "no-actuation"),
    SandFault("TR2", "no-actuation"),
    SandFault("Alternating_Relay1", "stuck-selection"),
    SandFault("M1", "no-actuation"),
    SandFault("MS1", "open"),
    SandFault("Contactor1:13NO-14NO", "open"),
    SandFault("CS1:A-B", "open"),
)


def timing():
    settings = build_service_set.operation_records()["sandfilter"]
    if settings["conflict"]:
        raise ValueError("Sand Filter primary timing annotations disagree")
    result = [settings["on"] * 60, settings["total"] * 60]
    for kind in ("A (On Delay)", "C (1 Shot)"):
        matches = [
            match
            for text in settings["lag_annotations"]
            if (
                match := re.fullmatch(
                    rf"Selector: {re.escape(kind)}\s+Time Frame: [\d.]+ min\s+Time:\s*[\d.]+\s+\(~\s*([\d.]+) min\)\s*",
                    text,
                )
            )
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected a single Sand Filter {kind} timing annotation")
        result.append(float(matches[0][1]) * 60)
    if any(n != int(n) for n in result):
        raise ValueError("Sand Filter settings require fractional-second support")
    return tuple(map(int, result))


def events(on, period, delay, shot):
    base = Inputs(0, True, False, False)
    stop = replace(base, stop_wet=True)
    lead = replace(stop, lead_wet=True)
    lag = replace(lead, lag_wet=True)
    falling = replace(lag, lead_wet=False)
    start = 20
    expiry = start + on
    lag_start = expiry + delay
    return {
        "dose_and_lag": (
            (0, "standby", base),
            (10, "stop_enabled", stop),
            (start, "lead_rises", lead),
            (start + 1, "lag_during_lead", lag),
            (expiry, "dose_expires", falling),
            (lag_start, "lag_starts", falling),
            (lag_start + shot, "lag_expires", falling),
            (start + period, "next_dose", falling),
            (start + period + 1, "stop_opens", base),
        ),
        "permission_and_manual": (
            (0, "standby", base),
            (5, "redundant_off", replace(base, redundant_off_wet=False)),
            (10, "high_water_permission", replace(lag, high_wet=True, redundant_off_wet=False)),
            (20, "high_water_falls", replace(lag, redundant_off_wet=False)),
            (
                30,
                "manual_bypasses_automatic_permission",
                replace(base, redundant_off_wet=False, modes=(Mode.MAN, Mode.OFF)),
            ),
            (40, "control_power_lost", replace(base, control_power=False)),
            (50, "control_power_restored", base),
        ),
    }


def trace(drawing, settings, selected, timeline, fault, wire_sets):
    panel = SandPanel(drawing, *settings, selected=selected)
    scheduled = {second: (name, event) for second, name, event in timeline}
    states, samples = [], []
    # Keep the last command for five seconds, as in the Lakeside replay.
    for second in range(max(scheduled) + 6):
        if second in scheduled:
            name, event = scheduled[second]
        state = panel.step(replace(event, second=second), fault)
        samples.append((second, state["pickoffs"]))
        if second in scheduled:
            energized = state.pop("energized_nets")
            wires = sorted(key for key, net in drawing.wire_nets.items() if net in energized)
            key = hashlib.sha256(",".join(wires).encode()).hexdigest()[:16]
            if wire_sets.setdefault(key, wires) != wires:
                raise ValueError("Energized-wire set identifier collision")
            states.append({"event": name, "energized_wire_set": key, **state})
    return {
        "states": states,
        "monitor_transitions": replay(
            samples, settings[:2], profile="sand_filter", pickoffs=PICKOFFS
        ),
    }


def generate():
    check_kicad.check()
    drawing = read(ROOT / build_service_set.SANDFILTER)
    settings = timing()
    wire_sets, scenarios, index = {}, {}, {}
    for name, timeline in events(*settings).items():
        for selected in (0, 1):
            case = f"{name}.lead{selected + 1}"
            healthy = trace(drawing, settings, selected, timeline, None, wire_sets)
            faults = {}
            for fault in FAULTS:
                identity = f"{fault.component}.{fault.mode}"
                result = trace(drawing, settings, selected, timeline, fault, wire_sets)
                differences = []
                for normal, failed in zip(healthy["states"], result["states"], strict=True):
                    for key, value in failed["pickoffs"].items():
                        if value != normal["pickoffs"][key]:
                            cue = f"{key}.{'on' if value else 'off'}"
                            differences.append(
                                {"event": failed["event"], "second": failed["second"], "cue": cue}
                            )
                            index.setdefault(cue, {}).setdefault(identity, {}).setdefault(
                                case, []
                            ).append(failed["event"])
                faults[identity] = {**result, "differences": differences}
            scenarios[case] = {
                "events": {
                    label: asdict(replace(event, second=second))
                    for second, label, event in timeline
                },
                "healthy": healthy,
                "faults": faults,
            }
    return {
        "schema": 1,
        "source_fingerprints": fingerprints(),
        "scope": "Sand Filter control-circuit analysis",
        "timing_seconds": dict(
            zip(("lead_on", "lead_period", "lag_delay", "lag_shot"), settings, strict=True)
        ),
        "pickoffs": PICKOFFS,
        "scenarios": scenarios,
        "reverse_index": index,
        "energized_wire_sets": wire_sets,
        "operation": operating_states(drawing, settings),
        "limits": [
            "Local panel has no documented horn.",
            "Motor current does not prove rotation or delivered flow.",
            "Offline monitor replay uses documented pickoffs, AUTO and one poll per second through five seconds after the final command.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=RESULT)
    args = parser.parse_args()
    report = json.dumps(generate(), indent=1, sort_keys=True) + "\n"
    if args.check:
        if args.output.read_text(encoding="utf-8") != report:
            parser.error(
                "Sand Filter analysis is stale. Regenerate and review the resulting changes."
            )
    else:
        args.output.write_text(report, encoding="utf-8")
    print(f"Sand Filter analysis {'verified' if args.check else 'written'}: {args.output}")


if __name__ == "__main__":
    main()
