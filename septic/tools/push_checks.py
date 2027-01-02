"""Choose checks for the complete outgoing diff, including renames and local additions."""

import argparse
from fnmatch import fnmatchcase
from importlib import metadata
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
GUIDES = (
    "guides/*.pdf",
    "notebook/*.pdf",
    "notebook/inserts.md",
    "tools/guides/*",
    "docs/field-guides/*",
    "docs/introduction/freshwater.svg",
    "freshwater/equipment.ini",
    "freshwater/well-section.svg",
    "septic/docs/sources/*",
    "septic/docs/guides/*",
    "septic/docs/images/*",
    "septic/docs/documentation-impact.json",
    "septic/requirements-docs.txt",
    "septic/tools/*guide*.py",
    "septic/tools/homeowner_figures.py",
    "septic/tools/watch_docs.py",
    "septic/tools/check_*ownership.py",
    "septic/docs/labels/*.py",
)
ELECTRICAL = (
    "septic/docs/engineering/*.kicad_*",
    "septic/docs/engineering/*sym-lib-table",
    "septic/docs/engineering/kicad-portability.json",
    "septic/docs/engineering/libraries/*",
    "septic/docs/engineering/service-drawings/*",
    "septic/docs/sources/field-troubleshooting/*",
    "septic/tools/electrical/*",
    "septic/tools/check_kicad.py",
    "septic/tools/build_service_set.py",
    "septic/tools/build_float_records.py",
    "septic/tools/field_troubleshooting*.py",
    "septic/tools/generate_*.py",
)
VERIFICATION = (
    "septic/tools/prepare_distribution.py",
    "septic/tools/push_checks.py",
    "septic/tools/check_links.py",
    "septic/tools/check_quality.py",
    "septic/tools/review_*.py",
    "septic/Makefile",
)
FIXTURE = "septic/bench-fixture/"
BOARD = FIXTURE + "pcb/"
FULL = (
    "septic/core/*",
    "septic/targets/*",
    "septic/tests/*",
    "septic/tools/*",
    "septic/docs/engineering/tank-reference.json",
    "septic/start_simulator",
    "septic/stop_simulator",
    "septic/requirements-*.txt",
    "septic/pyproject.toml",
    "*.py",
    "*.pyi",
)
BROWSER = (
    "septic/core/web/*",
    "septic/targets/simulator/web/*",
    "septic/targets/simulator/web_*.py",
    "septic/targets/simulator/http_server.py",
    "septic/tools/browser_checks/*",
    "septic/tools/check_browser.py",
)


def matches(name: str, patterns: tuple[str, ...]) -> bool:
    """Match repository-relative Git paths on either workstation OS."""
    return any(fnmatchcase(name, pattern) for pattern in patterns)


def fixture_checks(name: str) -> set[str]:
    """Keep fixture print, board and firmware checks separate."""
    if name.startswith(BOARD):
        if (
            name.endswith((".csv", "lib-table", "check_design.py", "check_clearance.py"))
            or ".kicad_" in name
        ):
            return {"fixture-board"}
        if name.endswith(
            (
                "assembly-and-test.md",
                "build_procedure.py",
                ".png",
                "assembly-and-test.pdf",
                "das-fixture-color.pdf",
            )
        ):
            return {"fixture-guide"}
        return set()
    return set() if name.endswith((".md", ".pdf")) else {"fixture"}


def checks_for(paths: set[str]) -> set[str]:
    """Combine independent risks. An accompanying PDF must never mask a runtime edit."""
    checks = set()
    for name in paths:
        if name.endswith((".py", ".pyi")):
            checks.add("quality")
        if matches(name, BROWSER):
            checks.add("browser")
        checks.update(groups(name))
    return checks


FOCUSED_TESTS = {
    "guides": (
        "test_guide_build",
        "test_guide_contracts",
        "test_notebook_receipts",
        "test_field_document_terminals",
        "test_style_ownership",
    ),
    "verification": ("test_distribution", "test_push_checks", "test_quality"),
    "electrical": (
        "test_service_set",
        "test_pickoff_schedule",
        "test_kicad_portability",
        "test_field_document_terminals",
        "test_electrical_connectivity",
        "test_electrical_lakeside",
        "test_electrical_sandfilter",
        "test_electrical_operation",
        "test_electrical_field_troubleshooting",
    ),
}


def groups(name: str) -> set[str]:
    """Keep a changed unit test with its owning scripts. Unknown executable changes run the suite."""
    if name.startswith(FIXTURE):
        return fixture_checks(name)
    if name == "septic/docs/sources/software-maintainer-reference.md":
        return {"maintainer"}
    if name.startswith("septic/tests/"):
        tests = {group for group, modules in FOCUSED_TESTS.items() if Path(name).stem in modules}
        if tests:
            return tests
    for group, patterns in (
        ("electrical", ELECTRICAL),
        ("guides", GUIDES),
        ("verification", VERIFICATION),
    ):
        if matches(name, patterns):
            return {group}
    if not name.endswith(".md") and matches(name, FULL):
        return {"suite"}
    return set()


def commands(checks: set[str], base: str) -> dict[str, list[str]]:
    """The bounded suite already includes septic unit tests and Python quality."""
    python = sys.executable
    unit = [python, "-B", "-m", "unittest"]
    tasks = {}
    if "suite" in checks:
        tasks["suite"] = [python, "run_tests.py", "--base", base, "--skip-long-running"]
    else:
        if "quality" in checks:
            tasks["quality"] = [python, "-m", "tools.check_quality", base]
        modules = {name for group in checks for name in FOCUSED_TESTS.get(group, ())}
        if modules:
            tasks["focused"] = unit + ["tests." + name for name in sorted(modules)]
    if "guides" in checks:
        tasks["print"] = [*unit, "discover", "-s", "../tools/guides"]
    if "fixture" in checks:
        tasks["fixture"] = [*unit, "discover", "-s", "bench-fixture"]
    if "fixture-guide" in checks:
        tasks["fixture-guide"] = [python, "-B", "bench-fixture/pcb/build_procedure.py", "--check"]
    if "browser" in checks:
        tasks["browser"] = [python, "tools/check_browser.py"]
    return tasks


def git(*args: str) -> bytes:
    """Use the canonical checkout even when the command starts in septic."""
    return subprocess.check_output(["git", *args], cwd=REPO)


def verify_board() -> None:
    """Run the fixture's board checks against fresh exports without publishing plots."""
    from tools import check_kicad as cad

    pcb = REPO / BOARD
    cli = cad.installed_cli()
    cad.check_version(cli)
    python = Path(cli).with_name("python.exe")
    interpreter = os.environ.get("KICAD_PYTHON", str(python) if python.exists() else sys.executable)
    with TemporaryDirectory() as folder:
        netlist = Path(folder) / "fixture.xml"
        for operation, output, source in (
            (["sch", "erc", "--exit-code-violations"], Path(folder) / "erc.rpt", "sch"),
            (["sch", "export", "netlist", "--format", "kicadxml"], netlist, "sch"),
            (
                ["pcb", "drc", "--schematic-parity", "--exit-code-violations"],
                Path(folder) / "drc.rpt",
                "pcb",
            ),
        ):
            cmd = [cli, *operation, "-o", cad.argument(output, cli), "das-fixture.kicad_" + source]
            subprocess.run(cmd, cwd=pcb, check=True)
        subprocess.run([sys.executable, "check_design.py", str(netlist)], cwd=pcb, check=True)
        subprocess.run([interpreter, "check_clearance.py"], cwd=pcb, check=True)


def snapshot(base: str) -> str | None:
    """Reuse only a complete staged tree, with the same baseline and local test environment."""
    if not (REPO / ".git").exists() or git("ls-files", "--others", "--exclude-standard", "-z"):
        return None
    if subprocess.run(["git", "diff", "--quiet"], cwd=REPO).returncode:
        return None
    versions = {}
    for tool in ("ruff", "mypy", "PyMuPDF", "reportlab", "playwright"):
        try:
            versions[tool] = metadata.version(tool)
        except metadata.PackageNotFoundError:
            versions[tool] = None
    return json.dumps(
        [
            base,
            git("write-tree").decode().strip(),
            sys.executable,
            sys.version,
            versions,
            os.getenv("SEPTIC_SCHEDULE_SEED"),
        ]
    )


def run_checks(checks: set[str], base: str, *, fresh: bool = False) -> None:
    """Keep one local success per task. Never cache failures or changes made during a check."""
    if "fixture-board" in checks:
        verify_board()
    if (REPO / ".git").exists() and git("rev-list", "--all", "--max-count=1"):
        base = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}").decode().strip()
    key = snapshot(base)
    for label, task in commands(checks, base).items():
        receipt = ROOT / "build/verification" / (label + ".json")
        record = json.dumps([key, task])
        if key and not fresh and receipt.is_file() and receipt.read_text() == record:
            print("Already passed for these inputs:", " ".join(task[1:]), flush=True)
            continue
        receipt.unlink(missing_ok=True)
        started = monotonic()
        print("Checking", " ".join(task[1:]), flush=True)
        subprocess.run(task, cwd=ROOT, check=True)
        print(f"Passed in {monotonic() - started:.1f}s", flush=True)
        if key and key != snapshot(base):
            raise SystemExit("Inputs changed during verification. Run the checks again.")
        if key:
            receipt.parent.mkdir(parents=True, exist_ok=True)
            receipt.write_text(record)


if __name__ == "__main__":
    # Explicit developer checks always run and can satisfy a later push of the same tree.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=("quality", "suite"))
    parser.add_argument("base")
    args = parser.parse_args()
    run_checks({args.check}, args.base, fresh=True)
