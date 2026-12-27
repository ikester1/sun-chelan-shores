#!/usr/bin/env python3
"""Rebuild isolated guide previews after saved source changes."""

import argparse
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
GUIDES = {
    "hoa-system-operating-manual.pdf",
    "guest-handout.pdf",
    "plumber_hydraulic_guide.pdf",
    "electrical_controller_reference_guide.pdf",
    "monitor_guide.pdf",
    "monitor_service_guide.pdf",
    "software-maintainer-reference.pdf",
}


# Cover guide sources, native resources and executable SMS example inputs for automatic previews.
def fingerprint():
    sys.path.insert(0, str(ROOT))
    from tools import build_float_records, build_service_set, check_kicad, guide_fingerprints

    result = build_service_set.inputs()
    manifest = json.loads(check_kicad.MANIFEST.read_text(encoding="utf-8"))
    paths = {ROOT / manifest["custom_library"]}
    for row in manifest["drawings"]:
        source = ROOT / row["path"]
        paths.update((source, source.with_suffix(".kicad_pro"), source.parent / "sym-lib-table"))
    paths.update(build_float_records.inputs())
    paths.update(
        {
            ROOT / "tools/build_homeowner_guide.py",
            ROOT / "docs/guides/pdf-style.ini",
            ROOT / "docs/sources/notebook/build_notebook.py",
            Path(__file__).resolve(),
        }
    )
    result["../tools/guides/build_guides.py"] = guide_fingerprints.source_checksum(
        ROOT.parent / "tools/guides/build_guides.py"
    )
    paths.update(
        p
        for p in (ROOT / "docs/sources").rglob("*")
        if p.is_file() and p.suffix in {".md", ".txt", ".pdf"}
    )
    paths.update((ROOT / "docs/images").rglob("*.png"))
    paths.update((ROOT / "docs/images/symbols").glob("*.svg"))
    paths.update((ROOT / "core").rglob("*.py"))
    result.update(
        {
            p.relative_to(ROOT).as_posix(): guide_fingerprints.source_checksum(p)
            for p in sorted(paths)
        }
    )
    return result


# Check the watcher's preview files against the last successful run.
def current():
    try:
        from tools import build_service_set

        receipt = json.loads((ROOT / "build/docs-watch.json").read_text(encoding="utf-8"))
        if receipt["inputs"] != fingerprint() or set(receipt["outputs"]) != GUIDES:
            return False
        for name, digest in receipt["outputs"].items():
            if build_service_set.sha(ROOT / "build/preview/guides" / name) != digest:
                return False
        build_service_set.check(ROOT / "build/preview/service-drawings")
        return bool(receipt["outputs"])
    except (OSError, ValueError, KeyError):
        return False


# Hold a kernel-managed lock and run one sequential build only after edits settle.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument(
        "--once", action="store_true", help="Prepare stale previews once, then exit"
    )
    parser.add_argument("--interval", type=float, default=1.5)
    args = parser.parse_args()
    if args.interval < 0.5:
        parser.error("Use a polling interval of at least 0.5 seconds")
    (ROOT / "build").mkdir(exist_ok=True)
    with (ROOT / "build/docs-watch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A documentation watcher is already running") from None
        previous = None
        while True:
            try:
                snapshot = fingerprint()
            except (OSError, ValueError, KeyError) as exc:
                print("Source unavailable: " + str(exc), flush=True)
                if args.once:
                    return 1
                time.sleep(args.interval)
                continue
            if previous is None and current():
                previous = snapshot
            if snapshot != previous:
                if not args.once:
                    time.sleep(args.interval)
                    try:
                        if snapshot != fingerprint():
                            continue
                    except (OSError, ValueError, KeyError):
                        continue
                command = [
                    "make",
                    "preview-docs",
                    "DOC_PYTHON=" + sys.executable,
                    "KICAD_CLI=" + args.kicad_cli,
                ]
                result = subprocess.run(command, cwd=ROOT)
                if result.returncode == 0:
                    from tools import build_service_set

                    if snapshot != fingerprint():
                        print(
                            "Sources changed during the build; preparing the next saved revision.",
                            flush=True,
                        )
                        if args.once:
                            return 1
                        continue
                    if not all((ROOT / "build/preview/guides" / n).is_file() for n in GUIDES):
                        print("Guide previews are incomplete; no receipt saved.", flush=True)
                        return 1
                    outputs = {
                        n: build_service_set.sha(ROOT / "build/preview/guides" / n)
                        for n in sorted(GUIDES)
                    }
                    (ROOT / "build/docs-watch.json").write_text(
                        json.dumps({"inputs": snapshot, "outputs": outputs}, indent=2) + "\n",
                        encoding="utf-8",
                    )
                previous = snapshot
                print(
                    "Previews prepared for review."
                    if result.returncode == 0
                    else "Build failed; previews are not verified. Save corrections to retry.",
                    flush=True,
                )
                if args.once:
                    return result.returncode
            if args.once:
                return 0
            time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
