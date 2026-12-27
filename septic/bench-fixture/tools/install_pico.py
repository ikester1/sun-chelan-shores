"""Install one station over USB. Only an explicit K.9 installation may enable outputs."""

import argparse
from getpass import getpass
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

if __name__ == "__main__":
    sys.path[:0] = [str(Path(__file__).resolve().parents[n]) for n in (1, 2)]

from tools.appliance_image import image_path, revision, startup
from tools.build_pico import drawing_hashes


def unpack(package: Path, root: Path, k9: bool, station: str | None) -> tuple:
    """Reject a swapped, altered or replay image before touching the board."""
    with ZipFile(package) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
        stations = [name for name in ("lakeside", "sandfilter") if name + ".json" in files]
        if len(stations) != 1 or (station is not None and station != stations[0]):
            raise ValueError("Expected a single matching station package.")
        name = stations[0]
        if files.get("main.py") != startup(name, k9):
            raise ValueError("Wrong output mode. Check the image and --k9-outputs selection.")
        if files.get("revision.txt") != revision(files) or any(
            key in files for key in ("wifi.json", "last.json", "zone.json")
        ):
            raise ValueError("Rebuild the appliance image before installation.")
        config = json.loads(files[name + ".json"])
        if config["station"] != name or config["events"] or "plan" in config:
            raise ValueError("An appliance must start in standby.")
        if config["drawings"] != drawing_hashes(name == "sandfilter"):
            raise ValueError(
                "Drawings changed. Review the fixture and rebuild before installation."
            )
        archive.extractall(root)
    return name, list(files)


def stop_for_transfer(port: str, station: str, bench: bool) -> list[str]:
    """Stop the watchdog with a reset and check that the console stays available."""
    other = "lakeside.json" if station == "sandfilter" else "sandfilter.json"
    remote = ["mpremote", "connect", port]
    check = (
        "import sys, os\n"
        "if sys.platform != 'rp2' or 'Pico 2 W' not in os.uname().machine:\n"
        "    raise ValueError('Expected a Pico 2 W')\n"
        f"if '{other}' in os.listdir():\n"
        "    raise ValueError('This Pico belongs to the other station')\n"
    )
    verify = ""
    if bench:
        verify = (
            f"if '{station}.json' not in os.listdir() or 'main.py' not in os.listdir():\n"
            "    raise ValueError('Expected the disconnected fixture on this Pico')\n"
            "with open('main.py', 'rb') as src:\n"
            f"    if src.read() != {startup(station, False)!r}:\n"
            "        raise ValueError('Expected the disconnected startup file')\n"
        )
    disable = "if 'main.py' in os.listdir(): os.rename('main.py','main.previous')"
    subprocess.run([*remote, "exec", check + verify + disable, "+", "reset"], check=True)
    time.sleep(3)
    ready = "if 'main.py' in os.listdir(): raise ValueError('Check USB port and retry')\n"
    return [*remote, "exec", check + ready]


def prepare_bench(port: str, station: str) -> None:
    """Leave the tested bare Pico at the prompt for the temporary step 08 commands."""
    command = stop_for_transfer(port, station, True)
    command[-1] += (
        "s = os.statvfs('.')\nprint('No main.py. Flash free (KiB):', s[0] * s[4] // 1024)"
    )
    subprocess.run(command, check=True)


def install(
    port: str, configure: bool, package: Path, *, k9: bool = False, station: str | None = None
) -> None:
    """Disable the old boot file before copying. Activate the replacement last."""
    with TemporaryDirectory() as temp:
        root = Path(temp)
        station, names = unpack(package, root, k9, station)
        if configure:
            config = dict(ssid=input("Wi-Fi name: "), password=getpass("Wi-Fi password: "))
            override = input("Time zone override (blank for automatic): ").strip()
            if override:
                if override not in {
                    line.split()[0] for line in (root / "zones.txt").read_text().splitlines()
                }:
                    raise ValueError("Choose a packaged IANA zone.")
                config["zone"] = override
            (root / "wifi.new").write_text(json.dumps(config))
        print(station, "· K.9 outputs enabled on boot" if k9 else "· Outputs disconnected")
        args = [*stop_for_transfer(port, station, False), "+"]
        # Copy into the same parent on first install and update. An existing
        # :fixture/ destination would put the new code under fixture/fixture/.
        args.extend(["cp", "-r", "fixture", "web", ":.", "+"])
        for name in names:
            if "/" not in name and name != "main.py":
                args.extend(["cp", name, ":" + name, "+"])
        if configure:
            args.extend(
                [
                    "cp",
                    "wifi.new",
                    ":wifi.new",
                    "+",
                    "exec",
                    "import os; os.rename('wifi.new','wifi.json')",
                    "+",
                ]
            )
        args.extend(
            [
                "cp",
                "main.py",
                ":main.new",
                "+",
                "exec",
                "import os; os.rename('main.new','main.py')",
                "+",
                "reset",
            ]
        )
        subprocess.run(args, check=True, cwd=temp)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("port", help="Explicit USB port of a dedicated Pico 2 W")
    parser.add_argument("--configure", action="store_true", help="Replace device Wi-Fi settings")
    parser.add_argument(
        "--sandfilter", action="store_true", help="Install the Sand Filter appliance"
    )
    parser.add_argument(
        "--k9-outputs",
        action="store_true",
        help="Install the supervised K.9 image. Drives pins at boot.",
    )
    parser.add_argument(
        "--prepare-bench",
        action="store_true",
        help="Set aside the disconnected startup on a bare Pico before assembly step 08.",
    )
    args = parser.parse_args()
    station = "sandfilter" if args.sandfilter else "lakeside"
    if args.prepare_bench:
        if args.configure or args.k9_outputs:
            parser.error("--prepare-bench cannot install an image or change settings")
        prepare_bench(args.port, station)
        sys.exit(0)
    install(
        args.port,
        args.configure,
        image_path(station, args.k9_outputs),
        k9=args.k9_outputs,
        station=station,
    )
