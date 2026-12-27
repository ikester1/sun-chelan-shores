"""Report line/branch coverage for Python files actually shipped to physical hardware."""

import argparse
import json
import os
from pathlib import Path
import tarfile
import sys
import coverage

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("SEPTIC_SOURCE_ROOT", str(ROOT))
sys.path.insert(0, str(ROOT))
from tools.build_metadata import target_metadata


# Use the artifact as the inclusion list; do not count simulator, tests or development tooling.
def report(archive_path, config, output):
    with tarfile.open(archive_path) as archive:
        files = []
        for member in archive.getmembers():
            relative = Path(*Path(member.name).parts[1:])
            if not member.isfile() or relative.suffix != ".py":
                continue
            if not str(relative).startswith(("core/", "targets/")):
                continue
            if str(relative) == "core/software_version.py":
                continue  # Generated native constant is verified by package tests.
            expected = (ROOT / relative).read_bytes()
            if str(relative) == "core/build_target.py":
                expected = target_metadata("advantech").encode()
            if archive.extractfile(member).read() != expected:
                raise ValueError("Package source differs: " + str(relative))
            files.append(str(ROOT / relative))
    measured = coverage.Coverage(config_file=str(config))
    measured.load()
    output.mkdir(parents=True, exist_ok=True)
    json_path = output / "native-coverage.json"
    measured.json_report(morfs=files, outfile=str(json_path))
    measured.html_report(morfs=files, directory=str(output / "html"))
    results = json.loads(json_path.read_text())
    groups = {}
    for group, prefix in [("Shared core", "core/"), ("Native adapter", "targets/")]:
        selected = [
            value["summary"]
            for path, value in results["files"].items()
            if str(Path(path).resolve().relative_to(ROOT)).startswith(prefix)
        ]
        total = {
            key: sum(item.get(key, 0) for item in selected)
            for key in ("num_statements", "covered_lines", "num_branches", "covered_branches")
        }
        total["line_percent"] = (
            round(100 * total["covered_lines"] / total["num_statements"], 1)
            if total["num_statements"]
            else 100
        )
        total["branch_percent"] = (
            round(100 * total["covered_branches"] / total["num_branches"], 1)
            if total["num_branches"]
            else 100
        )
        groups[group] = total
    summary = {
        "groups": groups,
        "totals": results["totals"],
        "scope": "Python shipped in the native archive. Generated one-line version metadata is checked separately. HTML/JS/CSS, shell scripts and hardware are not Python coverage.",
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


# Read explicit developer artifact/configuration paths; never instrument the installed product.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "build/coverage")
    args = parser.parse_args()
    report(args.archive, args.config, args.output)


if __name__ == "__main__":
    main()
