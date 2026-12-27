#!/usr/bin/env python3
"""Build a complete source archive or common code plus one implemented target.

Simulator deliveries start with clean inputs and recipient data. Source archives
also exclude private/runtime state; back up installation data separately.
"""

import argparse
import gzip
import io
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]


# Require schematic PDFs built from the current KiCad sources.
def verify_schematic_guides():
    import sys

    sys.path.insert(0, str(ROOT))
    from tools import build_service_set
    from tools.generate_controller_timing import generate

    generate(check=True)
    from tools.check_guide_contracts import require

    require()
    build_service_set.check()
    from tools.guide_fingerprints import schematic_receipt_checksum

    stamp = ROOT / "build/schematic-build.json"
    if not stamp.is_file():
        raise ValueError("Missing schematic guide build. Run make docs before packaging.")
    records = json.loads(stamp.read_text())
    for name, digest in records.items():
        path = ROOT / name
        if not path.is_file() or schematic_receipt_checksum(ROOT, name) != digest:
            raise ValueError(
                f"Schematic guide build is stale ({name}). Run make docs with KiCad 10."
            )


# Read one verified snapshot for the two deliveries. The internal reference is local to septic.
def delivery_guides():
    import sys

    sys.path.insert(0, str(ROOT.parent / "tools/guides"))
    from build_guides import MAINTAINER, reader_files, reference_current

    files, _ = reader_files()
    if not reference_current():
        raise ValueError(
            "Rebuild the internal reference with ../tools/guides/build_guides.py --scope maintainer."
        )
    files[MAINTAINER] = (ROOT / "build/guides" / MAINTAINER).read_bytes()
    return files


# Build a source archive or one installation target.
def build(output, target="source"):
    verify_schematic_guides()
    from core.target_selection import IMPLEMENTED_TARGETS

    if target != "source" and target not in IMPLEMENTED_TARGETS:
        raise ValueError("Target " + target + " is not implemented; no delivery package was built")
    output = Path(output).resolve()
    guides = delivery_guides() if target != "source" else {}
    if target == "advantech":
        return build_advantech(output, guides)
    with tarfile.open(output, "w:gz") as archive:
        for path in sorted(ROOT.rglob("*")):
            rel = path.relative_to(ROOT)
            if (
                not path.is_file()
                or "__pycache__" in rel.parts
                or ".git" in rel.parts
                or any(part in (".ruff_cache", ".venv", ".pytest_cache") for part in rel.parts)
                or rel.parts[0] in ("build", "dist", ".local", "bench-fixture")
                or path == output
                or path.suffix.lower() in (".lock", ".pyc", ".tmp", ".bak", ".old", ".log")
                or path.name.endswith("~")
                or "-monitor-backup_" in path.name
                or path.name.startswith("monitor-saved-state")
                or rel.parts[:3] == ("docs", "engineering", "test-results")
                and path.suffix.lower() in (".png", ".html")
            ):
                continue
            if target != "source":
                if (
                    rel.parts[0] == "targets"
                    and len(rel.parts) > 1
                    and rel.parts[1] not in (target, "__init__.py")
                ):
                    continue
                if rel.parts[0] in ("tests", "tools") or rel.name in ("run_tests.py", "AGENTS.md"):
                    continue
            if path.suffix.lower() in (".jpeg", ".jpg") and target != "source":
                continue
            source_files = target == "source" and (
                path.suffix.lower()
                in (
                    ".kicad_sch",
                    ".kicad_pro",
                    ".kicad_sym",
                    ".cgi",
                    ".svg",
                    ".iss",
                    ".ini",
                    ".pyi",
                )
                or path.name == "sym-lib-table"
                or rel.parts[:3]
                in (("targets", "advantech", "etc"), ("targets", "advantech", "zoneinfo"))
                or (rel.parts[:3] == ("docs", "sources", "notebook") and path.suffix == ".txt")
            )
            # Keep the upload linked from PARTS.md without collecting other CSVs.
            if (
                not source_files
                and rel != Path("DigiKey-monitor-power.csv")
                and path.suffix.lower()
                not in (
                    ".jpeg",
                    ".jpg",
                    ".py",
                    ".html",
                    ".js",
                    ".json",
                    ".md",
                    ".url",
                    ".cmd",
                    ".ps1",
                    ".pdf",
                    ".png",
                    ".toml",
                    ".css",
                )
                and path.name
                not in (
                    ".gitignore",
                    "requirements-dev.txt",
                    "requirements-docs.txt",
                    "start_simulator",
                    "stop_simulator",
                    "Makefile",
                )
            ):
                continue
            if (
                path.suffix == ".png"
                and target != "source"
                and not (
                    target == "simulator" and str(rel) == "docs/images/septic-system-overview.png"
                )
            ):
                continue
            if str(rel) in (
                "targets/simulator/inputs.json",
                "targets/simulator/mountainside-inputs.json",
            ):
                continue
            data = path.read_bytes()
            if target == "simulator" and str(rel) == "core/build_target.py":
                from tools.build_metadata import target_metadata

                data = target_metadata(target).encode()
            if str(rel) in (
                "targets/simulator/config.json",
                "targets/simulator/mountainside-config.json",
            ):
                config = json.loads(data)
                config["subscriptions_file"] = "~/.local/share/septic-monitor/subscriptions.txt"
                config["counter_snapshot_directory"] = "~/.local/share/septic-monitor/counters"
                config["volatile_directory"] = "/dev/shm/septic-monitor-simulator"
                config["recipients"] = ["TEST_RECIPIENT"]
                config["system_name"] = "Septic System Monitor"
                if rel.name == "mountainside-config.json":
                    config.update(
                        subscriptions_file="~/.local/share/septic-monitor/mountainside/subscriptions.txt",
                        counter_snapshot_directory="~/.local/share/septic-monitor/mountainside/counters",
                        volatile_directory="/dev/shm/septic-monitor-mountainside-simulator",
                        recipients=[],
                        system_name="Sand Filter Monitor",
                    )
                data = (json.dumps(config, indent=2) + "\n").encode()
            info = tarfile.TarInfo("septic-monitor/" + str(rel))
            info.size = len(data)
            info.mode = path.stat().st_mode & 0o777
            archive.addfile(info, io.BytesIO(data))
        from targets.simulator.simulate import default_record

        for name, profile in (
            ("inputs.json", "lakeside"),
            ("mountainside-inputs.json", "sand_filter"),
        ):
            data = (json.dumps(default_record(profile), indent=2) + "\n").encode()
            info = tarfile.TarInfo("septic-monitor/targets/simulator/" + name)
            info.size = len(data)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(data))
        if target == "simulator":
            for name, data in sorted(guides.items()):
                info = tarfile.TarInfo("septic-monitor/docs/guides/" + name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    return output


# Match the traditional v3 SDK tar ownership and fixed 2001-01-01 UTC build time.
def router_member(name, mode=0o644):
    info = tarfile.TarInfo(name)
    info.uname = info.gname = "root"
    info.mtime = 978307200
    info.mode = mode
    return info


# Build a native Router App with common code, one adapter and selected unit tests.
def build_advantech(output, guides):
    # Release inputs only; the electrical/simulator R1 model is not a native dependency.
    paths = [p for p in (ROOT / "core").glob("*.py") if p.name != "lakeside_r1.py"]
    paths.extend((ROOT / "core/web").glob("*.html"))
    paths.append(ROOT / "core/defaults.json")
    native = ROOT / "targets/advantech"
    paths.extend(native.glob("*.py"))
    paths.extend(
        native / "zoneinfo" / name
        for name in ("America/Los_Angeles", "UTC", "LICENSE", "LICENSE_APACHE")
    )
    paths.extend(native / name for name in ("config.json", "README.md", "www/index.cgi"))
    paths.extend(
        native / "etc" / name
        for name in ("check", "init", "install", "name", "run", "summary", "tests", "uninstall")
    )
    paths.extend(
        [
            ROOT / "targets/__init__.py",
            ROOT / "tests/__init__.py",
            ROOT / "tests/test_router_units.py",
        ]
    )
    # Keep the field notebook and its large schematic exhibits in the source archive.
    installed_guides = (
        "guest-handout",
        "hoa-system-operating-manual",
        "monitor_guide",
        "monitor_service_guide",
        "software-maintainer-reference",
    )
    with (
        open(output, "wb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w", format=tarfile.GNU_FORMAT) as archive,
    ):
        from core.software_version import version_for, PROTOCOL_VERSION

        native_version = version_for("advantech")
        directories = set()

        # Include the root and all parent directories independently of the installer's umask.
        def add_file(destination, data, mode=0o644):
            name = Path("septic_monitor") / destination
            for parent in reversed(name.parents):
                if parent == Path(".") or parent in directories:
                    continue
                info = router_member(str(parent), 0o755)
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
                directories.add(parent)
            info = router_member(str(name), mode)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))

        add_file("etc/version", (native_version + "\n").encode())
        for name in installed_guides:
            filename = name + ".pdf"
            add_file("docs/guides/" + filename, guides[filename])
        for path in sorted(set(paths)):
            rel = path.relative_to(ROOT)
            # Native Router App entry points live at the package root.
            if str(rel).startswith("targets/advantech/etc/"):
                destination = Path("etc") / path.name
            elif str(rel).startswith("targets/advantech/www/"):
                destination = Path("www") / path.name
            else:
                destination = rel
            if str(rel) == "core/build_target.py":
                from tools.build_metadata import target_metadata

                data = target_metadata("advantech").encode()
            elif str(rel) == "core/software_version.py":
                # Freeze the installed target's metadata; no simulator version logic is shipped.
                data = (
                    "# Build-selected protocol.target revision.\nPROTOCOL_VERSION = "
                    + repr(PROTOCOL_VERSION)
                    + "\nVERSION = "
                    + repr(native_version)
                    + "\n"
                ).encode()
            else:
                data = path.read_bytes()
            executable = destination.parent in (Path("etc"), Path("www")) and path.name not in (
                "name",
                "summary",
            )
            add_file(destination, data, 0o755 if executable else 0o644)
    return output


# Run this module’s command-line entry point.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("source", "simulator", "advantech"), default="source")
    parser.add_argument("output", help="Destination .tar.gz file")
    args = parser.parse_args()
    # Source imports used to create clean defaults must work from any directory.
    import sys

    sys.path.insert(0, str(ROOT))
    try:
        artifact = build(args.output, args.target)
        print(artifact)
        if args.target != "source":
            from tools.code_sharing import measure

            print(json.dumps(measure(artifact), indent=2))
    except ValueError as exc:
        parser.exit(2, str(exc) + "\n")


if __name__ == "__main__":
    main()
