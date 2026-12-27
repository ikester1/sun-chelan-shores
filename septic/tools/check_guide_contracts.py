#!/usr/bin/env python3
"""Check known guide contracts and list sections to review after source changes."""

import argparse
import fnmatch
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "docs/documentation-impact.json"


# Match a named heading and its descendants without coupling checks to page numbers.
def section(text, heading):
    lines = text.splitlines()
    start = next(
        (
            i
            for i, line in enumerate(lines)
            if line.lstrip("# ").strip() == heading and line.startswith("#")
        ),
        None,
    )
    if start is None:
        raise ValueError("Missing heading: " + heading)
    level = len(lines[start]) - len(lines[start].lstrip("#"))
    end = next(
        (
            i
            for i in range(start + 1, len(lines))
            if lines[i].startswith("#") and len(lines[i]) - len(lines[i].lstrip("#")) <= level
        ),
        len(lines),
    )
    return "\n".join(lines[start:end])


# Keep current guide sections connected to existing authoritative files and regression modules.
def check(overrides=None, *, system_only=False):
    plan = json.loads(MAP.read_text())
    errors = []
    overrides = overrides or {}
    guide_sources = plan["system_guide_sources"] if system_only else plan["guide_sources"]
    if not system_only:
        discovered = {
            p.relative_to(ROOT).as_posix()
            for pattern in ("docs/sources/*.md", "docs/sources/notebook/*.txt")
            for p in ROOT.glob(pattern)
        }
        if discovered != set(plan["guide_sources"]):
            errors.append("Guide source inventory changed; update the impact map explicitly")

    # Read source once; mutation tests can substitute text without touching project files.
    def read(name):
        return overrides[name] if name in overrides else (ROOT / name).read_text()

    for topic in plan["topics"]:
        if system_only and not any(g["path"] in guide_sources for g in topic["guides"]):
            continue
        for pattern in topic["inputs"]:
            if system_only and pattern.startswith(("core/", "targets/")):
                continue
            if not list(ROOT.glob(pattern)):
                errors.append(topic["id"] + ": missing input " + pattern)
        for name in topic["tests"]:
            if not system_only and not (ROOT / name).is_file():
                errors.append(topic["id"] + ": missing test " + name)
        for guide in topic["guides"]:
            if system_only and guide["path"] not in guide_sources:
                continue
            try:
                section(read(guide["path"]), guide["section"])
            except (OSError, ValueError) as exc:
                errors.append(topic["id"] + ": " + str(exc))
    for rule in plan["rules"]:
        if system_only and rule["path"] not in guide_sources:
            continue
        try:
            text = read(rule["path"])
            if rule.get("section"):
                text = section(text, rule["section"])
        except (OSError, ValueError) as exc:
            errors.append(rule["id"] + ": " + str(exc))
            continue
        for pattern in rule.get("require", []):
            if not re.search(pattern, text, re.S | re.M):
                errors.append(rule["id"] + ": required explanation missing: " + pattern)
        for pattern in rule.get("forbid", []):
            if re.search(pattern, text, re.S | re.M):
                errors.append(rule["id"] + ": obsolete claim found: " + pattern)
    from tools.check_style_ownership import check as check_style

    errors.extend(check_style())
    if not system_only:
        from tools.check_message_ownership import check as check_wording

        errors.extend(check_wording())
    if system_only:
        examples = {}
    else:
        from tools.guide_examples import sms_examples

        examples = sms_examples()
    for name in guide_sources:
        for key in re.findall(r"\[\[SMS:([^\]]+)\]\]", read(name)):
            if key not in examples:
                errors.append(name + ": missing executable message example " + key)
        if re.search(r"`STATUS (?:ON|OFF)(?:[ `])", read(name)):
            errors.append(name + ": retired routine-update syntax; use UPDATES ON/OFF")
        if re.search(r"`(?:JOIN|QUIT)(?:[ `])", read(name)):
            errors.append(name + ": retired subscription command")
    return errors


# Stop a guide or package build when a known current contract contradicts its source.
def require(*, system_only=False):
    errors = check(system_only=system_only)
    if errors:
        raise ValueError("Guide contract check failed:\n" + "\n".join(errors))


# Report review scope rather than requiring every reviewed guide to have a cosmetic edit.
def impacted(paths):
    plan = json.loads(MAP.read_text())
    if any(
        fnmatch.fnmatch(path, pattern)
        for pattern in plan.get("shared_inputs", [])
        for path in paths
    ):
        return plan["topics"]
    return [
        topic
        for topic in plan["topics"]
        if any(
            fnmatch.fnmatch(path, pattern)
            for pattern in [*topic["inputs"], *(g["path"] for g in topic["guides"])]
            for path in paths
        )
    ]


# Use an explicit Git baseline, including untracked paths; the command never edits files.
def changed_paths(reference):
    prefix = "septic/"
    names = subprocess.check_output(
        ["git", "diff", "--name-only", reference], cwd=ROOT.parent, text=True
    ).splitlines()
    names += subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "--full-name"],
        cwd=ROOT.parent,
        text=True,
    ).splitlines()
    return [name[len(prefix) :] if name.startswith(prefix) else "../" + name for name in names]


# Keep this command usable with the standard library and existing monitor sources only.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--changed-from", help="List impacted topics and guide sections relative to a Git revision"
    )
    parser.add_argument(
        "--system-only",
        action="store_true",
        help="Check the four infrastructure guides without importing monitor code; no executable-message verification",
    )
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    errors = check(system_only=args.system_only)
    if errors:
        raise SystemExit("\n".join(errors))
    print(
        "PASS: static infrastructure-guide checks; no monitor code exercised"
        if args.system_only
        else "PASS: guide contracts, mapped sections and executable message examples"
    )
    if args.changed_from:
        for topic in impacted(changed_paths(args.changed_from)):
            print(topic["id"] + ":")
            for guide in topic["guides"]:
                print("  " + guide["path"] + " — " + guide["section"])
        print(
            "Record factual review, unchanged sections and unresolved issues in the task verification record. These checks do not replace editorial review."
        )


if __name__ == "__main__":
    main()
