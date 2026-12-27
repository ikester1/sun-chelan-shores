"""Release-owned simulator input and isolated host bindings."""

from pathlib import Path


def default_config_path():
    """Locate the source simulator template independent of the launch directory."""
    return Path(__file__).with_name("config.json")


def recognizes_path(path):
    """The simulator has no globally fixed installed configuration path."""
    return False


def release_reader(config, mapping):
    """Bind the common observation mapping to a simulated input source."""
    return dict(
        mode="simulation",
        input_file=config.get("reader", {}).get("input_file", "targets/simulator/inputs.json"),
        count=16,
        mapping=mapping,
        input_schema_version=2,
    )


def materialize_release(config, overrides, old, reader):
    """No additional simulator release settings are required."""


def fallback_binding(path, keys):
    """Recover into an isolated host slot, never another station's data."""
    # Do not use the other simulator's installed paths or real subscriber files as defaults.
    import hashlib

    runtime = Path("/dev/shm") if Path("/dev/shm").is_dir() else path.parent
    slot = runtime / ("septic-recovery-" + hashlib.sha256(str(path).encode()).hexdigest()[:12])
    number_file = next(
        (
            path.parent / name
            for name in ("subscribers.txt", "phones.txt", "subscriptions.txt")
            if any(
                Path(str(path.parent / name) + suffix).exists()
                for suffix in ("", ".bak", ".established")
            )
        ),
        path.parent / "subscriptions.txt",
    )
    return {
        "target": "simulator",
        "volatile_directory": str(slot),
        "subscriptions_file": str(number_file),
        "counter_snapshot_directory": str(path.parent / "counters"),
        "reader": {"input_file": str(path.parent / "inputs.json")},
        "reader_command": ["@python", "-m", "core.panel_input_reader"],
        "web": {"host": "127.0.0.1", "port": 0},
    }
