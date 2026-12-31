"""File names shared by monitor startup, persistence and explicit reset operations."""

from pathlib import Path

COUNTER_FILES = ("counters-a.txt", "counters-b.txt")
ALERT_EPISODES = "alert-episodes.json"
STARTS = "software-starts.json"
START_FILES = (STARTS, STARTS + ".bak")
HISTORY_FILES = (*COUNTER_FILES, ALERT_EPISODES)
SNAPSHOT_FILES = (*HISTORY_FILES, *START_FILES)


def counter_directory(config: dict) -> Path:
    """Keep ownership, readers and writers on the same installation directory."""
    if "counter_snapshot_directory" in config:
        return Path(config["counter_snapshot_directory"]).expanduser()
    return Path(config["volatile_directory"]).expanduser() / "counter-snapshots"


def recovery_path(config: dict) -> Path:
    """The reboot allowance survives counter changes and lives beside subscriptions."""
    return Path(config["subscriptions_file"]).expanduser().parent / "recovery.json"
