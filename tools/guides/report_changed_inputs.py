"""Explain stale published guide fingerprints in the GitHub run summary."""

import json

from build_guides import (
    COMPLETE,
    MANIFEST,
    NOTEBOOK_GUIDES,
    SHARED_INPUTS,
    fingerprints,
    notebook_inputs,
    shared_fingerprints,
)


def changed_inputs(recorded, current):
    """Return the paths added, removed, or changed since the last guide build."""
    return sorted(
        path for path in recorded.keys() | current.keys() if recorded.get(path) != current.get(path)
    )


def main() -> None:
    """Report notebook sources as well as edits to the contributing guides."""
    manifest = json.loads(MANIFEST.read_text())
    recorded = manifest["guides"]
    current = {**fingerprints(), **shared_fingerprints()}
    if NOTEBOOK_GUIDES <= recorded.keys():
        current[COMPLETE] = notebook_inputs(manifest)
        recorded[COMPLETE] = manifest.get("notebook", {})
    print("\n**Changed build inputs**")
    for name, inputs in current.items():
        paths = changed_inputs(recorded.get(name, {}).get("inputs", {}), inputs)
        if paths:
            print(f"\n{name}\n")
            for path in paths:
                prefix = "" if name == COMPLETE or name in SHARED_INPUTS else "septic/"
                print(f"    {prefix}{path}")


if __name__ == "__main__":
    main()
