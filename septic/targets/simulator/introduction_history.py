"""Verified, reproducible example history; never installed monitor state or a live-data backup."""

import base64
import hashlib
import json
import os
from pathlib import Path
from core.installation_files import counter_directory, COUNTER_FILES
from core.counter_snapshots import decode

PATH = Path(__file__).with_name("introduction-history.json")
DAYS = 60


# Hash portable data canonically so shipped history is validated before any use.
def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


# Rebuild representative results when the physical model changes, not for unrelated UI text.
# Hash LF-normalized source so CRLF checkouts (Git core.autocrlf on Windows) match the shipped fixture.
def model_digest():
    names = ("physical_system.py", "virtual_system.py", "tank_reference.py")
    return digest(
        {
            name: hashlib.sha256(
                Path(__file__).with_name(name).read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
            for name in names
        }
    )


# Reject damaged/inapplicable examples; the ordinary real-time preparation remains the fallback.
def load(settings, names=None):
    if os.environ.get("SEPTIC_INTRODUCTION_REBUILD") == "1":
        return None
    try:
        record = json.loads(PATH.read_text(encoding="utf-8"))
        data = record["data"]
        if (
            record["sha256"] != digest(data)
            or data["format"] != 1
            or data["days"] != DAYS
            or data["homes"] != 4
            or data["settings"] != settings
            or data["model_sha256"] != model_digest()
            or len(data["stations"]) != 2
        ):
            return None
        if names is not None and [station["name"] for station in data["stations"]] != names:
            return None
        for station in data["stations"]:
            decode(base64.b64decode(station["counters"], validate=True))
            if len(station["messages"]) > 100:
                return None
        return data
    except (OSError, ValueError, KeyError, TypeError):
        return None


# Restore validated illustrative observations; a scene cut may keep the actual delivered conversation.
def apply(session, data, *, wall=None, mono=None, retain_messages=False):
    from core.storage import replace_durable

    for station in session.active.stations:
        station.cut_power()
    session.clock.wall = data["wall"] if wall is None else wall
    session.clock.mono = session.history_end if mono is None else mono
    for station, history in zip(session.active.stations, data["stations"]):
        counters = counter_directory(station.c)
        counters.mkdir(parents=True, exist_ok=True)
        replace_durable(
            counters / COUNTER_FILES[0], base64.b64decode(history["counters"]).decode("ascii")
        )
        (counters / COUNTER_FILES[1]).unlink(missing_ok=True)
        if not retain_messages:
            station.messages.clear()
            station.messages.extend(reversed(history["messages"]))
            station.message_id = max((m["id"] for m in station.messages), default=0)
        station.seen.clear()
        station.tick()
    model = session.clock.physical
    p = data["physical"]
    interlock = p.get("fresh_water_interlock", {})
    model.well_breaker_tripped = interlock.get("breaker_tripped", False)
    model.well_breaker_on = interlock.get("breaker_on", not model.well_breaker_tripped)
    model.fresh_water_gallons = interlock.get("reserve_gallons", model.fresh_water_gallons)
    for prefix in ("lake", "sand"):
        panel = getattr(model, prefix)
        meters = p["pump_totals"][prefix]
        panel.starts = [m["cycles"] for m in meters]
        panel.runtime = [m["runtime_seconds"] for m in meters]
        panel.float_ons = dict(p["float_ons"][prefix])
        panel.water = p[prefix + "_gallons"]
        panel.meter_at = session.clock.wall
        panel.floats = dict(p["float_states"][prefix])
        panel.contacts = panel.floats.copy()
    model.lake.pumped = p["lake_pumped_gallons"]
    model.sand.pumped = p["discharged_gallons"]
    model.generated = p["generated_gallons"]
    model.discharged = p["discharged_gallons"]
    model.pipe.leaked = p["leaked_gallons"]
    model.pipe.delivered = p["delivered_gallons"]
    model.pipe.water = p["pipe_gallons"]
    model.filter_cells = list(p["filter_cells"])
    model.filter_held = [0.0] * 4
    model.filter_pending.clear()
    model.last = session.clock.wall
    model.next_pulse = session.clock.wall + 1
    model._updated = None
    model.initial = (
        model.lake.water
        + model.sand.water
        + model.pipe.water
        + sum(model.filter_cells)
        + model.discharged
        + model.pipe.leaked
        - model.generated
    )
