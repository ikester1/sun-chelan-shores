#!/usr/bin/env python3
"""Check outgoing changes. Only --windows-release prepares a distribution number."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
IDENTITY = ROOT / "targets/simulator/distribution.json"

if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from tools import check_links, push_checks


# Normalize selected text inputs without altering the hashes of PDFs or images.
def text_bytes(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


# Hash delivered source and bundled PDFs; unrelated publications do not participate.
def fingerprint(root=ROOT):
    entries = []
    for folder in ("core", "targets/simulator"):
        for path in (root / folder).rglob("*"):
            rel = path.relative_to(root)
            if not path.is_file() or "__pycache__" in rel.parts:
                continue
            if path.suffix not in (".py", ".html", ".js", ".css", ".json"):
                continue
            if path.name == "distribution.json":
                continue
            if path.suffix == ".json" and path.name not in (
                "defaults.json",
                "config.json",
                "mountainside-config.json",
                "dependencies.json",
                "introduction-history.json",
            ):
                continue
            if "windows" in rel.parts and path.name not in (
                "__init__.py",
                "storage.py",
                "runtime.py",
                "launch.py",
                "build.py",
                "dependencies.json",
            ):
                continue
            data = text_bytes(path)
            if rel.as_posix() == "core/software_version.py":
                import ast

                values = {}
                for node in ast.parse(data).body:
                    if (
                        isinstance(node, ast.Assign)
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id in ("PROTOCOL_VERSION", "TARGET_REVISIONS")
                    ):
                        values[node.targets[0].id] = ast.literal_eval(node.value)
                data = json.dumps(
                    [values["PROTOCOL_VERSION"], values["TARGET_REVISIONS"]["simulator"]]
                ).encode()
            entries.append((rel.as_posix(), hashlib.sha256(data).hexdigest()))
    for name in ("setup.iss", "build.ps1", "open-browser.ps1"):
        path = root / "targets/simulator/windows" / name
        if path.exists():
            entries.append((name, hashlib.sha256(text_bytes(path)).hexdigest()))
    reference = root / "docs/engineering/tank-reference.json"
    if reference.is_file():
        entries.append(
            (
                reference.relative_to(root).as_posix(),
                hashlib.sha256(text_bytes(reference)).hexdigest(),
            )
        )
    image = root / "docs/images/septic-system-overview.png"
    if image.exists():
        entries.append(
            (image.relative_to(root).as_posix(), hashlib.sha256(image.read_bytes()).hexdigest())
        )
    note = root / "docs/sources/simulator/homeowner-invitation.md"
    if note.exists():
        entries.append(
            (note.relative_to(root).as_posix(), hashlib.sha256(text_bytes(note)).hexdigest())
        )
    for name in (
        "hoa-system-operating-manual.pdf",
        "guest-handout.pdf",
        "site-orientation-and-field-guide.pdf",
        "plumber_hydraulic_guide.pdf",
        "electrical_controller_reference_guide.pdf",
        "monitor_guide.pdf",
        "monitor_service_guide.pdf",
    ):
        entries.append(
            (name, hashlib.sha256((root.parent / "guides" / name).read_bytes()).hexdigest())
        )
    return hashlib.sha256(json.dumps(sorted(entries)).encode()).hexdigest()


# Reuse a pending allocation on retry. Ordinary pushes retain the last prepared identity.
def prepare(base):
    result = subprocess.run(
        ["git", "show", base + ":septic/targets/simulator/distribution.json"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        subprocess.run(
            ["git", "rev-parse", "--verify", base], cwd=REPO, check=True, stdout=subprocess.DEVNULL
        )
        baseline = {"version": 0}  # The first distribution starts at 1.
    else:
        baseline = json.loads(result.stdout)
    current = json.loads(IDENTITY.read_text())
    digest = fingerprint()
    number = (
        baseline["version"]
        if baseline.get("fingerprint") == digest
        else max(current["version"], baseline["version"] + 1)
    )
    value = {"version": number, "fingerprint": digest}
    if current != value:
        IDENTITY.write_text(json.dumps(value, indent=2) + "\n")
    print("Simulator distribution", number)


# Include removals and both sides of renames, including staged new files.
def changed_since(base: str, *paths: str) -> bytes:
    diff = ["git", "diff", "--name-only", "-z", "--no-renames", "--end-of-options"]
    tracked = subprocess.check_output([*diff, base, "--", *paths], cwd=REPO)
    return tracked + push_checks.git(
        "ls-files", "--others", "--exclude-standard", "-z", "--", *paths
    )


# Run the native exporter only when a drawing, library, baseline or verifier changes.
def verify_drawings(base: str) -> None:
    manifest = "septic/docs/engineering/kicad-portability.json"
    changes = changed_since(
        base,
        manifest,
        "septic/docs/engineering/*.kicad_sch",
        "septic/docs/engineering/*.kicad_pro",
        "septic/docs/engineering/*.kicad_sym",
        "septic/docs/engineering/*sym-lib-table",
        "septic/docs/engineering/libraries",
        "septic/tools/check_kicad.py",
        "septic/tools/__init__.py",
        "septic/tools/electrical/__init__.py",
        "septic/tools/electrical/connectivity.py",
        "septic/tools/electrical/verify.py",
    )
    if not changes:
        return
    if manifest.encode() in changes.split(b"\0"):
        prior = subprocess.check_output(["git", "show", f"{base}:{manifest}"], cwd=REPO)
        approved = json.loads((REPO / manifest).read_bytes())["kicad_version"]
        if json.loads(prior)["kicad_version"] != approved:
            print(
                f"Approved KiCad version changed to {approved}. Check the installer pin and "
                "request the manual GitHub KiCad portability check on this revision after push.",
                flush=True,
            )
    subprocess.run([sys.executable, "-m", "tools.electrical.verify"], cwd=ROOT, check=True)


# Check the router's minimum runtime before spending time on the full workstation suite.
def verify_router(base: str) -> None:
    if not changed_since(
        base,
        "septic/core",
        "septic/targets/__init__.py",
        "septic/targets/advantech",
        "septic/tests/__init__.py",
        "septic/tests/test_router_units.py",
        "septic/tools/build_metadata.py",
        "septic/tools/check_router.py",
        "septic/tools/package.py",
        ":!*.md",
    ):
        return
    python = os.environ.get("PYTHON39", "python3.9")
    try:
        subprocess.run([python, "-ESB", "-m", "tools.check_router"], cwd=ROOT, check=True)
    except FileNotFoundError as error:
        raise SystemExit(
            f"Cannot find {python}. Install Python 3.9 or set PYTHON39 to its executable."
        ) from error


def verify_push(base: str, *, full: bool = False, fresh: bool = False) -> None:
    """Keep hardware, Python 3.9, links and publication checks independent of cached tests."""
    verify_drawings(base)
    verify_router(base)
    paths = set(os.fsdecode(changed_since(base)).split("\0")) - {""}
    check_links.check_repository(REPO)
    subprocess.run(["make", "guide-check", f"PYTHON={sys.executable}"], cwd=ROOT, check=True)
    checks = push_checks.checks_for(paths)
    if "maintainer" in checks:
        # This internal PDF lives only in build/. A local deletion must invalidate a prior pass.
        subprocess.run(
            [sys.executable, "../tools/guides/build_guides.py", "--check", "--scope", "maintainer"],
            cwd=ROOT,
            check=True,
        )
    if full:
        checks.update({"suite", "guides"})
    push_checks.run_checks(checks, base, fresh=fresh or full)


def main() -> None:
    """Validate the outgoing change before any explicit release allocation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--fresh", action="store_true", help="Ignore previous successful checks")
    parser.add_argument(
        "--full", action="store_true", help="Run the bounded suite and print checks afresh"
    )
    parser.add_argument(
        "--windows-release",
        action="store_true",
        help="Run full checks and prepare a Windows release number",
    )
    args = parser.parse_args()
    start = monotonic()
    verify_push(args.base, full=args.full or args.windows_release, fresh=args.fresh)
    if args.windows_release:
        prepare(args.base)
    print(f"Local verification passed in {monotonic() - start:.1f}s")


if __name__ == "__main__":
    main()
