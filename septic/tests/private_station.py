"""Small independent fixtures for a controlled clock and isolated simulator storage."""

from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

from core.configuration import load


# Register cleanup immediately, including when later fixture setup fails.
def private_root(case: unittest.TestCase) -> Path:
    directory = tempfile.TemporaryDirectory(dir="/dev/shm")
    case.addCleanup(directory.cleanup)
    return Path(directory.name)


# Start from the real panel profile, disconnect both peer paths and isolate every store.
def standalone(root: Path, *, sand: bool = False) -> dict:
    filename = "mountainside-config.json" if sand else "config.json"
    config = load(Path("targets/simulator") / filename)
    (root / "ram").mkdir(exist_ok=True)
    config.update(
        station_role="standalone",
        partner={"number": ""},
        recipients=[],
        simulator_partner_port=None,
        simulator_peer_number="",
        volatile_directory=str(root / "ram"),
        subscriptions_file=str(root / "phones"),
        counter_snapshot_directory=str(root / "counters"),
    )
    return config


class Clock:
    # Fix wall time independently of the host and advance elapsed seconds explicitly.
    def __init__(self, origin=None):
        self.t = 0
        self.origin = (
            origin
            if origin is not None
            else datetime(
                2026, 11, 15, 9, 59, 59, tzinfo=ZoneInfo("America/Los_Angeles")
            ).timestamp()
        )

    # Return controlled wall time.
    def time(self):
        return self.origin + self.t

    # Return controlled elapsed time.
    def monotonic(self):
        return self.t
