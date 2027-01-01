"""Install the fixture over USB. Only explicit supervised installations may enable outputs."""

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

from fixture.setup.boot import BUILD, MODES, ROLES
from tools.appliance_image import drawing_hashes, image_path, revision, startup


def _check_role(files, name):
    """Validate each role independently, including the inactive role."""
    config = json.loads(files[name + ".json"])
    if config["station"] != name or config["events"] or "plan" in config:
        raise ValueError("An appliance must start in standby.")
    if config["drawings"] != drawing_hashes(name == "sandfilter"):
        raise ValueError("Drawings changed. Review the fixture and rebuild before installation.")


def unpack(package: Path, root: Path, k9: bool) -> list[str]:
    """Reject a swapped, altered or replay image before touching the board."""
    with ZipFile(package) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
        required = {
            "fixture/setup/boot.py",
            "fixture/setup/button.py",
            "fixture/setup/portal.py",
            "fixture/setup/page.py",
        }
        if k9:
            required.update(
                (
                    "fixture/targets/pico/bench.py",
                    "fixture/targets/pico/das.py",
                    "web/bench.html",
                    "web/bench.js",
                )
            )
        required.update(
            (
                "web/index.html",
                "web/sand.html",
                "households.bin",
                "days.bin",
                "sand-households.bin",
                "sand-days.bin",
                "lakeside.json",
                "sandfilter.json",
                "fixture/core/sandfilter.py",
                "fixture/core/lakeside.py",
            )
        )
        if not required.issubset(files):
            raise ValueError("Incomplete fixture image. Rebuild before installation.")
        if files.get("main.py") != startup(k9):
            raise ValueError("Wrong output mode. Check the image and output selection.")
        if files.get("revision.txt") != revision(files) or any(
            key in files
            for key in (
                "wifi.json",
                "wifi.new",
                "last.json",
                "zone.json",
                "setup-request.json",
                "setup.json",
                "setup.new",
                "wifi.json.new",
                "role.json",
                "switch.json",
            )
        ):
            raise ValueError("Rebuild the appliance image before installation.")
        for role in ROLES:
            _check_role(files, role)
        archive.extractall(root)
    return list(files)


def stop_for_transfer(
    port: str,
    diagnostic: bool,
    *,
    station: str | None = None,
    k9: bool = False,
    windows_kit: bool = False,
) -> list[str]:
    """Stop the watchdog with a reset and check that the console stays available."""
    program = [sys.executable, "-m", "mpremote"] if windows_kit else ["mpremote"]
    remote = [*program, "connect", port]
    check = (
        "import sys, os\n"
        "if sys.platform != 'rp2' or 'Pico 2 W' not in os.uname().machine:\n"
        "    raise ValueError('Expected a Pico 2 W')\n"
        "if 'role.json' not in os.listdir() and 'sandfilter.json' in os.listdir():\n"
        "    raise ValueError('Missing station identity. Check fixture history before installation')\n"
    )
    verify = ""
    if diagnostic:
        verify = (
            "if 'role.json' not in os.listdir() or 'main.py' not in os.listdir():\n"
            "    raise ValueError('Expected the disconnected fixture on this Pico')\n"
            "import json\n"
            "with open('role.json') as src:\n"
            "    if json.load(src) not in ('lakeside','sandfilter'):\n"
            "        raise ValueError('Unknown fixture role')\n"
            "with open('main.py', 'rb') as src:\n"
            f"    if src.read() != {startup(False)!r}:\n"
            "        raise ValueError('Expected the disconnected startup file')\n"
        )
    elif k9:
        verify = _assembly_check()
    else:
        verify = _station_check(station)
    disable = "if 'main.py' in os.listdir(): os.rename('main.py','main.previous')"
    subprocess.run([*remote, "exec", check + verify + disable, "+", "reset"], check=True)
    time.sleep(3)
    ready = "if 'main.py' in os.listdir(): raise ValueError('Check USB port and retry')\n"
    return [*remote, "exec", check + ready]


def prepare_bench(port: str) -> None:
    """Leave the disconnected Pico at a plain console for USB diagnostics."""
    command = stop_for_transfer(port, True)
    command[-1] += (
        "s = os.statvfs('.')\nprint('No main.py. Flash free (KiB):', s[0] * s[4] // 1024)"
    )
    subprocess.run(command, check=True)


def _assembly_check() -> str:
    """Seed only a fresh board or legacy Bench Test. Preserve validated K.9 state on updates."""
    legacy = b"from fixture.targets.pico.bench import main\nmain()\n"
    return (
        "import json\n"
        "files = os.listdir()\n"
        "if 'switch.json' in files: raise ValueError('Finish the station change first')\n"
        "prior = None\n"
        "for name in ('main.py','main.previous'):\n"
        "    if name in files:\n"
        "        with open(name,'rb') as src: prior = src.read()\n"
        "        break\n"
        f"if prior not in (None,{legacy!r},{startup(True)!r}):\n"
        "    raise ValueError('Unexpected program. Check the connected Pico.')\n"
        "if 'role.json' in files:\n"
        "    with open('role.json') as src: mode = json.load(src)\n"
        f"    if mode not in {MODES!r} or (prior != {startup(True)!r} and mode != {BUILD!r}):\n"
        "        raise ValueError('Check the existing fixture assignment.')\n"
        "else:\n"
        f"    if prior == {startup(True)!r}: raise ValueError('Missing fixture state')\n"
        f"    with open('role.new','w') as out: json.dump({BUILD!r},out)\n"
        "    os.rename('role.new','role.json')\n"
    )


def _station_check(station: str | None) -> str:
    """Reject an ambiguous first install or unintended role change before disabling startup."""
    return (
        "import json, os\n"
        f"station = {station!r}\n"
        "if 'switch.json' in os.listdir(): raise ValueError('Finish the station change first')\n"
        "if 'role.json' in os.listdir():\n"
        "    with open('role.json') as src: role = json.load(src)\n"
        f"    if role not in {ROLES!r}: raise ValueError('Unknown fixture role')\n"
        "    if station and station != role: raise ValueError('Use fixture setup to change stations')\n"
        "elif not station:\n"
        "    raise ValueError('Choose --station lakeside or --station sandfilter')\n"
    )


def _initialize_role(station: str | None) -> list[str]:
    """Assign the requested station once, preserving existing station records on updates."""
    check = (
        _station_check(station) + "if 'role.json' not in os.listdir():\n"
        "    with open('role.new','w') as f: json.dump(station,f)\n"
        "    os.rename('role.new','role.json')\n"
    )
    return ["exec", check, "+"]


def _network_settings(root: Path) -> None:
    """Collect optional station credentials privately in the temporary transfer directory."""
    config = dict(ssid=input("Wi-Fi name: "), password=getpass("Wi-Fi password: "))
    override = input("Time zone override (blank for automatic): ").strip()
    if override:
        if override not in {
            line.split()[0] for line in (root / "zones.txt").read_text().splitlines()
        }:
            raise ValueError("Choose a packaged IANA zone.")
        config["zone"] = override
    (root / "wifi.new").write_text(json.dumps(config))


def _copy_files(names: list[str]) -> list[str]:
    """Copy to the same parent on updates, keeping main.py disabled through the transfer."""
    args = ["cp", "-r", "fixture", "web", ":.", "+"]
    for name in names:
        if "/" not in name and name != "main.py":
            args.extend(["cp", name, ":" + name, "+"])
    return args


def install(
    port: str,
    configure: bool,
    package: Path,
    *,
    k9: bool = False,
    station: str | None = None,
    windows_kit: bool = False,
) -> None:
    """Disable the old boot file before copying. Activate the replacement last."""
    with TemporaryDirectory() as temp:
        root = Path(temp)
        names = unpack(package, root, k9)
        if k9 and (configure or station is not None):
            raise ValueError("Use the fixture browser for K.9 setup and commissioning")
        if station is not None and station not in ROLES:
            raise ValueError("Unknown station")
        if configure:
            _network_settings(root)
        print("K.9 fixture" if k9 else "Outputs disconnected")
        args = stop_for_transfer(port, False, station=station, k9=k9, windows_kit=windows_kit)
        args.append("+")
        if not k9:
            args.extend(_initialize_role(station))
        args.extend(_copy_files(names))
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
    parser.add_argument("--station", choices=ROLES, help="First disconnected trial only")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--k9-outputs",
        action="store_true",
        help="Install or update the supervised K.9 fixture.",
    )
    modes.add_argument(
        "--prepare-bench",
        action="store_true",
        help="Leave a disconnected Pico at a USB console for diagnostics only.",
    )
    args = parser.parse_args()
    if args.prepare_bench:
        if args.configure or args.station:
            parser.error("--prepare-bench cannot install an image or change settings")
        prepare_bench(args.port)
        sys.exit(0)
    install(
        args.port,
        args.configure,
        image_path(args.k9_outputs),
        k9=args.k9_outputs,
        station=args.station,
    )
