"""Matched corruption/reboot counts; private files and simulated submissions only."""

import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.configuration import load
from core.monitoring_engine import Engine
from core.homeowner_status import homeowner_message


class Clock:
    # Hold deterministic wall time independent of host date and scheduling.
    def __init__(self):
        self.t = 0

    # Return controlled UTC seconds.
    def time(self):
        return 1794600000 + self.t

    # Return controlled elapsed time.
    def monotonic(self):
        return self.t


# Exercise unchanged code in either checkout, including actual startup failures.
def scenario(kind):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        c = load(ROOT / "targets/simulator/config.json")
        c.update(
            station_role="standalone",
            partner={"number": ""},
            recipients=[],
            subscriptions_file=folder + "/phones",
            volatile_directory=folder + "/ram",
            counter_snapshot_directory=folder + "/totals",
        )
        clock = Clock()
        e = Engine(copy.deepcopy(c), clock=clock)
        phones = ["+1206555010" + str(i) for i in range(1, 5)]
        log = []
        for i, n in enumerate(phones):
            e.subscriptions.command(n, "SUBSCRIBE Owner" + str(i))
        records = e.subscriptions.load()
        records[phones[0]]["administrator"] = True
        e.subscriptions.save(records)
        e.subscriptions.save(records)
        e.pairing.commit({"service": "removed"})
        inputs = dict.fromkeys(
            (
                "stop_float",
                "lead_float",
                "lag_float",
                "high_water",
                "pump1_running",
                "pump2_running",
            ),
            False,
        )

        # Count transport submissions; service repair itself adds no requested command/progress texts.
        def flush():
            def send(n, text, stamp):
                log.append({"recipient": n, "time": clock.t, "text": text})
                return "TEST_ONLY"

            while e.messages.send_one(send, e.lock):
                pass

        e.step({"ok": True, "inputs": inputs})
        e.messaging_progress()
        flush()
        log.clear()
        if kind.startswith("pairing") or kind == "both_files":
            e.pairing.path.write_text("{torn")
        if kind.startswith("subscriber") or kind in ("both_files", "no_valid_phone_copy"):
            e.subscriptions.path.write_text("torn")
        if kind == "no_valid_phone_copy":
            Path(str(e.subscriptions.path) + ".bak").write_text("torn")
        starts = True
        error = None
        healthy = None
        cycles = 10 if kind == "pairing_ten_starts" else 1
        for boot in range(cycles):
            clock.t = 60 if kind == "subscriber_live" else boot + 1
            try:
                if kind != "subscriber_live":
                    e = Engine(copy.deepcopy(c), clock=clock)
                e.step({"ok": True, "inputs": inputs})
                if hasattr(e, "check_storage"):
                    e.check_storage()
                e.messaging_progress()
                flush()
                healthy = homeowner_message(e.snapshot()).startswith(
                    ("Septic readings look normal.", "Everything looks normal.")
                )
            except (ValueError, OSError) as exc:
                starts = False
                error = type(exc).__name__
                break
        before_repair = {n: sum(m["recipient"] == n for m in log) for n in phones}
        if starts and kind not in ("pairing_ten_starts", "no_valid_phone_copy"):
            # Model an explicitly authorized repair, using each implementation's actual commit methods.
            if kind.startswith("subscriber") or kind == "both_files":
                if getattr(e.subscriptions, "recovery_error", None):
                    e.subscriptions.save(records, confirmed=True)
                elif not hasattr(e.subscriptions, "recovery_pending"):
                    # The old parser cannot repair corrupt files through commands: restore known bytes first.
                    Path(c["subscriptions_file"]).unlink()
                    e.subscriptions.save(records)
            if kind.startswith("pairing") or kind == "both_files":
                e.pairing.commit({"service": "removed"})
            clock.t = 80
            e.step({"ok": True, "inputs": inputs})
            e.messaging_progress()
            flush()
        return {
            "monitor_starts": starts,
            "startup_error": error,
            "healthy_reassurance_while_faulted": healthy,
            "before_repair_per_person": before_repair,
            "total_per_person": {n: sum(m["recipient"] == n for m in log) for n in phones},
            "messages": log,
            "scope": "Four people; first person is administrator. Optional weekly reports OFF. Counts include automatic notices only; no requested service command/progress replies. Repair explicitly authorized in fixture.",
        }


# Run short bounded fixtures without native hardware, live data or real SMS.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {
        name: scenario(name)
        for name in (
            "subscriber_startup",
            "subscriber_live",
            "pairing_startup",
            "pairing_ten_starts",
            "both_files",
            "no_valid_phone_copy",
        )
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for name, row in result.items():
        print(name, "starts=" + str(row["monitor_starts"]), row["total_per_person"])


if __name__ == "__main__":
    main()
