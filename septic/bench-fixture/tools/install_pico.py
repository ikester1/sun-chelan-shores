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

from tools.appliance_image import image_path, revision, startup
from tools.build_pico import drawing_hashes


def _check_role(files, name):
    """Validate each role independently, including the inactive role."""
    config = json.loads(files[name + ".json"])
    if config["station"] != name or config["events"] or "plan" in config:
        raise ValueError("An appliance must start in standby.")
    if config["drawings"] != drawing_hashes(name == "sandfilter"):
        raise ValueError("Drawings changed. Review the fixture and rebuild before installation.")


def unpack(package: Path, root: Path, k9: bool, bench: bool = False) -> list[str]:
    """Reject a swapped, altered or replay image before touching the board."""
    with ZipFile(package) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
        required = {
            "lakeside.json",
            "sandfilter.json",
            "web/index.html",
            "web/sand.html",
            "households.bin",
            "days.bin",
            "sand-households.bin",
            "sand-days.bin",
            "fixture/setup/boot.py",
            "fixture/setup/button.py",
            "fixture/setup/portal.py",
            "fixture/setup/page.py",
            "fixture/core/sandfilter.py",
            "fixture/core/lakeside.py",
        }
        if bench:
            required.update(("fixture/targets/pico/bench.py", "web/bench.html", "web/bench.js"))
        if not required.issubset(files):
            raise ValueError("Incomplete fixture image. Rebuild before installation.")
        if files.get("main.py") != startup(k9, bench):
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
        for role in ("lakeside", "sandfilter"):
            _check_role(files, role)
        archive.extractall(root)
    return list(files)


def stop_for_transfer(port: str, bench: bool, check_wifi: bool = False) -> list[str]:
    """Stop the watchdog with a reset and check that the console stays available."""
    remote = ["mpremote", "connect", port]
    check = (
        "import sys, os\n"
        "if sys.platform != 'rp2' or 'Pico 2 W' not in os.uname().machine:\n"
        "    raise ValueError('Expected a Pico 2 W')\n"
        "if 'role.json' not in os.listdir() and 'sandfilter.json' in os.listdir():\n"
        "    raise ValueError('Missing station identity. Check fixture history before installation')\n"
    )
    verify = ""
    if bench:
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
    if check_wifi:
        verify += (
            "import json, machine\n"
            "with open('wifi.json') as f: settings=json.load(f)\n"
            "if not settings.get('ssid'): raise ValueError('Set up Wi-Fi first')\n"
            "uid=machine.unique_id()\n"
            "print('Open http://fixture-%04d.local/' % ((uid[-2]*256+uid[-1])%10000))\n"
        )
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


def _initialize_role():
    """Initialize a new fixture once. Never infer a change from the installed model files."""
    check = (
        "import os, json\n"
        "if 'role.json' not in os.listdir():\n"
        "    role = 'lakeside'\n"
        "    with open('role.new','w') as f: json.dump(role,f)\n"
        "    os.rename('role.new','role.json')\n"
    )
    return ["exec", check, "+"]


def install(
    port: str, configure: bool, package: Path, *, k9: bool = False, bench: bool = False
) -> None:
    """Disable the old boot file before copying. Activate the replacement last."""
    with TemporaryDirectory() as temp:
        root = Path(temp)
        names = unpack(package, root, k9, bench)
        if bench and configure:
            raise ValueError("Configure Wi-Fi on the disconnected image first")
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
        if not bench:
            print("K.9 outputs enabled on boot" if k9 else "Outputs disconnected")
        args = [*stop_for_transfer(port, False, check_wifi=bench), "+", *_initialize_role()]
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
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--bench-test", action="store_true", help="Install supervised iPad relay checks"
    )
    modes.add_argument(
        "--k9-outputs",
        action="store_true",
        help="Install the supervised K.9 image. Drives pins at boot.",
    )
    modes.add_argument(
        "--prepare-bench",
        action="store_true",
        help="Leave a disconnected Pico at a USB console for diagnostics only.",
    )
    args = parser.parse_args()
    if args.prepare_bench:
        if args.configure or args.k9_outputs:
            parser.error("--prepare-bench cannot install an image or change settings")
        prepare_bench(args.port)
        sys.exit(0)
    install(
        args.port,
        args.configure,
        image_path(args.k9_outputs, args.bench_test),
        bench=args.bench_test,
        k9=args.k9_outputs,
    )
