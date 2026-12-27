"""Check changes to Python sources against a local Git commit (default HEAD)."""

import argparse
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

from tools.review_functions import complexity_scores, functions, regressions
from tools.review_types import new_errors, type_errors

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ("*.py", "*.pyi", "septic/start_simulator", "septic/stop_simulator")


# Read only project Python sources, including locally created files before staging.
def working_files():
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *SOURCES],
        cwd=ROOT,
    )
    return sorted(name for name in names.decode().split("\0") if name and (ROOT / name).is_file())


# Run both style checks on the same sources locally and on GitHub.
def check_style(paths):
    for task in (["format", "--check"], ["check"]):
        command = [
            sys.executable,
            "-m",
            "ruff",
            *task,
            "--no-cache",
            "--config",
            "septic/pyproject.toml",
            "--",
            *paths,
        ]
        subprocess.run(command, cwd=ROOT, check=True)


# Materialize just the old source files without switching branches or importing old code.
def snapshot(base, directory):
    revision = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", base + "^{commit}"],
        cwd=ROOT,
        text=True,
    ).strip()
    archive = subprocess.check_output(
        ["git", "archive", "--format=zip", revision, "--", *SOURCES], cwd=ROOT
    )
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        files.extractall(directory)
    return revision


# Skip unchanged files and treat newly introduced paths as new code.
def function_checks(previous, paths):
    for path in paths:
        old = previous / path
        before = old.read_bytes() if old.exists() else b""
        after = (ROOT / path).read_bytes()
        if before != after:
            prior = functions(before, complexity_scores(path, before)) if before else {}
            current = functions(after, complexity_scores(path, after))
            yield from regressions(path, prior, current)


# Report all findings together so a maintainer can fix them in one pass.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="HEAD")
    args = parser.parse_args()
    if args.base == "HEAD" and not subprocess.check_output(
        ["git", "rev-list", "--all", "--max-count=1"], cwd=ROOT
    ):
        print("No commits yet. Checking style only. Change checks need a base commit.")
        check_style(working_files())
        return 0
    with TemporaryDirectory() as directory:
        previous = Path(directory)
        revision = snapshot(args.base, previous)
        print(f"Checking Python changes against {revision[:12]}", flush=True)
        paths = working_files()
        check_style(paths)
        failures = list(function_checks(previous, paths))
        before = type_errors(previous / "septic")
        after = type_errors(ROOT / "septic")
        failures.extend(new_errors(before, after))
        print(f"mypy errors: {len(before)} in base, {len(after)} now")
    for message in failures:
        print(message)
    return int(bool(failures))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from None
