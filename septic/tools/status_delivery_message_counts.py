"""Compare delayed STATUS through the actual engine/queue, using private state and fake transport."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.delivery_fixture import StandaloneDelivery


# Withhold only the sender; acquisition, notification and retry rules remain real.
def run(kind):
    f = StandaloneDelivery()
    f.setUp()
    try:
        e, clock = f.e, f.clock
        clock.t = 0
        e.step({"ok": True, "inputs": f.normal})
        weekly = kind == "weekly_then_high_water"
        if weekly:
            for phone in f.phones:
                e.subscriptions.command(phone, "UPDATES ON")
        e.homeowner.request(None if weekly else f.phones[0], weekly=weekly)
        clock.t = 1
        e.step({"ok": True, "inputs": f.normal})
        if kind == "retry_then_high_water":

            def fail(*args):
                raise OSError("cellular unavailable")

            e.messages.send_one(fail, e.lock)
            clock.t = 100
            e.step({"ok": True, "inputs": f.high})
        elif kind in ("then_high_water", "weekly_then_high_water"):
            clock.t = 100
            e.step({"ok": True, "inputs": f.high})
        elif kind == "monitor_failure":
            for t in range(2, 33):
                clock.t = t
                e.step({"ok": False, "error": "missing inputs"})
        elif kind == "unverifiable":
            clock.t = 2
            e.step({"ok": False, "error": "missing inputs"})
        elif kind == "delayed_healthy":
            clock.t = 100
            e.step({"ok": True, "inputs": f.normal})
        f.flush()
        return {
            "per_person": len(f.personal()),
            "messages": f.personal(),
            "scope": "Actual shared engine/queue; private data and fake carrier. Logical submissions, not carrier segments/receipts.",
        }
    finally:
        f.doCleanups()


# Keep deterministic incident counts separate from physical/carrier qualification.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = {
        kind: run(kind)
        for kind in (
            "immediate_healthy",
            "delayed_healthy",
            "then_high_water",
            "monitor_failure",
            "unverifiable",
            "weekly_then_high_water",
            "retry_then_high_water",
        )
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2) + "\n")
    for kind, row in data.items():
        print(kind, row["per_person"])


if __name__ == "__main__":
    main()
