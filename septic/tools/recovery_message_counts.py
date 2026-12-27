"""Matched delayed-recovery traces using real engines and queues, with no real SMS."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.homeowner_status import RESTORED
from tests.delivery_fixture import StandaloneDelivery
from tests.delivery_fixture import SandFilterDelivery
from tests.observations import sand


# Exercise a queued recovery and optional overtaking change after its original warning was delivered.
def run(scenario):
    supply = scenario in ("valid_supply", "high_water", "unknown_supply")
    f = SandFilterDelivery() if supply else StandaloneDelivery()
    f.setUp()
    try:
        e, clock = f.e, f.clock
        if supply:
            for t in range(37):
                f.step(t, auto_supply=False)
            f.log.clear()
            for t in range(37, 398):
                clock.t = t
                e.step(sand())
            if scenario == "high_water":
                clock.t = 398
                e.step(
                    sand(
                        high_water=True,
                        stop_supply=True,
                        lead_request=True,
                        lag_output=True,
                        pump1_running=True,
                        pump2_running=True,
                    )
                )
            elif scenario == "unknown_supply":
                clock.t = 398
                e.step({"ok": False, "error": "missing input"})
        else:
            e.step({"ok": True, "inputs": f.normal})
            e.alarm("pump1_long_run", True, clock.time())
            clock.t = 30
            e.current_mono = 30
            e.send_reminders(clock.time(), 30)
            f.flush()
            f.log.clear()
            e.alarm("pump1_long_run", False, clock.time())
            clock.t = 90
            e.step({"ok": True, "inputs": f.normal})
            if scenario in ("returned", "returned_then_ended", "retry"):
                if scenario == "retry":
                    # Carrier rejects the first recovery attempt; the later attempt must recheck.
                    def fail(*args):
                        raise OSError("no cellular service")

                    e.messages.send_one(fail, e.lock)
                    clock.t = 120
                    e.step({"ok": True, "inputs": f.normal})
                e.alarm("pump1_long_run", True, clock.time())
                clock.t += 30
                e.current_mono = clock.t
                e.send_reminders(clock.time(), clock.t)
                if scenario == "returned_then_ended":
                    f.flush()
                    f.log.clear()
                    e.alarm("pump1_long_run", False, clock.time())
                    clock.t += 60
                    e.step({"ok": True, "inputs": f.normal})
            elif scenario == "unknown":
                e.step({"ok": False, "error": "missing input"})
            elif scenario == "monitor_restored_with_warning":
                # Isolate restoration after the existing septic warning has already reached owners.
                e.alarm("high_water", True, clock.time())
                f.flush()
                f.log.clear()
                guard = getattr(e.homeowner, "recovery_guard", None)
                e.sms(
                    clock.time(),
                    RESTORED,
                    event_info={"names": [], "phase": "restored"},
                    is_current=guard([], RESTORED) if guard else None,
                )
        if supply:

            def send(number, text, stamp):
                if number == f.phone:
                    f.log.append(text)
                return "TEST_ONLY"

            while e.messages.send_one(send, e.lock):
                pass
            texts = list(f.log)
        else:
            f.flush()
            texts = [text for number, text in f.log if number == f.phones[0]]
        return {"per_person": len(texts), "messages": texts}
    finally:
        f.doCleanups()


# Save logical owner submissions; segments, carrier acceptance and delivery time are outside this test.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {
        name: run(name)
        for name in (
            "valid_supply",
            "high_water",
            "returned",
            "returned_then_ended",
            "retry",
            "unknown",
            "unknown_supply",
            "monitor_restored_with_warning",
        )
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for name, row in result.items():
        print(name, row["per_person"])


if __name__ == "__main__":
    main()
