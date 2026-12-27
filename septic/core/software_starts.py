"""Persistent software starts, independent of cumulative pump meters."""

from pathlib import Path
from core.durable_records import read_pair, write_pair, present, ERRORS


# Reject malformed counts, including booleans and overflow.
def validate(value):
    if (
        set(value) != {"starts"}
        or type(value["starts"]) is not int
        or not 0 <= value["starts"] < 2**63 - 1
    ):
        raise ValueError("Invalid software start count")


# Count each actual start; a lost prior count stays visibly unavailable.
def record_start(config):
    path = (
        Path(
            config.get(
                "counter_snapshot_directory",
                str(Path(config["volatile_directory"]) / "counter-snapshots"),
            )
        ).expanduser()
        / "software-starts.json"
    )
    try:
        if present(path):
            value = read_pair(path, validate, legacy=True)[1]["starts"]
        elif any(
            (path.parent / name).exists()
            for name in ("counters-a.txt", "counters-b.txt", "alert-episodes.json")
        ):
            raise ValueError("Previous software start count unavailable")
        else:
            value = 0
        write_pair(path, {"starts": value + 1}, validate, legacy=True)
        return value, None
    except ERRORS as exc:
        return None, str(exc)
