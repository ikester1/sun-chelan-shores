"""Independent recipient-facing simulator distribution number."""

import json
from pathlib import Path


# Keep the number reproducible in source; rebuilding does not allocate a new release.
def read_version(path=None):
    value = json.loads(
        Path(path or Path(__file__).with_name("distribution.json")).read_text(encoding="utf-8")
    )
    version = value.get("version") if isinstance(value, dict) else None
    if type(version) is not int or not 1 <= version <= 2147483647:
        raise ValueError("Simulator distribution version must be a positive integer")
    return version
