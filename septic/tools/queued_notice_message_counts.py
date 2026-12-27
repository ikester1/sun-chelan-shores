"""Matched real-engine warning/reminder traces; isolated files and fake carrier only."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.delivery_fixture import StandaloneDelivery


# Hold household sends through active warning/reminder or complete recovery windows.
def run(end, initial_sent=False):
    f = StandaloneDelivery()
    f.setUp()
    try:
        f.e.step({"ok": True, "inputs": f.normal})
        for at in range(end + 1):
            f.clock.t = at
            f.e.step({"ok": True, "inputs": f.high if at < 2701 else f.normal})
            if at == 0 and initial_sent:
                f.flush()
        f.flush()
        return {"per_person": len(f.personal()), "messages": f.personal()}
    finally:
        f.doCleanups()


# Report complete-incident logical submissions, including any initial successful send.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {
        "all_queued_until_recovery": run(3002),
        "initial_sent_then_delay": run(3002, True),
        "still_active_on_delivery": run(2700),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for name, row in result.items():
        print(name, row["per_person"])


if __name__ == "__main__":
    main()
