"""Rehearse two weeks of Pico history with simulated outputs under Unix MicroPython."""

from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
import json
import operator
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from tools.build_appliance import bundle
from tools.fixture_inputs import START, ZONE
from tools.pico_trial import interpreter

SPAN = 14 * 86400


def compare(label: str, actual: list, expected: list) -> None:
    """Stop at the first missing, duplicated or changed observation."""
    for i, (got, want) in enumerate(zip_longest(actual, expected), 1):
        if got != want:
            raise ValueError(f"{label} record {i}: got {got}, expected {want}")


def check_plan(records: list, plan: dict | None) -> None:
    """Derive the expected timeline from the submitted file, independent of the planner."""
    flow = plan["flow"] if plan else "normal"
    controls = [[0, "mode", flow]]
    failures, pauses, steps = {}, [], []
    for index, row in enumerate(plan["rows"] if plan else (), 1):
        if row["when"] != "after":
            raise ValueError("These reference trials require elapsed delays")
        start, duration = row["value"], row["duration"]
        part, fault = row["part"], row["fault"]
        end = start + duration
        for second, state in ((0, "pending"), (start, "active"), (end, "done")):
            steps.append((second, f"{index} {part} {state}"))
        if part == "inflow":
            controls.append([start, "pause_inflow", duration])
            pauses.extend(
                [(start, f"Inflow paused for {duration} s"), (end, "Scheduled pause ended")]
            )
        else:
            controls.append([start, "fail", part, fault, duration])
            # A new fault on the same equipment at the same second replaces the old one.
            failures[start, part] = fault
            failures.setdefault((end, part), "cleared")
    if flow != "normal":
        controls.append([SPAN, "mode", "normal"])
    actual = [r[1] for r in records if r[0] == "control"]
    compare("control", actual, controls)
    events = [r for r in records if r[0] == "event"]
    compare(
        "failure",
        [(r[1], r[3]) for r in events if r[2] == "Failure"],
        [(t, f"{part} {value}") for (t, part), value in sorted(failures.items())],
    )
    compare(
        "pause",
        [(r[1], r[3]) for r in events if r[2] == "Station" and "pause" in r[3]],
        pauses,
    )
    changes = [
        (r[1], step)
        for r in events
        if r[2] == "Experiment"
        for step in r[3].split(" · ")[1].split(", ")
    ]
    compare("step", changes, sorted(steps, key=operator.itemgetter(0)))
    compare("plan", [r[1:] for r in records if r[0] == "plan"], [[0, plan]] if plan else [])


def check_export(
    data: bytes, commands: list, plan: dict | None, station: str, revision: str
) -> int:
    """Validate the downloaded bytes against every simulated pin change, including boot."""
    capture = json.loads(data)
    records = capture["records"]
    state = capture["state"]
    if (
        capture["station"] != station
        or capture["format"] != station + "-appliance-v1"
        or state["health"]["revision"] != revision
    ):
        raise ValueError("Wrong station or software revision")
    if state["health"]["outputs"] != "K.9":
        raise ValueError("Expected K.9 pin observations")
    if capture["storage_error"] or capture["damaged_records_or_segments"]:
        raise ValueError("History is damaged or storage failed")
    if capture["first_segment"] != "events-000000001" or records[0][0] != "boot":
        raise ValueError("The beginning of the trial was retired")
    if state["second"] != SPAN or state["health"]["missed"] or any(r[0] == "gap" for r in records):
        raise ValueError("Incomplete observation period")
    if state["plan"]["state"] != ("completed" if plan else "idle"):
        raise ValueError("Unexpected experiment state")
    compare(
        "boot",
        [r[1:] for r in records if r[0] == "boot"],
        [[state["run"], revision, "test reset", "K.9"]],
    )
    compare("DAS", [r[1:] for r in records if r[0] == "word"], commands)
    compare(
        "clock",
        [r[1:3] for r in records if r[0] == "clock"],
        [[t, START + t] for t in range(0, SPAN + 1, 3600)],
    )
    check_plan(records, plan)
    return len(records)


def rehearse(files: dict, name: str, plan: dict | None) -> None:
    """Run an isolated copy of the image without access to real pins or station data."""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for path, content in files.items():
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        request = dict(plan, op="begin") if plan else dict(op="inflow", paused=False)
        (root / "case.json").write_text(json.dumps([name, START, ZONE.key, SPAN, request]))
        (root / "run.py").write_bytes((ROOT / "tests/pico_history.py").read_bytes())
        subprocess.run([*interpreter(), "-X", "heapsize=360K", "run.py"], cwd=root, check=True)
        commands = [
            list(map(int, line.split()))
            for line in (root / "observed.txt").read_text().splitlines()
        ]
        data = (root / "download.json").read_bytes()
        count = check_export(data, commands, plan, name, files["revision.txt"].decode())
        segments = list(root.glob("events-*"))
        print(
            name,
            "faults" if plan else "normal",
            dict(
                commands=len(commands),
                records=count,
                segments=len(segments),
                history_bytes=sum(f.stat().st_size for f in segments),
                download_bytes=len(data),
            ),
            flush=True,
        )


def main() -> None:
    """Run the original library plan and an ordinary fortnight for each station."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = []
        files = bundle(k9=True)
        for name in ("lakeside", "sandfilter"):
            plan = json.loads((ROOT / "experiments" / (name + "-14-day.json")).read_bytes())
            for case in (None, plan):
                runs.append(pool.submit(rehearse, files, name, case))
        for run in runs:
            run.result()


if __name__ == "__main__":
    main()
