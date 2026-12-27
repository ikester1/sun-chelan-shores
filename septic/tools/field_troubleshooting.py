"""Validate and preview the scenario-based septic controller field guide."""

import argparse
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import re
import tempfile

try:
    import tomllib
except ModuleNotFoundError:
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        tomllib = None

from tools import build_service_set, check_kicad
from tools.electrical import evidence
from tools.electrical.connectivity import Drawing, read
from tools.electrical.lakeside import Fault, FaultMode, Inputs, LakePanel, Mode
from tools.electrical.sandfilter import SandFault, SandPanel
from tools.electrical.sandfilter_report import FAULTS, timing
from core.lakeside_r1 import R1Plug

ROOT = check_kicad.ROOT
SOURCE = ROOT / "docs/sources/field-troubleshooting"
BUILD = ROOT / "build/guides/field-troubleshooting"
DRAWINGS = {"lakeside": build_service_set.LAKESIDE, "sandfilter": build_service_set.SANDFILTER}
STATION_PREFIX = {"lakeside": "LK", "sandfilter": "SF"}
ID = re.compile(r"(LK|SF)-[A-Z0-9]+(?:-[A-Z0-9]+)+")
MAX_SECOND = 24 * 60 * 60


@dataclass
class Case:
    identifier: str
    data: dict
    prose: str
    drawing: Drawing
    settings: tuple
    trials: dict


def load(path):
    if tomllib is None:
        raise ValueError("Use Python 3.11+ or install tomli in the documentation environment.")
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"{path.name}: {error}") from error


def exact_keys(row, allowed, label, required=()):
    extra = set(row) - set(allowed)
    missing = set(required) - set(row)
    if extra or missing:
        raise ValueError(
            f"{label}: unknown fields {sorted(extra)}, missing fields {sorted(missing)}"
        )


def integer(value, label, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label}: expected an integer from {minimum} to {maximum}")
    return value


def events(rows):
    updates = set(Inputs.__dataclass_fields__) - {"second"}
    event = Inputs(0, False, False, False)
    timeline = {}
    names = set()
    last = -1
    for row in rows:
        exact_keys(row, updates | {"second", "name"}, "event", ("second", "name"))
        second = integer(row["second"], "event second", last + 1, MAX_SECOND)
        name = row["name"]
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("event names must be nonempty and unique")
        fields = {key: value for key, value in row.items() if key in updates}
        if second == 0 and not {"redundant_off_wet", "stop_wet", "lead_wet"} <= fields.keys():
            raise ValueError("second 0 must specify Redundant Off, Stop and Lead float states")
        for flag in fields.keys() - {"modes", "lock"}:
            if type(fields[flag]) is not bool:
                raise ValueError(f"{name}: {flag} must be true or false")
        if "modes" in fields:
            if not isinstance(fields["modes"], list) or len(fields["modes"]) != 2:
                raise ValueError(f"{name}: specify two selector positions")
            fields["modes"] = tuple(map(Mode, fields["modes"]))
        if "lock" in fields:
            fields["lock"] = {0: None, 1: 0, 2: 1}[integer(fields["lock"], "lock", 0, 2)]
        event = replace(event, second=second, **fields)
        timeline[second] = (name, event)
        names.add(name)
        last = second
    if 0 not in timeline:
        raise ValueError("timeline must begin at second 0")
    return timeline


def fault_at(station, fault):
    if not fault:
        return None
    ref, mode = fault.rsplit(".", 1)
    if station == "lakeside":
        return Fault(ref, R1Plug(mode) if ref == "R1" else FaultMode(mode))
    candidate = SandFault(ref, mode)
    if candidate not in FAULTS:
        raise ValueError(f"unsupported Sand Filter fault {fault}")
    return candidate


def simulate(station, drawing, settings, selected, timeline, fault):
    model = (LakePanel if station == "lakeside" else SandPanel)(
        drawing, *settings, selected=selected
    )
    states = {}
    for second in range(max(timeline) + 1):
        if second in timeline:
            name, event = timeline[second]
        snapshot = model.step(replace(event, second=second), fault)
        if second not in timeline:
            continue
        if station == "lakeside":
            signals = {
                **snapshot.inputs,
                **snapshot.local_alarms,
                "timer": snapshot.timer_phase,
                "selected": snapshot.selected,
            }
            coils, contacts, live = (
                snapshot.powered_coils,
                snapshot.closed_contacts,
                snapshot.energized_nets,
            )
        else:
            signals = {
                **snapshot["pickoffs"],
                "timer": snapshot["timed_lead"],
                "lag_timer": snapshot["lag_timer"],
                "selected": snapshot["selected"],
                **{
                    f"MS{i}.permissive": state
                    for i, state in enumerate(snapshot["starter_path_permissive"], 1)
                },
            }
            coils, contacts, live = (
                snapshot["coils"],
                snapshot["closed_contacts"],
                snapshot["energized_nets"],
            )
        states[name] = {
            "second": second,
            "signals": signals,
            "coils": tuple(coils),
            "contacts": tuple(contacts),
            "nets": live,
            "wires": {key for key, net in drawing.wire_nets.items() if net in live},
        }
    return states


def terminal(drawing, endpoint):
    ref, identity = endpoint.split(":", 1)
    if identity.startswith("net="):
        return drawing.by_label(identity[4:])
    identity, _, value = identity.partition("|")
    pin, _, named_net = identity.partition("@")
    criteria = {"name": pin[1:]} if pin.startswith("#") else {"number": pin}
    if value:
        criteria["value"] = value
    if named_net:
        criteria["net"] = drawing.by_label(named_net)
    return drawing.terminal_nets[drawing.terminal(ref, **criteria)]


def equipment_name(drawing, entry):
    """Return a field-guide heading and optional schematic part identification."""
    reference = entry.get("reference")
    if not reference:
        return entry["title"], ""
    matches = [
        fields for fields in drawing.instance_fields.values() if fields["Reference"] == reference
    ]
    if len(matches) != 1:
        raise ValueError(f"Equipment reference {reference!r} must identify one symbol")
    fields = matches[0]
    value = fields.get("Value", "").strip()
    title = f"{value} ({reference})" if value not in ("", "~", reference) else reference
    part = ""
    if entry.get("show_part"):
        part = " ".join(
            field
            for key in ("MFR", "MFN")
            if (field := fields.get(key, "").strip()) not in ("", "~")
        )
        if part.casefold() in value.casefold():
            part = ""
    return title, part


def case_path(identifier):
    if not ID.fullmatch(identifier):
        raise ValueError(f"invalid case ID {identifier!r}")
    return SOURCE / identifier


def load_case(identifier, equipment, drawings, settings):
    path = case_path(identifier)
    try:
        data = load(path.with_suffix(".toml"))
        exact_keys(
            data,
            {
                "station",
                "title",
                "selected_pump",
                "events",
                "trials",
                "observations",
                "equipment",
                "measurements",
                "photo",
                "schematic",
            },
            "case",
            (
                "station",
                "title",
                "events",
                "trials",
                "observations",
                "equipment",
                "measurements",
                "photo",
                "schematic",
            ),
        )
        prose = path.with_suffix(".md").read_text(encoding="utf-8")
        if prose.count("<!-- electrical-tests -->") != 1:
            raise ValueError("Markdown needs one <!-- electrical-tests --> page marker")
        station = data["station"]
        if identifier[:2] != STATION_PREFIX.get(station):
            raise ValueError("station and case ID must agree")
        drawing = drawings[station]
        chosen = integer(data.get("selected_pump", 1), "selected pump", 1, 2) - 1
        timeline = events(data["events"])
        if data["trials"].get("normal") != "":
            raise ValueError('trials must include normal = ""')
        trials = {
            key: simulate(
                station, drawing, settings[station], chosen, timeline, fault_at(station, value)
            )
            for key, value in data["trials"].items()
        }
        for key in ("equipment", "measurements"):
            for name in data[key]:
                entry = equipment[key][name]
                if entry["station"] != station:
                    raise ValueError(f"{name} belongs to {entry['station']}")
                for left, right in entry.get("same_net", ()):
                    if terminal(drawing, left) != terminal(drawing, right):
                        raise ValueError(
                            f"{name}: native net binding changed at {left} and {right}"
                        )
                if key == "equipment":
                    equipment_name(drawing, entry)
                else:
                    for endpoint in entry.get("terminals", ()):
                        terminal(drawing, endpoint)
        case = Case(identifier, data, prose, drawing, settings[station], trials)
        for row in data["observations"]:
            actual = observation(state_at(case, row), row["signal"], drawing)
            if type(actual) is not type(row["expect"]) or actual != row["expect"]:
                raise ValueError(
                    f"{row['trial']}/{row['event']}/{row['signal']}: "
                    f"expected {row['expect']!r}, model returned {actual!r}"
                )
        for row in data["schematic"]["states"]:
            state_at(case, row)
        return case
    except (KeyError, OSError, TypeError, ValueError) as error:
        raise ValueError(f"{identifier}: {error}") from error


def state_at(case, row):
    return case.trials[row["trial"]][row["event"]]


def observation(state, signal, drawing):
    if signal.startswith("coil:"):
        return signal[5:] in state["coils"]
    if signal.startswith("contact:"):
        return signal[8:] in state["contacts"]
    if signal.startswith("line:"):
        return terminal(drawing, signal[5:]) in state["nets"]
    return state["signals"][signal]


def inputs():
    check_kicad.check()
    evidence.checked_reports()
    guide = load(SOURCE / "guide.toml")
    equipment = load(SOURCE / "equipment.toml")
    drawings = {key: read(ROOT / path) for key, path in DRAWINGS.items()}
    lake = build_service_set.operation_records()["lakeside"]
    settings = {"lakeside": (int(lake["on"] * 60), int(lake["total"] * 60)), "sandfilter": timing()}
    sources = {path.stem for path in SOURCE.glob("*.toml") if ID.fullmatch(path.stem)}
    ids = guide_case_ids(guide, sources)
    cases = {key: load_case(key, equipment, drawings, settings) for key in ids}
    return guide["guides"], equipment, cases


def guide_case_ids(guide, sources):
    exact_keys(guide, {"guides", "omit"}, "guide.toml", ("guides",))
    exact_keys(guide["guides"], DRAWINGS, "guide.toml panel guides", DRAWINGS)
    ids = []
    for station, spec in guide["guides"].items():
        exact_keys(
            spec, {"title", "cases", "safety", "spares"}, station, ("title", "cases", "spares")
        )
        prefix = STATION_PREFIX[station] + "-"
        panel_cases = spec["cases"]
        if (
            not isinstance(panel_cases, list)
            or not panel_cases
            or any(not isinstance(case, str) or not case.startswith(prefix) for case in panel_cases)
        ):
            raise ValueError(f"guide.toml: {station} must list its own cases in print order")
        ids.extend(panel_cases)
    ids.extend(guide.get("omit", []))
    if len(set(ids)) != len(ids) or set(ids) != sources:
        raise ValueError("guide.toml: list each case once in its panel guide or omit")
    return ids


def digests(paths):
    return {
        path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(set(paths))
    }


def source_digests(cases):
    return digests(
        [
            *evidence.source_inputs(),
            *evidence.REPORTS,
            *(SOURCE / name for name in ("guide.toml", "equipment.toml", "safety.md")),
            *(
                case_path(case.identifier).with_suffix(suffix)
                for case in cases
                for suffix in (".toml", ".md")
            ),
            Path(__file__),
            Path(__file__).with_name("field_troubleshooting_pdf.py"),
            ROOT / "tools/build_homeowner_guide.py",
            ROOT / "docs/guides/pdf-style.ini",
            *(ROOT / case.data["photo"]["path"] for case in cases),
        ]
    )


def write_candidate(output, native, guide, equipment, cases, *, cover):
    from tools.field_troubleshooting_pdf import render

    hashes = source_digests(cases)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix="field-guide-") as scratch:
        pdf = Path(scratch) / output.name
        render(pdf, native, guide, equipment, cases, cover=cover)
        if source_digests(cases) != hashes:
            raise ValueError("field guide inputs changed during build; rebuild the candidate")
        record = {"inputs": hashes, "pdf_sha256": hashlib.sha256(pdf.read_bytes()).hexdigest()}
        pdf.replace(output)
        output.with_suffix(".json").write_text(
            json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )


def check_candidate(output, cases):
    record = json.loads(output.with_suffix(".json").read_text(encoding="utf-8"))
    if record != {
        "inputs": source_digests(cases),
        "pdf_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }:
        raise ValueError(f"{output.name} or its inputs changed; rebuild and review the candidate")
    print(output.resolve())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "validate", "preview", "build", "check"))
    parser.add_argument("case", nargs="?", help="Case ID for preview")
    parser.add_argument("--station", choices=DRAWINGS, help="Limit build or check to one panel")
    parser.add_argument("--output", type=Path, help="Custom PDF path for one panel or case")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--stock-table", type=Path)
    parser.add_argument(
        "--native-dir",
        type=Path,
        help="Verified KiCad export directory with numbered drawing folders",
    )
    args = parser.parse_args()
    try:
        if (args.action == "preview") != (args.case is not None):
            raise ValueError("provide a case ID only for preview")
        if args.station and args.action not in ("build", "check"):
            raise ValueError("use --station with build or check")
        if args.output and not (args.case or args.station):
            raise ValueError("use --output with a case preview or one station")
        guides, equipment, cases = inputs()
        if args.action in ("list", "validate"):
            for key, case in cases.items():
                print(f"{key}  {case.data['title']}")
            return

        if args.case:
            case = cases[args.case]
            jobs = [
                (args.output or BUILD / f"{args.case}.pdf", guides[case.data["station"]], [case])
            ]
        else:
            stations = (args.station,) if args.station else guides
            jobs = [
                (
                    args.output or BUILD / f"{station}-field-troubleshooting.pdf",
                    guides[station],
                    [cases[key] for key in guides[station]["cases"]],
                )
                for station in stations
            ]

        if args.action == "check":
            for output, _, chosen in jobs:
                check_candidate(output, chosen)
            return

        with tempfile.TemporaryDirectory(prefix="field-guide-native-") as scratch:
            native = args.native_dir or Path(scratch) / "native"
            if not args.native_dir:
                if not args.stock_table:
                    raise ValueError("provide --stock-table with --kicad-cli, or use --native-dir")
                check_kicad.cli_check(check_kicad.check(), args.kicad_cli, args.stock_table, native)
            for output, guide, chosen in jobs:
                write_candidate(output, native, guide, equipment, chosen, cover=not args.case)
                print(output.resolve())
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
