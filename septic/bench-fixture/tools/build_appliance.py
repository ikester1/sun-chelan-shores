"""Build one fixture for both stations, with disconnected, Bench Test and supervised station modes."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import sys
from zoneinfo import ZoneInfo, available_timezones

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from fixture.web import planner_page
from tools.appliance_image import image_path, revision, startup
from tools.build_pico import SOURCES, combine, prepare, save
from tools.fixture_inputs import profile
from tools.sandfilter_inputs import profile as sand_profile


def transitions(name: str) -> list:
    """Reduce the host IANA rules to dated offset and label changes through 2037."""
    zone = ZoneInfo(name)

    def reading(stamp):
        """Read both fields so label-only changes also survive."""
        dt = datetime.fromtimestamp(stamp, timezone.utc).astimezone(zone)
        return int(dt.utcoffset().total_seconds()), dt.tzname()

    start, end = 1735689600, 2145916800
    rows = [[start, *reading(start)]]
    while start < end:
        finish = min(start + 7 * 86400, end)
        current = reading(finish)
        if list(current) != rows[-1][1:]:
            lo, hi = start, finish
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if reading(mid) == current:
                    hi = mid
                else:
                    lo = mid
            rows.append([hi, *current])
        start = finish
    return rows


def calendars(names) -> dict:
    """Share identical rules and let the Pico load just one zone at a time."""
    index, data, seen = [], bytearray(), {}
    for name in sorted(names):
        rule = json.dumps(transitions(name), separators=(",", ":")).encode() + b"\n"
        if rule not in seen:
            seen[rule] = len(data)
            data.extend(rule)
        index.append(f"{name} {seen[rule]}\n")
    return {"zones.txt": "".join(index).encode(), "rules.txt": bytes(data)}


def day_index(schedule: bytes) -> bytes:
    """Locate each day in the packed schedule without scanning whole weeks at boot."""
    index, second, target = bytearray(), 0, 0
    for pos in range(0, len(schedule), 4):
        length = struct.unpack_from("<H", schedule, pos)[0]
        if second + length > target:
            index.extend(struct.pack("<II", pos, target - second))
            target += 86400
        second += length
    return bytes(index)


def _station_files(names):
    """Bind both stations to their drawings, schedules, clock rules and browser pages."""
    files = combine(
        prepare(profile(), {"seed": 1, "events": []}),
        prepare(sand_profile(), {"seed": 2, "events": []}),
    )
    for prefix in ("", "sand-"):
        files[prefix + "days.bin"] = day_index(files[prefix + "households.bin"])
    files.update(calendars(available_timezones() - {"localtime"} if names is None else names))
    files["web/index.html"] = planner_page(sand=False)
    files["web/sand.html"] = planner_page(sand=True)
    for name in ("style.css", "app.js"):
        files["web/" + name] = (ROOT / "fixture/web" / name).read_bytes()
    files["web/station-parts.js"] = (
        ROOT.parent / "targets/simulator/web/station-parts.js"
    ).read_bytes()
    return files


def bundle(names=None, *, k9: bool = False, bench: bool = False) -> dict:
    """Bench Test uses the shared drivers without loading any station data."""
    if bench:
        files = {name: (ROOT / name).read_bytes() for name in SOURCES}
        for name in ("bench.html", "bench.js"):
            files["web/" + name] = (ROOT / "fixture/web" / name).read_bytes()
    else:
        files = _station_files(names)
    for path in [
        ROOT / "fixture/core/view.py",
        *sorted((ROOT / "fixture/setup").glob("*.py")),
        *sorted((ROOT / "fixture/targets/pico").glob("*.py")),
    ]:
        if bench or path.name != "bench.py":
            files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    files["main.py"] = startup(k9, bench)
    files["revision.txt"] = revision(files)
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--bench-test", action="store_true", help="iPad relay tests, all off at boot"
    )
    modes.add_argument(
        "--k9-outputs", action="store_true", help="Separate image for supervised K.9 GPIO tests"
    )
    args = parser.parse_args()
    files = bundle(k9=args.k9_outputs, bench=args.bench_test)
    output = image_path(args.k9_outputs, args.bench_test)
    save(files, output)
    mode = "K.9 outputs enabled on boot." if args.k9_outputs else "Outputs disconnected."
    if args.bench_test:
        mode = "Bench Test. Manual outputs only."
    print(mode, sum(map(len, files.values())), "bytes in", output)
