#!/usr/bin/env python3
"""Build the reader guides and printable notebook together, preview drafts or check them."""

import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[2]
SEPTIC = ROOT / "septic"
sys.path.insert(0, str(SEPTIC))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tools.guide_fingerprints import file_checksum as checksum, source_checksum

BUILD = SEPTIC / "build"
READERS = ROOT / "guides"
PREVIEW = BUILD / "preview/guides"
MAINTAINER = "software-maintainer-reference.pdf"
MANIFEST = Path(__file__).resolve().with_name("manifest.json")
SHARED_SOURCE = "docs/field-guides/site-orientation-and-field-guide.odt"
SHARED_PDF = "site-orientation-and-field-guide.pdf"
SHARED_INPUTS = {
    SHARED_PDF: (
        SHARED_SOURCE,
        "docs/field-guides/well-pump-interlock.md",
        "freshwater/equipment.ini",
        "tools/guides/freshwater_equipment.py",
        "tools/guides/build_guides.py",
        "septic/tools/guide_fingerprints.py",
        "septic/docs/images/septic-system-overview.png",
        "septic/docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch",
        "septic/docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch",
    ),
}
SOURCES = "docs/sources/"
NOTEBOOK = SOURCES + "notebook/"
ENGINEERING = "docs/engineering/"
RENDERER = (
    "tools/guide_fingerprints.py",
    "tools/build_homeowner_guide.py",
    "docs/guides/pdf-style.ini",
    "requirements-docs.txt",
    "tools/check_guide_contracts.py",
    "tools/check_message_ownership.py",
    "docs/documentation-impact.json",
    "docs/images/symbols/updates.svg",
)
NOTEBOOK_RENDERER = (NOTEBOOK + "build_notebook.py",)
MONITOR_POLICY = (
    "docs/requirements/requirements.md",
    "docs/decisions/decisions.md",
    "docs/architecture.md",
    "docs/deployment.md",
    "docs/engineering/hardware-bring-up.md",
    "PARTS.md",
)
MONITOR_GUIDES = {"monitor_guide.pdf", "monitor_service_guide.pdf"}
OVERVIEW = "docs/images/septic-system-overview.png"
INPUTS = {
    "hoa-system-operating-manual.pdf": (
        SOURCES + "hoa-system-operating-manual.md",
        OVERVIEW,
        "tools/homeowner_figures.py",
        "docs/images/houses-from-lake.png",
        "docs/images/houses-from-above.png",
        ENGINEERING + "references/lakeside-panel/lakeside-installed-enclosures.jpg",
        ENGINEERING + "references/lakeside-panel/lakeside-separate-meter-and-alarm-enclosure.jpeg",
        *(
            path.relative_to(SEPTIC).as_posix()
            for path in sorted((SEPTIC / "docs/images/homeowner").glob("*"))
            if path.suffix in {".svg", ".jpg"}
        ),
    ),
    "guest-handout.pdf": (SOURCES + "guest-handout.md",),
    "plumber_hydraulic_guide.pdf": (
        NOTEBOOK + "plumber.txt",
        NOTEBOOK + "plumber-appendices.pdf",
        OVERVIEW,
        *NOTEBOOK_RENDERER,
    ),
    "electrical_controller_reference_guide.pdf": (
        NOTEBOOK + "electrical.txt",
        NOTEBOOK + "electrical-appendices.pdf",
        OVERVIEW,
        *NOTEBOOK_RENDERER,
        ENGINEERING + "lakeside-schematic/lakeside-controller.kicad_sch",
        ENGINEERING + "sandfilter-schematic/sandfilter-controller.kicad_sch",
    ),
    "monitor_guide.pdf": (
        NOTEBOOK + "monitor.txt",
        "tools/homeowner_figures.py",
        "docs/images/houses-from-lake.png",
        "docs/images/homeowner/floats.svg",
        "docs/images/homeowner/uphill-outside.jpg",
        "docs/images/homeowner/uphill-inside.jpg",
        "docs/images/homeowner/sand-filter-bed.jpg",
        "docs/images/dax-preferred-mounting.png",
        "docs/images/monitor/signal-path.svg",
        "docs/images/monitor/wifi.png",
        "docs/images/monitor/health.png",
        "docs/images/monitor/input-lights.svg",
        "docs/images/monitor/cellular.png",
        "docs/images/monitor/preview.png",
        ENGINEERING + "references/lakeside-panel/lakeside-installed-enclosures.jpg",
        ENGINEERING + "monitor-schematic/common-monitor.kicad_sch",
        *NOTEBOOK_RENDERER,
        *MONITOR_POLICY,
        "core/web/visitor.html",
        "core/web/administration.html",
        "tools/guide_examples.py",
    ),
    "monitor_service_guide.pdf": (
        NOTEBOOK + "monitor_service.txt",
        "docs/images/monitor/input-lights.svg",
        "docs/images/monitor/health.png",
        "docs/images/monitor/cellular.png",
        *NOTEBOOK_RENDERER,
        *MONITOR_POLICY,
        "core/web/visitor.html",
        "core/web/administration.html",
        "docs/images/icr-3241w-service-port.svg",
        "targets/advantech/README.md",
        "targets/advantech/config.json",
        "targets/advantech/etc/check",
        "targets/advantech/etc/run",
        "docs/engineering/local-service-access.md",
        "docs/engineering/configuration-backup.md",
        ENGINEERING + "monitor-schematic/common-monitor.kicad_sch",
        "tools/check_kicad.py",
    ),
}


def cad_inputs():
    # Fingerprint the declared native resources, not local autosaves or private library tables.
    manifest = json.loads((SEPTIC / "docs/engineering/kicad-portability.json").read_text())
    names = {"docs/engineering/kicad-portability.json", manifest["custom_library"]}
    for row in manifest["drawings"]:
        path = Path(row["path"])
        names.update(
            [
                path.as_posix(),
                path.with_suffix(".kicad_pro").as_posix(),
                (path.parent / "sym-lib-table").as_posix(),
            ]
        )
    return sorted(names)


def fingerprints():
    # Monitor examples execute shared code. Fingerprint that tree so changes
    # to transitive dependencies also prompt review.
    from tools import build_service_set
    from tools.electrical import evidence

    electrical_analysis = tuple(
        p.relative_to(SEPTIC).as_posix() for p in (*evidence.source_inputs(), *evidence.REPORTS)
    )
    service = tuple(build_service_set.inputs())
    from tools import build_float_records

    service += tuple(p.relative_to(SEPTIC).as_posix() for p in build_float_records.inputs())
    core = sorted(p.relative_to(SEPTIC).as_posix() for p in (SEPTIC / "core").rglob("*.py"))
    return {
        name: {
            path: source_checksum(SEPTIC / path)
            for path in (
                *RENDERER,
                *inputs,
                *(
                    service
                    if name
                    in {
                        "plumber_hydraulic_guide.pdf",
                        "electrical_controller_reference_guide.pdf",
                        "monitor_service_guide.pdf",
                    }
                    else ()
                ),
                *(core if name in MONITOR_GUIDES else ()),
                *(
                    electrical_analysis
                    if name == "electrical_controller_reference_guide.pdf"
                    else ()
                ),
                *(
                    cad_inputs()
                    if name
                    in {"monitor_service_guide.pdf", "electrical_controller_reference_guide.pdf"}
                    else ()
                ),
            )
        }
        for name, inputs in INPUTS.items()
    }


def shared_fingerprints():
    # The Writer inputs are relative to the infrastructure checkout.
    return {
        name: {path: source_checksum(ROOT / path) for path in paths}
        for name, paths in SHARED_INPUTS.items()
    }


def writer_paths(writer, stage):
    """Return the staging folder and fresh profile URL as the Writer program reads them."""
    # From WSL, Windows LibreOffice reads the checkout through its Windows network path.
    if os.name != "nt" and writer.lower().endswith(".exe"):
        stage = PureWindowsPath(
            subprocess.check_output(["wslpath", "-w", str(stage)], text=True).strip()
        )
    return stage, (stage / "profile").as_uri()


def render_shared(writer, stage):
    """Fill a private copy of the Writer document and export it into this build."""
    from freshwater_equipment import EQUIPMENT, fill_equipment

    document = stage / Path(SHARED_SOURCE).name
    fill_equipment(ROOT / SHARED_SOURCE, document, ROOT / EQUIPMENT)
    writer_stage, profile = writer_paths(writer, stage)
    subprocess.run(
        [
            writer,
            f"-env:UserInstallation={profile}",
            "--headless",
            "--convert-to",
            "pdf:writer_pdf_Export",
            "--outdir",
            str(writer_stage),
            str(writer_stage / document.name),
        ],
        check=True,
    )


HOME = {"hoa-system-operating-manual.pdf", "guest-handout.pdf"}
TRADE = set(INPUTS) - HOME - MONITOR_GUIDES
HOUSEHOLD = "household.pdf"
COMPLETE = "sun-chelan-notebook.pdf"
NOTEBOOK_GUIDES = HOME | TRADE | {SHARED_PDF}
NOTEBOOK_INPUTS = (
    "notebook/inserts.md",
    "docs/introduction/freshwater.svg",
    "freshwater/well-section.svg",
    "septic/" + OVERVIEW,
    "tools/guides/build_notebook_proof.py",
    "septic/tools/build_homeowner_guide.py",
    "septic/docs/guides/pdf-style.ini",
    "septic/requirements-docs.txt",
)
SCOPES = {
    "septic": set(INPUTS) | {MAINTAINER},
    "shared": {SHARED_PDF},
    "system": HOME | TRADE,
    "service": TRADE | MONITOR_GUIDES,
    "monitor": MONITOR_GUIDES,
    "hoa": {"hoa-system-operating-manual.pdf"},
    "guest": {"guest-handout.pdf"},
    "maintainer": {MAINTAINER},
}


def includes_notebook(scope: str) -> bool:
    """A scoped update to any binder section also checks the other four contributors."""
    return scope == "changed" or bool(SCOPES[scope] & NOTEBOOK_GUIDES)


def sources(scope):
    """Require current inputs for every retained PDF used in this build."""
    if scope == "maintainer":
        return {}
    current = fingerprints()
    if includes_notebook(scope):
        current.update(shared_fingerprints())
    if scope in ("shared", "system"):
        current = {k: v for k, v in current.items() if k in NOTEBOOK_GUIDES}
    return current


def read_manifest():
    """Allow a first build to initialize a missing manifest."""
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"guides": {}}


def verify(record, current, *, complete=False, allow_stale=False, rebuilding=()):
    """Check the exact bytes going into packages, even in an explicit Windows review build."""
    errors, stale, files = [], [], {}
    rows = record["guides"]
    for name, inputs in current.items():
        if name in rebuilding:
            continue
        row = rows.get(name, {})
        if row.get("inputs") != inputs:
            stale.append(name)
            if not allow_stale:
                errors.append(f"{name}: build inputs changed")
        path = READERS / name
        if path.is_file():
            files[name] = path.read_bytes()
        if name not in files or hashlib.sha256(files[name]).hexdigest() != row.get("sha256"):
            errors.append(f"{name}: PDF missing or checksum differs")
    if complete:
        extras = (set(rows) | {p.name for p in READERS.glob("*.pdf")}) - set(current)
        errors.extend(f"{name}: unexpected guide" for name in sorted(extras))
    if errors:
        raise ValueError("\n".join(errors))
    return files, stale


def reader_files(*, allow_stale=False):
    """Provide the same seven checked editions to the archive and Windows builders."""
    return verify(read_manifest(), sources("changed"), complete=True, allow_stale=allow_stale)


def selected(scope, record, current):
    """Select changed readers without requiring KiCad or Writer for an unrelated edit."""
    if scope != "changed":
        return SCOPES[scope]
    names = set()
    for name, inputs in current.items():
        row = record["guides"].get(name, {})
        path = READERS / name
        if row.get("inputs") != inputs or not path.is_file() or checksum(path) != row.get("sha256"):
            names.add(name)
    if not reference_current():
        names.add(MAINTAINER)
    return names


def reference_current():
    """The internal reference stays in the local build, outside the reader index."""
    reference = BUILD / "guides" / MAINTAINER
    if not reference.is_file():
        return False
    built = reference.stat().st_mtime_ns
    inputs = (*RENDERER, SOURCES + Path(MAINTAINER).stem + ".md")
    return all((SEPTIC / source).stat().st_mtime_ns <= built for source in inputs)


def render(names, stage, args):
    """Use one fresh staging folder and keep preview evidence separate from delivery inputs."""
    env = dict(os.environ, CHELAN_GUIDE_PREVIEW="1" if args.preview else "0")
    if SHARED_PDF in names:
        render_shared(args.writer_cli, stage)
    markdown = names & (HOME | {MAINTAINER})
    if markdown:
        subprocess.run(
            [
                sys.executable,
                "tools/build_homeowner_guide.py",
                "--output",
                str(stage),
                *(Path(name).stem for name in sorted(markdown)),
            ],
            cwd=SEPTIC,
            env=env,
            check=True,
        )
    if not names & (TRADE | MONITOR_GUIDES):
        return
    command = [sys.executable, NOTEBOOK + "build_notebook.py", "--output", str(stage)]
    receipt = (PREVIEW.parent if args.preview else BUILD) / "schematic-build.json"
    if not names & TRADE and receipt.exists():
        command.append("--monitor-only")
    else:
        command.extend(["--kicad-cli", args.kicad_cli])
        if args.scope == "system":
            command.append("--system-only")
    subprocess.run(command, cwd=SEPTIC, env=env, check=True)


@contextmanager
def replace_files(updates, stage):
    """Replace complete files, manifest last. Roll back failed writes or verification."""
    backups = {}
    try:
        for source, target in updates:
            target.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            if target.exists():
                backup = stage / (target.name + ".previous")
                shutil.copy2(target, backup)
                shutil.copymode(target, source)
            source.replace(target)
            backups[target] = backup
        yield
    except BaseException:
        for target, backup in reversed(backups.items()):
            if backup is None:
                target.unlink()
            else:
                backup.replace(target)
        raise


def notebook_inputs(record: dict) -> dict[str, str]:
    """Use the exact guide editions, including the prospective hashes of staged changes."""
    inputs = {path: source_checksum(ROOT / path) for path in NOTEBOOK_INPUTS}
    for name in NOTEBOOK_GUIDES:
        inputs["guides/" + name] = record["guides"][name]["sha256"]
    return inputs


def notebook_errors(record: dict, inputs: dict[str, str]) -> list[str]:
    """Check both print files without importing a PDF renderer or requiring local fonts."""
    row = record.get("notebook", {})
    errors = []
    if row.get("inputs") != inputs:
        errors.append(f"{COMPLETE}: build inputs changed")
    for name in (HOUSEHOLD, COMPLETE):
        path = ROOT / "notebook" / name
        if not path.is_file() or checksum(path) != row.get("outputs", {}).get(name):
            errors.append(f"{name}: PDF missing or checksum differs")
    return errors


def check_publications(scope: str) -> None:
    """Use the same checks for a read-only audit and before accepting a file replacement."""
    record = read_manifest()
    verify(record, sources(scope), complete=scope == "changed")
    if includes_notebook(scope):
        errors = notebook_errors(record, notebook_inputs(record))
        if errors:
            raise ValueError("\n".join(errors))


def stage_readers(
    args: argparse.Namespace, names: set[str], stage: Path, record: dict, current: dict
) -> list[tuple[Path, Path]]:
    """Collect only the requested PDFs, even if a renderer also made other files."""
    updates = []
    for name in sorted(names):
        path = stage / name
        if not path.is_file() or not path.read_bytes().startswith(b"%PDF-"):
            raise ValueError(f"{name}: renderer did not produce a PDF")
        directory = BUILD / "guides" if name == MAINTAINER else READERS
        if args.preview:
            directory = PREVIEW
        updates.append((path, directory / name))
        # Preview hashes stay in memory so a first build needs no existing manifest.
        if name != MAINTAINER:
            record["guides"][name] = {"sha256": checksum(path), "inputs": current[name]}
    return updates


def stage_notebook(
    stage: Path, record: dict, names: set[str], preview: bool
) -> list[tuple[Path, Path]]:
    """Assemble from the new and retained sections before replacing any reader file."""
    inputs = notebook_inputs(record)
    if not preview and not notebook_errors(record, inputs):
        return []

    from build_notebook_proof import assemble

    readers = {}
    for name in NOTEBOOK_GUIDES:
        source = stage if name in names else READERS
        readers[name] = (source / name).read_bytes()
        if hashlib.sha256(readers[name]).hexdigest() != inputs["guides/" + name]:
            raise ValueError(f"{name}: PDF changed during notebook assembly")
    assemble(readers, stage / HOUSEHOLD, stage / COMPLETE)
    outputs = {name: checksum(stage / name) for name in (HOUSEHOLD, COMPLETE)}
    directory = PREVIEW.parent / "notebook" if preview else ROOT / "notebook"
    if not preview:
        record["notebook"] = {"inputs": inputs, "outputs": outputs}
    return [(stage / name, directory / name) for name in outputs]


def stage_manifest(
    args: argparse.Namespace, names: set[str], stage: Path, record: dict
) -> tuple[Path, Path]:
    """Write one manifest last so guides and notebook are accepted together."""
    if names & INPUTS.keys() or (stage / COMPLETE).is_file():
        versions = record.setdefault("tools", {})
        versions.update({n: importlib.metadata.version(n) for n in ("reportlab", "PyMuPDF")})
        versions["python"] = sys.version.split()[0]
        if names & TRADE:
            versions["kicad"] = subprocess.check_output(
                [args.kicad_cli, "version"], text=True
            ).strip()
    manifest = stage / "manifest.json"
    manifest.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest, MANIFEST


def build(args):
    """Stage the changed set and restore every previous edition if verification fails."""
    current = sources(args.scope)
    original = read_manifest()
    record = deepcopy(original)
    names = selected(args.scope, record, current)
    if not args.preview:
        verify(record, current, complete=args.scope == "changed", rebuilding=names)
    if names & (TRADE | MONITOR_GUIDES):
        from tools.generate_controller_timing import generate

        generate(check=True)
    BUILD.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=BUILD) as folder:
        stage = Path(folder)
        if names:
            render(names, stage, args)
        updates = stage_readers(args, names, stage, record, current)
        if args.scope == "changed" or (not args.preview and includes_notebook(args.scope)):
            updates.extend(stage_notebook(stage, record, names, args.preview))
        if sources(args.scope) != current or read_manifest() != original:
            raise ValueError("Guide inputs or manifest changed during the build. Run it again.")
        if not updates:
            print("All guide and notebook inputs and PDF checksums are current.")
            return
        if not args.preview and any(path.name != MAINTAINER for _, path in updates):
            updates.append(stage_manifest(args, names, stage, record))
        with replace_files(updates, stage):
            if not args.preview:
                check_publications(args.scope)
        for _, path in updates:
            print(f"Updated {path.relative_to(ROOT)}")


def main():
    """Run contract checks before creating files. A check never invokes a renderer."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check", action="store_true", help="Verify current reader PDFs without rebuilding"
    )
    mode.add_argument(
        "--preview", action="store_true", help="Render only into septic/build/preview/"
    )
    parser.add_argument(
        "--scope",
        choices=["changed", *SCOPES],
        default="changed",
        help="Default: update changed guides and notebook or check all publications",
    )
    parser.add_argument("--writer-cli", default=os.environ.get("SOFFICE", "soffice"))
    parser.add_argument("--kicad-cli", default=os.environ.get("KICAD_CLI", "kicad-cli"))
    args = parser.parse_args()
    from tools.check_guide_contracts import require

    require(system_only=args.scope in ("system", "hoa", "guest"))
    if args.check:
        check_publications(args.scope)
        if args.scope == "maintainer" and not reference_current():
            raise ValueError("The internal reference needs a rebuild.")
        print("Publication inputs and PDF checksums match.")
    else:
        build(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
