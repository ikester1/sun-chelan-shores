"""Bounded desktop rehearsal; source estimates are not target-hardware measurements."""

import ast, gc, json, resource, sys, tempfile, time, tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.configuration import load
from core.monitoring_engine import Engine
from core.panel_inputs import names_for
from core.inter_monitor_protocol import encode
from tools.code_sharing import python_lines
import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()


class Clock:
    # Initialize the elapsed clock used by the private rehearsal.
    def __init__(self):
        self.t = 0

    # Return a deterministic wall-clock time.
    def time(self):
        return 1794600000 + self.t

    # Return elapsed runtime without sleeping.
    def monotonic(self):
        return self.t


paths = (
    list((ROOT / "core").rglob("*.py"))
    + list((ROOT / "targets/advantech").rglob("*.py"))
    + [ROOT / "targets/__init__.py"]
)
report = {
    "scope": "Common/native Python source; desktop Linux CPython rehearsal; NOT router RAM/CPU qualification",
    "code": {
        "modules": len(paths),
        "functions": sum(
            sum(
                isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                for n in ast.walk(ast.parse(p.read_text()))
            )
            for p in paths
        ),
        "physical_lines": sum(len(p.read_text().splitlines()) for p in paths),
        "occupied_lines": sum(python_lines(p.read_text()) for p in paths),
        "bytes": sum(p.stat().st_size for p in paths),
    },
}
with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
    c = load(ROOT / "targets/advantech/config.json")
    c.update(
        volatile_directory=d,
        subscriptions_file=d + "/phones",
        counter_snapshot_directory=d + "/totals",
        station_role="standalone",
        partner={"number": ""},
        recipients=[],
    )
    clock = Clock()
    tracemalloc.start()
    e = Engine(c, clock=clock)
    for i in range(4):
        e.subscriptions.command("+1206555010" + str(i + 1), "SUBSCRIBE Owner" + str(i))
    x = dict.fromkeys(names_for(c), False)
    log = []
    samples = []
    cpu = time.process_time()
    wall = time.monotonic()
    for t in range(7201):
        clock.t = t
        e.step({"ok": True, "inputs": x})
        if t in (0, 600, 3600, 7200):
            gc.collect()
            cur, peak = tracemalloc.get_traced_memory()
            samples.append({"seconds": t, "traced_bytes": cur, "peak_bytes": peak})
    report["desktop_engine_rehearsal"] = {
        "virtual_seconds": 7200,
        "polls": 7201,
        "cpu_seconds": time.process_time() - cpu,
        "elapsed_seconds": time.monotonic() - wall,
        "samples": samples,
        "retained_growth_after_warmup_bytes": samples[-1]["traced_bytes"]
        - samples[1]["traced_bytes"],
        "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "limitations": "Single engine, input evaluation/publishing only; no real vendor commands, service threads or physical router. Allocations are host Python estimates.",
    }
    tracemalloc.stop()
    for high, name in ((False, "healthy_reboots"), (True, "active_high_water_reboots")):
        sent = []
        for boot in range(10):
            clock.t = boot * 360
            e = Engine(c, clock=clock)
            y = dict(x)
            y.update(high_water=high, lead_float=high, lag_float=high, stop_float=high)
            e.step({"ok": True, "inputs": y})
            while e.messages.send_one(
                lambda n, text, stamp, sent=sent: sent.append((n, text)) or "SUBMITTED", e.lock
            ):
                pass
        report[name] = {
            "per_person": {
                "+1206555010" + str(i + 1): sum(n == "+1206555010" + str(i + 1) for n, text in sent)
                for i in range(4)
            },
            "texts": list(dict.fromkeys(text for n, text in sent)),
        }
    # Count actual idle schema frame sizes; daily/monthly exchange rates below are estimates.
    e = Engine(c, clock=clock)
    e.step({"ok": True, "inputs": x})
    status = e.station_link.exchange()
    request = {"kind": "status", **status}
    ack = {"kind": "ack", "reply": "000000000001", **status}
    frames = encode("000000000001", request, True) + encode("000000000002", ack, True)
    report["idle_peer_exchange_frames"] = {
        "roundtrip_frames": len(frames),
        "characters": sum(map(len, frames)),
        "per_station_transmit_estimate_day": 12 * len(frames) / 2,
        "per_station_transmit_estimate_30_days": 360 * len(frames) / 2,
        "limits": "Observed idle payload, modeled symmetric exchange every two hours; actual payloads, replies, retries, subscriptions, incidents and carrier segmentation add traffic.",
    }
report["source_estimates"] = {
    "poll_hz": 1,
    "reader_subprocesses_day_estimate": 0,
    "selector_subprocesses_day_upper_estimate": 86400,
    "watchdog_refreshes_day_upper_estimate": 5760,
    "idle_timeout_checks_per_second_estimate": 18.27,
    "wakeups_basis": "poll loop 1 + counter worker 1 + sender timeout 5 + incoming timeout 5 + supervisor 1 + inspector .2 + diagnostics 1/15 + local socket accept timeout 5; not measured kernel wakeups or CPU usage",
    "scheduled_counter_snapshot_writes_day": 2,
    "counter_snapshot_payload_bytes_day": 2048,
    "flash_limits": "Plus subscription/pairing/admin writes, orderly-stop checkpoints, software-start count per boot and bounded software recovery records. Firmware watchdog registration and refresh use no flash. Physical JFFS2 amplification/unrelated firmware writes UNVERIFIED.",
    "cellular_ip_data": "No application IP telemetry path; carrier/control-plane/vendor/firmware data usage UNVERIFIED. SMS independent of IP data.",
}
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
