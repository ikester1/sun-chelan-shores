"""Reject new mypy errors without allowing an error budget to move between files."""

from collections import Counter
import json
import os
import subprocess
import sys


# Match errors by source rather than line number. Count identical occurrences separately.
def diagnostics(root, output):
    errors = []
    for line in output.splitlines():
        item = json.loads(line)
        if item.get("severity") == "note" and isinstance(item.get("message"), str):
            continue
        if item.get("severity") != "error":
            raise ValueError(f"Unexpected mypy diagnostic: {line}")
        path, number = item["file"], item["line"]
        source = (root / path).read_text(encoding="utf-8").splitlines()[number - 1].strip()
        key = (path, item["code"], item["message"], source)
        errors.append((key, number))
    return errors


# Run identical checks on both revisions, independent of optional packages on the machine.
def type_errors(root):
    command = [
        sys.executable,
        "-m",
        "mypy",
        "--config-file=",
        "--cache-dir",
        os.devnull,
        "--python-version",
        "3.10",
        "--no-site-packages",
        "--follow-imports=silent",
        "--output=json",
        # These are release tools with external build and browser dependencies.
        "--exclude",
        r"^targets/simulator/windows/(build|check_installation)\.py$",
        "core",
        "targets",
        "tools/check_interfaces.py",
    ]
    result = subprocess.run(command, cwd=root, stdout=subprocess.PIPE, text=True)
    # Mypy 1.18.2 returns 1 for JSON notes alone. A failed run still needs valid diagnostics.
    if result.returncode not in (0, 1) or not result.stdout.strip():
        result.check_returncode()
    return diagnostics(root, result.stdout)


# A fixed error drops out of the comparison as soon as its revision becomes the base.
def new_errors(before, after):
    allowed = Counter(key for key, _ in before)
    for key, number in after:
        if allowed[key]:
            allowed[key] -= 1
        else:
            path, code, message, _ = key
            yield f"septic/{path}:{number}: {message} [{code}]"
