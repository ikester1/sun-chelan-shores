"""Exercise the router sources on Python 3.9 without access to the simulator."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from tools.build_metadata import target_metadata

ROOT = Path(__file__).resolve().parents[1]

# Import every module, including those the current router tests never reach.
IMPORTS = """
import importlib, pkgutil
import core, targets.advantech
for package in (core, targets.advantech):
    for module in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        importlib.import_module(module.name)
"""


# Mirror the hosted router-only tree and select the installed adapter.
def stage_router(directory: Path) -> None:
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for folder in ("core", "targets/advantech"):
        shutil.copytree(ROOT / folder, directory / folder, ignore=ignore)
    (directory / "tests").mkdir()
    for name in ("targets/__init__.py", "tests/__init__.py", "tests/test_router_units.py"):
        shutil.copyfile(ROOT / name, directory / name)
    (directory / "core/build_target.py").write_text(target_metadata("advantech"))


# Use clean processes so an earlier import cannot make a later check pass.
def main() -> None:
    version = sys.version.split()[0]
    if sys.version_info[:2] != (3, 9):
        raise SystemExit(f"Router checks require Python 3.9. Found {version}. Check PYTHON39.")
    print(f"Checking router imports, prerequisites and units on Python {version}", flush=True)
    # The unit suite starts a child interpreter to exercise the native SMS hook.
    env = dict(os.environ, PYTHONPATH="", PYTHONNOUSERSITE="1")
    with TemporaryDirectory() as temp:
        stage_router(Path(temp))
        for args in (
            ("-c", IMPORTS),
            ("-m", "core.diagnostics", "--modules-only"),
            ("-m", "unittest", "tests.test_router_units"),
        ):
            subprocess.run([sys.executable, "-ESB", *args], cwd=temp, env=env, check=True)


if __name__ == "__main__":
    main()
