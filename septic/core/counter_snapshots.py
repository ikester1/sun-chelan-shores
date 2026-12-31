"""Bounded approximate cycle/hour meters, saved in alternating text snapshots.

Pump and common-alarm totals, their origin, and a small periodic-message schedule persist; never individual pump events.
A save overwrites the older fixed-size file. The newest known-good file is not
changed until the other write and its durable flush succeed. CRC detects torn
records, not malicious edits. Target storage owns physical writes and syncing.
Run checkpoints outside the polling thread: a slow filesystem must not hold up
high-water detection. Exactly one monitor may own this snapshot directory.
"""

import binascii
import json
import math
from pathlib import Path
from core.installation_files import COUNTER_FILES
from core.daily_status import validate_schedule
from core.pumping_activity import validate_activity
import threading

PUMPS = ("pump1", "pump2")
SIZE = 1024
VERSION = 6


# Create zero-valued pump meters for a new history.
def empty_totals():
    return {p: {"starts": 0, "observed_runtime_seconds": 0.0} for p in PUMPS}


# Reject malformed or out-of-range pump totals.
def validate_totals(totals):
    if not isinstance(totals, dict) or set(totals) != set(PUMPS):
        raise ValueError("Invalid pump totals")
    for value in totals.values():
        if not isinstance(value, dict) or set(value) != {"starts", "observed_runtime_seconds"}:
            raise ValueError("Invalid counter fields")
        count, runtime = value["starts"], value["observed_runtime_seconds"]
        if type(count) is not int or not 0 <= count < 2**63:
            raise ValueError("Invalid cycle count")
        if (
            type(runtime) not in (int, float)
            or not math.isfinite(runtime)
            or not 0 <= runtime <= 1e12
        ):
            raise ValueError("Invalid runtime")


# Compute the snapshot integrity checksum.
def checksum(payload):
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(
        "ascii"
    )
    return "%08x" % (binascii.crc32(canonical) & 0xFFFFFFFF)


# Encode a fixed-size, checksummed pump snapshot.
def encode(payload):
    data = (
        json.dumps(
            {"payload": payload, "crc32": checksum(payload)},
            sort_keys=True,
            indent=None if payload.get("version", 0) >= 5 else 2,
            separators=(",", ":") if payload.get("version", 0) >= 5 else None,
            allow_nan=False,
        )
        + "\n"
    ).encode("ascii")
    if len(data) > SIZE:
        raise ValueError("Snapshot exceeds fixed record size")
    return data.ljust(SIZE, b" ")


# Validate and decode a stored pump snapshot.
def decode(data):
    if len(data) != SIZE:
        raise ValueError("Incomplete snapshot")
    record = json.loads(data.decode("ascii"))
    if not isinstance(record, dict) or set(record) != {"payload", "crc32"}:
        raise ValueError("Invalid snapshot record")
    p = record["payload"]
    if (
        not isinstance(p, dict)
        or type(p.get("version")) is not int
        or p["version"] not in (1, 2, 3, 4, 5, VERSION)
    ):
        raise ValueError("Unsupported snapshot version")
    fields = {"version", "sequence", "saved_at", "interval_seconds", "totals", "totals_incomplete"}
    if p["version"] >= 2:
        fields.add("totals_started_at")
    if p["version"] >= 3:
        fields.add("periodic_status")
    if p["version"] >= 4:
        fields.add("panel_alarm")
        alarm = p.get("panel_alarm")
        if (
            not isinstance(alarm, dict)
            or set(alarm) != {"count", "seconds"}
            or type(alarm["count"]) is not int
            or not 0 <= alarm["count"] < 2**63
            or type(alarm["seconds"]) not in (int, float)
            or not math.isfinite(alarm["seconds"])
            or not 0 <= alarm["seconds"] <= 1e12
        ):
            raise ValueError("Invalid panel alarm totals")
    if p["version"] >= 6:
        fields.add("activity")
        validate_activity(p.get("activity"))
    if set(p) != fields or record["crc32"] != checksum(p):
        raise ValueError("Snapshot checksum/fields invalid")
    if type(p["sequence"]) is not int or not 1 <= p["sequence"] < 2**63:
        raise ValueError("Invalid snapshot sequence")
    for name in ("saved_at", "interval_seconds"):
        if type(p[name]) not in (int, float) or not math.isfinite(p[name]) or p[name] < 0:
            raise ValueError("Invalid snapshot time")
    if p["interval_seconds"] <= 0 or type(p["totals_incomplete"]) is not bool:
        raise ValueError("Invalid snapshot policy")
    origin = p.get("totals_started_at")
    if origin is not None and (
        type(origin) not in (int, float)
        or not math.isfinite(origin)
        or not 946684800 <= origin <= 253402300799
    ):
        raise ValueError("Invalid pump-total start time")
    validate_totals(p["totals"])
    if p["version"] >= 3:
        validate_schedule(p["periodic_status"])
    return p


class CounterSnapshots:
    """Own recovery, alternating selection and monotonic checkpoint scheduling."""

    # Restore the newest valid pump-totals snapshot and checkpoint schedule.
    def __init__(self, directory, storage, interval=43200, retry=300, now=0, mono=0):
        for value in (interval, retry):
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError("Snapshot intervals must be positive and finite")
        self.directory = Path(directory).expanduser()
        self.storage, self.interval, self.retry = storage, interval, retry
        self.paths = [self.directory / name for name in COUNTER_FILES]
        # Administrative reset checkpoints both generations while retaining ownership.
        self.lock = threading.RLock()
        self.retired = False
        self.active = None
        self.sequence = 0
        self.panel_alarm = {"count": 0, "seconds": 0.0}
        self.saved_activity = None
        self.saved_alarm = None
        self.saved = None
        self.periodic_status = {"checked_date": None, "activity": False}
        self.saved_periodic_status = None
        self.saved_at = None
        self.restored_saved_at = None
        self.totals = empty_totals()
        # A new or irrecoverably lost history starts here; loss of earlier totals stays explicit.
        self.totals_started_at = now if 946684800 <= now <= 253402300799 else None
        self.upgrade_pending = False
        self.totals_incomplete = False
        self.error = None
        self.restore_warning = None
        self.startup_gap_seconds = None
        candidates, failures = [], []
        for index, path in enumerate(self.paths):
            try:
                with path.open("rb") as stream:
                    payload = decode(stream.read(SIZE + 1))
                candidates.append((payload["sequence"], index, payload))
            except FileNotFoundError:
                pass
            except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
                failures.append(path.name)
        if candidates:
            # A duplicate sequence with different payloads is ambiguous, not a
            # reason to silently select one of two conflicting sets of totals.
            if (
                len(candidates) == 2
                and candidates[0][0] == candidates[1][0]
                and candidates[0][2] != candidates[1][2]
            ):
                failures = [p.name for p in self.paths]
                candidates = []
            else:
                _, self.active, payload = max(candidates)
                self.sequence = payload["sequence"]
                self.panel_alarm = payload.get("panel_alarm", {"count": 0, "seconds": 0.0})
                self.saved_alarm = dict(self.panel_alarm)
                self.saved_activity = payload.get("activity")
                self.totals = payload["totals"]
                self.periodic_status = payload.get(
                    "periodic_status", {"checked_date": None, "activity": False}
                )
                self.saved_periodic_status = dict(self.periodic_status)
                self.totals_started_at = payload.get("totals_started_at")
                self.upgrade_pending = payload["version"] != VERSION
                self.saved = json.loads(json.dumps(self.totals))
                self.saved_at = payload["saved_at"]
                self.restored_saved_at = self.saved_at
                self.totals_incomplete = payload["totals_incomplete"]
                # This is time since the saved snapshot, NOT measured downtime.
                # It is meaningful only if the wall clock is trustworthy.
                if now >= self.saved_at >= 946684800:
                    self.startup_gap_seconds = now - self.saved_at
        # Software-start records do not establish that counters were ever saved.
        # A surviving valid snapshot is normal recovery, even after a torn write.
        if failures and not candidates:
            self.restore_warning = "No valid pump-counter snapshot; earlier totals unavailable"
            self.error = self.restore_warning
            self.totals_incomplete = True
        elif failures:
            self.upgrade_pending = True  # Repair the invalid slot on the next save.
        self.next_due = mono + (retry if failures else interval)

    # Describe the current snapshot recovery and save state.
    def status(self):
        return {
            "directory": str(self.directory),
            "sequence": self.sequence,
            "saved_at": self.saved_at,
            "restored_saved_at": self.restored_saved_at,
            "interval_seconds": self.interval,
            "error": self.error,
            "restore_warning": self.restore_warning,
            "totals_incomplete": self.totals_incomplete,
            "totals_started_at": self.totals_started_at,
            "time_since_snapshot_at_start_seconds": self.startup_gap_seconds,
        }

    # Save on deadline even if idle; shutdown skips unchanged saved totals.
    def checkpoint(
        self,
        totals,
        now,
        mono,
        shutdown=False,
        periodic_status=None,
        panel_alarm=None,
        activity=None,
    ):
        """Save on deadline even if idle; shutdown skips unchanged saved totals.

        On failure keep the selected good generation and retry deadline. Never
        advance to overwrite that good file because the other write failed.
        """
        with self.lock:
            if self.retired:
                return False
            panel_alarm = dict(self.panel_alarm if panel_alarm is None else panel_alarm)
            periodic_status = dict(
                self.periodic_status if periodic_status is None else periodic_status
            )
            if not shutdown and mono < self.next_due:
                return False
            if (
                shutdown
                and activity == self.saved_activity
                and self.saved_alarm == panel_alarm
                and self.saved == totals
                and self.saved_periodic_status == periodic_status
                and not self.error
                and not self.upgrade_pending
            ):
                return False
            try:
                validate_totals(totals)
                validate_schedule(periodic_status)
                if type(now) not in (int, float) or not math.isfinite(now) or now < 0:
                    raise ValueError("Invalid snapshot wall clock")
                target = 0 if self.active is None else 1 - self.active
                payload = {
                    "version": VERSION,
                    "sequence": self.sequence + 1,
                    "saved_at": now,
                    "interval_seconds": self.interval,
                    "totals": totals,
                    "totals_incomplete": self.totals_incomplete,
                    "totals_started_at": self.totals_started_at,
                    "periodic_status": periodic_status,
                    "panel_alarm": panel_alarm,
                    "activity": activity,
                }
                data = encode(payload)
                decode(data)
                self.storage.write_fixed_snapshot(self.paths[target], data)
            except (OSError, ValueError) as exc:
                self.error = str(exc)[:256]
                self.next_due = mono + self.retry
                return False
            self.saved_activity = activity
            self.panel_alarm = dict(panel_alarm)
            self.saved_alarm = dict(panel_alarm)
            self.periodic_status = dict(periodic_status)
            self.saved_periodic_status = dict(periodic_status)
            self.upgrade_pending = False
            self.sequence += 1
            self.active = target
            self.saved_at = now
            self.saved = json.loads(json.dumps(totals))
            self.error = None
            self.next_due = mono + self.interval
            return True
