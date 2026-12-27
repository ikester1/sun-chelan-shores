"""Store simulator topology and give replacement monitors isolated installation data."""

import json
from pathlib import Path

from core.configuration import load, write, anchor_path
from core.durable_records import present, write_pair, erase
from core.storage import replace_durable

TEMPLATES = ("config.json", "mountainside-config.json")
NORMAL_PUMP_MODES = {"pump1": "auto", "pump2": "auto"}


# Anchor topology to the original installation, even after replacing either monitor.
def layout_path(paths):
    return (
        Path(load(paths[0])["subscriptions_file"]).expanduser().parent
        / "simulator-installation.json"
    )


# Default existing simulator installations to both monitors present.
def read_layout(paths):
    try:
        layout = json.loads(layout_path(paths).read_text())
    except FileNotFoundError:
        return [{"installed": True, "generation": 0} for _ in paths]
    if (
        not isinstance(layout, list)
        or len(layout) != len(paths)
        or any(
            not isinstance(item, dict)
            or set(item) != {"installed", "generation"}
            or type(item["installed"]) is not bool
            or type(item["generation"]) is not int
            or not 0 <= item["generation"] <= 49
            for item in layout
        )
    ):
        raise ValueError("Invalid simulator installation layout")
    return layout


# Persist monitor presence independently of the running plant.
def save_layout(paths, layout):
    path = layout_path(paths)
    path.parent.mkdir(parents=True, exist_ok=True)
    replace_durable(path, json.dumps(layout, indent=2) + "\n")


# Choose a distinct fictional phone identity so stale pairing cannot reach a replacement.
def station_number(path, index, generation):
    if not generation:
        return load(path).get("station_number")
    return f"+120255501{generation * 2 + index:02d}"


# Reuse host bindings while a new monitor begins with factory settings and empty storage.
def station_path(path, index, generation):
    if not generation:
        return path
    host = load(path)
    slot = (
        Path(host["subscriptions_file"]).expanduser().parent
        / "simulator-monitors"
        / f"{index}-{generation}"
    )
    profile = slot / "config.json"
    if (
        present(profile)
        or present(anchor_path(profile))
        or (slot / "phones.txt.established").exists()
    ):
        config = load(profile)
    else:
        template = Path(__file__).with_name(TEMPLATES[index])
        config = load(template)
        config["panel"]["pump_modes"] = NORMAL_PUMP_MODES.copy()
        config.update(
            subscriptions_file=str(slot / "phones.txt"),
            counter_snapshot_directory=str(slot / "counters"),
            recipients=[],
            station_role="standalone",
            system_name="New Monitor",
            site_name="",
            simulator_setup_required=True,
            station_number=station_number(path, index, generation),
            partner={"service": "absent"},
            # A fresh identity must commission and pair via the existing service flow.
            commissioning_enabled=False,
        )
    for key in (
        "volatile_directory",
        "web",
        "simulator_partner_port",
        "simulator_preferences_file",
    ):
        if key in host:
            config[key] = host[key]
    config["reader"]["input_file"] = host["reader"]["input_file"]
    slot.mkdir(parents=True, exist_ok=True)
    write(profile, config)
    return profile


def reset_standalone(path):
    """Persist a deliberate standalone installation before a lone monitor boots."""
    from core.monitor_setup import durable_unlink
    from core.subscriptions import from_config

    config = load(path)
    store = from_config(config)
    with store.transaction():
        write_pair(
            Path(str(store.path) + ".pairing.json"),
            {"format": 1, "epoch": config.get("pairing_epoch"), "partner": {"service": "absent"}},
        )
        store.mark_integrity("pairing=crc32")
        for suffix in (".monitor-key-a.json", ".monitor-key-b.json"):
            durable_unlink(Path(str(store.path) + suffix))
        for suffix in (".monitor-removal.json", ".monitor-mirror.json"):
            erase(Path(str(store.path) + suffix))
