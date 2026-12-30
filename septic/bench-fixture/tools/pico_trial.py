"""Run the packaged MicroPython main under a separate, detachable Unix terminal."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def interpreter() -> list[str]:
    """Use an installed interpreter or the locally extracted Ubuntu runtime."""
    mp = shutil.which("micropython")
    if mp:
        return [mp]
    usr = ROOT.parent / ".local/pico/runtime/usr"
    if not (usr / "bin/micropython").is_file():
        raise RuntimeError(
            "Install the Unix micropython package first. See bench-fixture/README.md."
        )
    return [
        "env",
        "LD_LIBRARY_PATH=" + str(usr / "lib/x86_64-linux-gnu"),
        str(usr / "bin/micropython"),
    ]


def command(port: int, zone: str) -> list[str]:
    """Run the shipped startup file without any workstation model or monitor in the process."""
    return [
        "env",
        f"FIXTURE_PORT={port}",
        "FIXTURE_ZONE=" + zone,
        *interpreter(),
        "-X",
        "heapsize=360K",
        "main.py",
    ]


def start_trial(tmux, root: Path, name: str, port: int) -> None:
    """Refresh packaged files only on a fresh start, preserving history, zone and saved plan."""
    sys.path[:0] = [str(ROOT), str(ROOT.parent)]
    from tools.build_appliance import bundle

    app = root / "appliance"
    zone = os.environ.get("TZ") or str(Path("/etc/localtime").resolve()).split("zoneinfo/")[-1]
    files = bundle()
    role = app / "role.json"
    if role.exists() and json.loads(role.read_text()) != name:
        raise ValueError("Trial directory belongs to another station")
    files["role.json"] = json.dumps(name).encode()
    if zone.encode() + b" " not in files["zones.txt"]:
        zone = "America/Los_Angeles"
    for filename, content in files.items():
        path = app / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    subprocess.run(
        tmux(
            "new-session",
            "-d",
            "-c",
            str(app),
            "-s",
            name,
            "-x",
            "128",
            "--",
            *command(port, zone),
        ),
        check=True,
    )
    for _ in range(100):
        pane = subprocess.run(
            tmux("capture-pane", "-t", f"={name}:0.0", "-p"), capture_output=True, text=True
        )
        if f"{name} ready at" in pane.stdout:
            return
        if pane.returncode:
            break
        time.sleep(0.05)
    raise RuntimeError(
        f"Pico trial did not start. Check the Unix MicroPython runtime and loopback port {port}."
    )
