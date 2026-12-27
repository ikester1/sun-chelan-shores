#!/usr/bin/env python3
"""Capture a completed private 60-day run as the portable homeowner example fixture."""

import argparse
import base64
import json
from pathlib import Path
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.counter_snapshots import CounterSnapshots
from core import storage
from core.software_version import VERSION
from targets.simulator.introduction_history import PATH, digest, model_digest


# Read only an explicitly selected private simulator; no write API or real hardware is used.
def get(base, path):
    with urllib.request.urlopen(base + path, timeout=5) as response:
        return json.load(response)


# Preserve observed common meters using the common snapshot writer, never assigned example counts.
def capture(base, output=PATH):
    if not base.startswith(("http://127.0.0.1:", "http://localhost:")) or base.rsplit(":", 1)[
        -1
    ] in ("8088", "8089"):
        raise ValueError("Use private loopback test ports, not the development session")
    intro = get(base, "/api/introduction")
    state = get(base, "/api/simulation-control")
    if not intro["ready"] or intro["history_days"] < 59.99 or intro["phase"] != "welcome":
        raise ValueError("Finish a private 60-day introduction preparation before capture")
    local = get(base, "/api/simulation")
    peer = base.rsplit(":", 1)[0] + ":" + str(local["partner_port"])
    rows = []
    with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        for index, url in enumerate((base, peer)):
            status = get(url, "/api/status")
            phone = get(url, "/api/local-phone")
            if status["quality"] != "good" or status["alarms"]:
                raise ValueError("Example must finish with good, normal observed readings")
            totals = {
                k: {n: status["pumps"][k][n] for n in ("starts", "observed_runtime_seconds")}
                for k in ("pump1", "pump2")
            }
            store = CounterSnapshots(
                Path(folder) / str(index),
                storage,
                now=status["counter_snapshot"]["totals_started_at"],
                mono=0,
            )
            store.checkpoint(
                totals,
                state["now"],
                60 * 86400,
                shutdown=True,
                panel_alarm={k: status["panel_alarm"][k] for k in ("count", "seconds")},
            )
            if any(m.get("recipient") != "+12065550101" for m in phone["messages"]):
                raise ValueError("Only the fictional introduction phone may appear in the fixture")
            rows.append(
                {
                    "name": status["system_name"],
                    "counters": base64.b64encode(store.paths[store.active].read_bytes()).decode(),
                    "messages": phone["messages"][:100],
                }
            )
    data = {
        "format": 1,
        "days": 60,
        "homes": 4,
        "software": VERSION,
        "model_sha256": model_digest(),
        "wall": state["now"],
        "settings": state["system"],
        "physical": state["physical"],
        "stations": rows,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"sha256": digest(data), "data": data}, indent=2) + "\n")
    print("Captured verified 60-day example:", output, flush=True)


# Invoked only by an explicit scenario-generation workflow, never an ordinary build.
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--output", type=Path, default=PATH)
    args = parser.parse_args()
    capture(args.base, args.output)
