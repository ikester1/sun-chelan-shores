"""Prepare a disconnected Pico development bundle or replay a captured station run."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from fixture.core.planner import FORMAT, LEGACY_FORMAT, Planner, plan_flow
from fixture.targets.pico.adapter import station_type
from tools import sandfilter_inputs
from fixture.core.session import validate
from tools.fixture_inputs import BOARD, CONTROLLER, START, profile

OUTPUT = ROOT.parent / "build/bench-fixture/fixture-replay.zip"
SOURCES = (
    "fixture/__init__.py",
    "fixture/core/__init__.py",
    "fixture/core/lakeside.py",
    "fixture/core/session.py",
    "fixture/core/planner.py",
    "fixture/targets/__init__.py",
    "fixture/targets/pico/__init__.py",
    "fixture/targets/pico/adapter.py",
)
PERIOD = 16 * 7 * 86400


def schedule(source, seed):
    """Pack sixteen weeks of exact desktop intervals without a calendar library on the Pico."""
    data = bytearray()
    remaining = PERIOD
    for duration, rate in source.intervals(seed):
        seconds = min(duration, remaining)
        if not 0 < seconds <= 65535 or not 0 <= rate <= 65535:
            raise ValueError("Household interval outside the package format")
        data.extend(struct.pack("<HH", seconds, rate))
        remaining -= seconds
        if not remaining:
            return bytes(data)


def saved_plan(source, plan) -> tuple:
    """Require a matching station before accepting even a shared fault such as power loss."""
    station = source.station()
    fmt = getattr(station, "plan_format", FORMAT)
    legacy = fmt == FORMAT and plan["format"] == LEGACY_FORMAT
    valid = (
        ({"format", "rows"}, {"format", "rows", "exercise"})
        if legacy
        else ({"format", "rows", "flow"},)
    )
    if not (legacy or plan["format"] == fmt) or set(plan) not in valid:
        raise ValueError("Choose a saved plan for this station.")
    flow = plan_flow(plan)
    Planner(station).begin(plan["rows"], flow)
    return plan["rows"], flow


def drawing_hashes(sand: bool) -> list[str]:
    """Bind a station to both its controller and the K.9 board for USB installation."""
    controller = sandfilter_inputs.CONTROLLER if sand else CONTROLLER
    return [sha256(path.read_bytes()).hexdigest() for path in (controller, BOARD)]


def prepare(source, plan):
    """Bind the scenario to the checked drawings, implementation, time origin and inflow."""
    rows = None
    name = source.station_type.name
    sand = name == "sandfilter"
    if isinstance(plan, dict) and "format" in plan:
        rows, flow = saved_plan(source, plan)
        plan = {"seed": 2 if sand else 1, "events": [[0, "mode", flow]]}
    if (
        not isinstance(plan, dict)
        or set(plan) != {"seed", "events"}
        or type(plan["seed"]) is not int
        or not isinstance(plan["events"], list)
    ):
        raise ValueError("Expected a household seed and an ordered event list")
    params = source.parameters()
    validate(params, plan["events"], source.station_type)
    data = schedule(source, plan["seed"])
    files = {name: (ROOT / name).read_bytes() for name in SOURCES}
    if sand:
        path = "fixture/core/sandfilter.py"
        files[path] = (ROOT / path).read_bytes()
    config = dict(
        station=name,
        seed=plan["seed"],
        start=START,
        params=params,
        schedule_bytes=len(data),
        drawings=drawing_hashes(sand),
    )
    digest = sha256(json.dumps(config, sort_keys=True).encode())
    for content in files.values():
        digest.update(content)
    digest.update(data)
    # A replay uses the controls actually executed, which can differ from the submitted plan.
    config.update(identity=digest.hexdigest(), events=plan["events"])
    if rows is not None:
        config["plan"] = rows
        config["flow"] = flow
    files["households.bin"] = data
    files[name + ".json"] = json.dumps(config).encode()
    return files


def combine(lake: dict, sand: dict) -> dict:
    """Share the engine while keeping the two reviewed schedules and models distinct."""
    files = lake.copy()
    for name in ("fixture/core/sandfilter.py", "sandfilter.json"):
        files[name] = sand[name]
    files["sand-households.bin"] = sand["households.bin"]
    return files


def save(files, output=OUTPUT):
    """Write the prepared files without collecting settings or logs from disk."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as package:
        for name, content in files.items():
            package.writestr(name, content)


def preview(files, seconds, expected=None):
    """Replay the packaged inputs on the workstation and check any recorded edges."""
    from io import BytesIO
    from fixture.core.session import intervals
    from fixture.targets.workstation.adapter import Run

    name = "sandfilter" if "sandfilter.json" in files else "lakeside"
    config = json.loads(files[name + ".json"])
    run = Run(
        config["params"],
        intervals(BytesIO(files["households.bin"])),
        events=config["events"],
        station_type=station_type(name),
    )
    if "plan" in config:
        run.session.begin(config["plan"], config["flow"])
    words = [[0, run.station.panel.word]]
    for second in range(1, seconds + 1):
        run.advance(1, background=True)
        if run.station.panel.word != words[-1][1]:
            words.append([second, run.station.panel.word])
    print(run.status())
    if expected is not None and words != expected:
        raise ValueError("Command transitions differ from the captured run")
    return words


def replay(source, path):
    """Require a complete, gap-free run and matching physical inputs before comparing words."""
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if (
        not rows
        or len(rows[0]) != 3
        or rows[0][0] != "start"
        or len(rows[-1]) != 3
        or rows[-1][0] != "end"
    ):
        raise ValueError("Replay requires a complete capture from boot")
    if rows[-1][2] != len(rows) - 1 or any(row[0] not in ("control", "word") for row in rows[1:-1]):
        raise ValueError("Capture contains a gap or an unexpected event")
    plan = {"seed": rows[0][2], "events": [row[1] for row in rows if row[0] == "control"]}
    if (
        type(rows[-1][1]) is not int
        or rows[-1][1] < 0
        or any(e[0] > rows[-1][1] for e in plan["events"])
    ):
        raise ValueError("Invalid capture duration")
    files = prepare(source, plan)
    if json.loads(files[source.station_type.name + ".json"])["identity"] != rows[0][1]:
        raise ValueError("Fixture revision or household inputs differ from the capture")
    expected = [row[1:] for row in rows if row[0] == "word"]
    preview(files, rows[-1][1], expected)
    print("All commanded word transitions match the capture.")


def main():
    """Build a reviewed package or compare an exported development trace offline."""
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--scenario", type=Path, help="Saved graphical plan or development controls from Standby"
    )
    group.add_argument("--replay", type=Path, help="Captured Pico event lines from boot to close")
    parser.add_argument(
        "--preview", type=int, help="Run the first N seconds offline before packaging"
    )
    parser.add_argument(
        "--role",
        choices=("lakeside", "sandfilter"),
        default="lakeside",
        help="Role for the scenario or replay",
    )
    args = parser.parse_args()
    source = sandfilter_inputs.profile() if args.role == "sandfilter" else profile()
    if args.replay:
        if args.preview is not None:
            parser.error("Replay already supplies the elapsed time")
        replay(source, args.replay)
        return
    plan = (
        json.loads(args.scenario.read_text())
        if args.scenario
        else {"seed": 2 if args.role == "sandfilter" else 1, "events": []}
    )
    files = prepare(source, plan)
    if args.preview is not None:
        if args.preview < 0:
            parser.error("Specify nonnegative seconds")
        preview(files, args.preview)
    if args.role == "sandfilter":
        combined = combine(prepare(profile(), {"seed": 1, "events": []}), files)
    else:
        combined = combine(files, prepare(sandfilter_inputs.profile(), {"seed": 2, "events": []}))
    save(combined)
    print("Offline replay data for both roles", OUTPUT)


if __name__ == "__main__":
    main()
