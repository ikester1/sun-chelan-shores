"""Bind reviewed controller analysis to its complete offline build inputs."""

import json
from pathlib import Path

from tools import build_service_set, check_kicad, guide_fingerprints

ROOT = check_kicad.ROOT
REPORT_DIRECTORY = ROOT / "docs/engineering/service-drawings"
REPORTS = (
    REPORT_DIRECTORY / "lakeside-relay-analysis.json",
    REPORT_DIRECTORY / "sandfilter-analysis.json",
)


def source_inputs():
    manifest = json.loads(check_kicad.MANIFEST.read_text(encoding="utf-8"))
    native_projects = {ROOT / manifest["custom_library"]}
    for row in manifest["drawings"]:
        path = ROOT / row["path"]
        if path.stem.endswith("-controller"):
            native_projects.update((path.with_suffix(".kicad_pro"), path.parent / "sym-lib-table"))
    return sorted(
        {
            *native_projects,
            check_kicad.MANIFEST,
            Path(check_kicad.__file__),
            ROOT / build_service_set.LAKESIDE,
            ROOT / build_service_set.SANDFILTER,
            build_service_set.ELECTRICAL,
            Path(build_service_set.__file__),
            *(ROOT / "tools/electrical").glob("*.py"),
            *(ROOT / "core").rglob("*.py"),
            ROOT / "core/defaults.json",
            *(ROOT / "targets/simulator").rglob("*.py"),
            ROOT / "targets/simulator/config.json",
            ROOT / "targets/simulator/mountainside-config.json",
        }
    )


def fingerprints():
    return {
        path.relative_to(ROOT).as_posix(): guide_fingerprints.source_checksum(path)
        for path in source_inputs()
    }


def checked_reports():
    expected = fingerprints()
    for path in REPORTS:
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("source_fingerprints") != expected:
            raise ValueError(
                f"{path.name} is stale. Regenerate the controller analyses and review the changes."
            )
    return REPORTS
