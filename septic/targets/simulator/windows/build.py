#!/usr/bin/env python3
"""Stage an isolated embedded runtime and compile the per-user Windows installer."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[3]
REPO = ROOT.parent
SOURCE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(REPO / "tools/guides"))


# Compare every byte of supplied external inputs before copying or extracting them.
def verify(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Input checksum mismatch: " + str(path))


# Windows review builds can record changed sources, but must still match every PDF checksum.
def guides(destination, allow_stale):
    from build_guides import reader_files

    files, stale = reader_files(allow_stale=allow_stale)
    destination.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (destination / name).write_bytes(data)
    return {
        "sha256": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
        "potentially_stale": stale,
    }


# Stage source assets and clean templates; never copy runtime data or a development input snapshot.
def stage(output, python_zip, tzdata_wheel, allow_stale=False):
    dependencies = json.loads((SOURCE / "dependencies.json").read_text())
    verify(python_zip, dependencies["python"]["sha256"])
    verify(tzdata_wheel, dependencies["tzdata"]["sha256"])
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for folder in ("runtime", "vendor", "app"):
        path = output / folder
        if path.exists():
            shutil.rmtree(path)
    with zipfile.ZipFile(python_zip) as archive:
        archive.extractall(output / "runtime")
    with zipfile.ZipFile(tzdata_wheel) as archive:
        archive.extractall(output / "vendor")
    # Validate configurations against the verified timezone data on the build host too.
    sys.path.insert(0, str((output / "vendor").resolve()))
    (output / "runtime/python312._pth").write_text(
        "python312.zip\n.\n../app\n../vendor\n", encoding="utf-8"
    )
    for folder in ("core", "targets/simulator"):
        for path in (ROOT / folder).rglob("*"):
            rel = path.relative_to(ROOT)
            # The local fixture bridge and both control panels are development-only.
            if not path.is_file() or {"__pycache__", "bench"}.intersection(rel.parts):
                continue
            if path.suffix not in (".py", ".html", ".js", ".css", ".json", ".ps1"):
                continue
            if "windows" in rel.parts and path.name not in (
                "__init__.py",
                "storage.py",
                "runtime.py",
                "launch.py",
                "open-browser.ps1",
            ):
                continue
            if path.suffix == ".json" and path.name not in (
                "defaults.json",
                "config.json",
                "mountainside-config.json",
                "distribution.json",
                "introduction-history.json",
            ):
                continue
            target = output / "app" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    from tools.build_metadata import target_metadata

    (output / "app/core/build_target.py").write_text(target_metadata("simulator"), encoding="utf-8")
    (output / "app/targets/__init__.py").write_text("", encoding="utf-8")
    # No backend reads the checkout's mutable input snapshots or recipient configuration.
    from core.configuration import load, installation_json

    for i, name in enumerate(("config.json", "mountainside-config.json")):
        config = load(ROOT / "targets/simulator" / name)
        config.update(
            target="simulator",
            recipients=[],
            partner={
                "name": "Sand Filter" if i == 0 else "Lift Station",
                "number": "+1206555018" + str(1 - i),
                "service": "enabled",
                "interval_seconds": 7200,
                "reply_seconds": 300,
            },
            station_number="+1206555018" + str(i),
            simulator_peer_number="+1206555018" + str(1 - i),
        )
        (output / "app/targets/simulator" / name).write_text(
            installation_json(config), encoding="utf-8"
        )
    image = output / "app/docs/images/septic-system-overview.png"
    image.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "docs/images/septic-system-overview.png", image)
    from targets.simulator.tank_reference import REFERENCE

    reference = output / "app" / REFERENCE
    reference.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / REFERENCE, reference)
    from targets.simulator.introduction_history import load as history_load
    from targets.simulator.virtual_system import defaults

    if (
        history_load(
            defaults(),
            [
                load(ROOT / "targets/simulator" / name)["system_name"]
                for name in ("config.json", "mountainside-config.json")
            ],
        )
        is None
    ):
        raise ValueError(
            "Introduction history needs regeneration; run tools/check_introduction.py --regenerate-history"
        )
    record = guides(output / "app/docs/guides", allow_stale)
    from core.software_version import version_for
    from targets.simulator.distribution import read_version

    record.update(
        distribution_version=read_version(),
        version=version_for("simulator"),
        dependencies=dependencies,
        platform="Windows x64",
        purpose="HOA simulator evaluation; not installed monitor software",
    )
    (output / "package.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    # Bundle a plain-text companion that opens without a Markdown or development application.
    note = (ROOT / "docs/sources/simulator/homeowner-invitation.md").read_text(encoding="utf-8")
    (output / "Read Me First.txt").write_text(
        note.replace("**", "").replace("# ", ""), encoding="utf-8"
    )
    (output / "README.txt").write_text(
        "Sun Chelan Shores Septic Simulator\nThis demonstration sends no real texts and does not connect to the septic system.\nUse the Start menu to open the simulator, its guides, or Stop Simulator.\nUninstall removes saved simulator settings and subscriptions. Replacement upgrades preserve them.\nThird-party notices: runtime/LICENSE.txt and vendor/tzdata-*.dist-info/licenses/.\n",
        encoding="utf-8",
    )
    return record


# Build explicitly, never as part of normal simulator or monitor builds.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-zip", required=True, type=Path)
    parser.add_argument("--tzdata-wheel", required=True, type=Path)
    parser.add_argument("--stage", type=Path, default=ROOT / "build/windows/payload")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/windows")
    parser.add_argument("--iscc", type=Path)
    parser.add_argument(
        "--acceptance",
        action="store_true",
        help="Separate installer identity and data for nondestructive workstation acceptance",
    )
    parser.add_argument(
        "--allow-stale-guides",
        action="store_true",
        help="Build a review installer with verified approved PDFs; record changed source fingerprints",
    )
    args = parser.parse_args()
    record = stage(args.stage, args.python_zip, args.tzdata_wheel, args.allow_stale_guides)
    record["acceptance"] = args.acceptance
    (args.stage / "package.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))
    if args.iscc:
        args.output.mkdir(parents=True, exist_ok=True)
        name = (
            "SunChelanSepticSimulator-"
            + str(record["distribution_version"])
            + ("-acceptance" if args.acceptance else "")
            + ("-review" if record["potentially_stale"] else "")
            + "-setup"
        )
        subprocess.run(
            [
                str(args.iscc),
                "/DPayload=" + str(args.stage.resolve()),
                "/DVersion=" + str(record["distribution_version"]),
                "/DOutput=" + str(args.output.resolve()),
                "/DOutputName=" + name,
                *(["/DAcceptance=1"] if args.acceptance else []),
                str(SOURCE / "setup.iss"),
            ],
            check=True,
        )
        installer = args.output / (name + ".exe")
        (args.output / (name + ".sha256")).write_text(
            hashlib.sha256(installer.read_bytes()).hexdigest() + "  " + installer.name + "\n",
            encoding="ascii",
            newline="\n",
        )


if __name__ == "__main__":
    main()
